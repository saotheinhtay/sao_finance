"""PostgreSQL constraint tests for branch/organization membership integrity."""
from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.core.tenant import set_tenant_context
from app.db.session import SessionLocal
from app.models.identity import (
    Branch,
    Membership,
    MembershipRole,
    Organization,
    OrganizationType,
    User,
)


def test_membership_cannot_reference_branch_from_another_organization():
    suffix = uuid4().hex[:12]
    with SessionLocal() as db:
        org_a = Organization(
            organization_type=OrganizationType.PARTNER,
            name=f"Integrity Partner A {suffix}",
            code=f"INTA-{suffix.upper()}",
        )
        org_b = Organization(
            organization_type=OrganizationType.PARTNER,
            name=f"Integrity Partner B {suffix}",
            code=f"INTB-{suffix.upper()}",
        )
        user = User(
            email=f"integrity-{suffix}@example.test",
            full_name="Integrity Test",
            password_hash="unused",
        )
        db.add_all([org_a, org_b, user])
        db.flush()

        set_tenant_context(db, org_b.id)
        foreign_branch = Branch(
            organization_id=org_b.id,
            name="Partner B Branch",
            code=f"BR-{suffix.upper()}",
        )
        db.add(foreign_branch)
        db.flush()

        set_tenant_context(db, org_a.id)
        invalid_membership = Membership(
            user_id=user.id,
            organization_id=org_a.id,
            branch_id=foreign_branch.id,
            role=MembershipRole.CASHIER,
        )
        db.add(invalid_membership)
        with pytest.raises(IntegrityError):
            db.flush()
        db.rollback()


def test_membership_allows_branch_from_same_organization():
    suffix = uuid4().hex[:12]
    with SessionLocal() as db:
        organization = Organization(
            organization_type=OrganizationType.PARTNER,
            name=f"Valid Membership Partner {suffix}",
            code=f"VAL-{suffix.upper()}",
        )
        user = User(
            email=f"valid-membership-{suffix}@example.test",
            full_name="Valid Membership Test",
            password_hash="unused",
        )
        db.add_all([organization, user])
        db.flush()

        set_tenant_context(db, organization.id)
        branch = Branch(
            organization_id=organization.id,
            name="Valid Branch",
            code=f"VB-{suffix.upper()}",
        )
        db.add(branch)
        db.flush()

        membership = Membership(
            user_id=user.id,
            organization_id=organization.id,
            branch_id=branch.id,
            role=MembershipRole.CASHIER,
        )
        db.add(membership)
        db.flush()
        assert membership.id is not None
        db.rollback()
