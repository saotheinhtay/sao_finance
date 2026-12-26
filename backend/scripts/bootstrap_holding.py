"""One-time bootstrap for the initial SAO Holding tenant and super administrator.

Run from the backend directory:
    SAO_ALLOW_INITIAL_BOOTSTRAP=true python -m scripts.bootstrap_holding

This command is intentionally unavailable through the HTTP API.
"""
from __future__ import annotations
import os
import re
import sys
from getpass import getpass
from sqlalchemy import select, text
from app.db.session import SessionLocal
from app.core.security import hash_password
from app.models.identity import AuditEvent, Membership, MembershipRole, Organization, OrganizationType, User

def main() -> int:
    if os.getenv("SAO_ALLOW_INITIAL_BOOTSTRAP", "").lower() != "true":
        print("Refusing: set SAO_ALLOW_INITIAL_BOOTSTRAP=true for this one-time operation.", file=sys.stderr)
        return 2
    name = input("Holding organization name: ").strip()
    code = input("Holding organization code: ").strip().upper()
    email = input("Initial super-admin email: ").strip().lower()
    full_name = input("Initial super-admin full name: ").strip()
    password = getpass("Initial password (minimum 12 characters): ")
    confirmation = getpass("Confirm password: ")
    if not name or not re.fullmatch(r"[A-Z0-9][A-Z0-9_-]{1,49}", code):
        print("Invalid organization name or code.", file=sys.stderr)
        return 2
    if not email or len(email) > 254 or "@" not in email or not full_name:
        print("A valid email and full name are required.", file=sys.stderr)
        return 2
    if len(password) < 12 or password != confirmation:
        print("Passwords must match and contain at least 12 characters.", file=sys.stderr)
        return 2
    with SessionLocal() as db:
        # Serialize concurrent bootstrap attempts across processes (PostgreSQL).
        db.execute(text("SELECT pg_advisory_xact_lock(731904221)"))
        existing_holding = db.scalar(select(Organization.id).where(Organization.organization_type == OrganizationType.HOLDING).limit(1))
        if existing_holding:
            print("Refusing: a holding organization already exists.", file=sys.stderr)
            return 3
        if db.scalar(select(User.id).where(User.email == email)):
            print("Refusing: that email already belongs to a user.", file=sys.stderr)
            return 3
        if db.scalar(select(Organization.id).where(Organization.code == code)):
            print("Refusing: organization code already exists.", file=sys.stderr)
            return 3
        try:
            holding = Organization(parent_id=None, organization_type=OrganizationType.HOLDING, name=name, code=code)
            admin = User(email=email, full_name=full_name, password_hash=hash_password(password), is_active=True, is_platform_user=True)
            db.add_all([holding, admin])
            db.flush()
            db.add(Membership(user_id=admin.id, organization_id=holding.id, branch_id=None, role=MembershipRole.SUPER_ADMIN, is_active=True))
            db.add(AuditEvent(actor_user_id=admin.id, organization_id=holding.id, action="bootstrap.initial_holding_admin", resource_type="organization", resource_id=str(holding.id)))
            db.commit()
        except Exception:
            db.rollback()
            raise
    print(f"Created holding organization {code} ({holding.id}) and initial super-admin {email}.")
    print("Remove SAO_ALLOW_INITIAL_BOOTSTRAP from the environment after this operation.")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
