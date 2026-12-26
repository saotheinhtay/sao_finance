"""PostgreSQL RLS coverage for membership discovery and refresh sessions."""
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError

from app.core.tenant import set_tenant_context, set_user_context, set_refresh_token_context
from app.core.security import hash_refresh_token
from app.db.session import SessionLocal
from app.models.identity import (
    Membership, MembershipRole, Organization, OrganizationType,
    RefreshSession, User,
)


def test_membership_rls_allows_self_discovery_and_selected_tenant_admin_view():
    suffix = uuid4().hex[:10]
    with SessionLocal() as db:
        org_a = Organization(
            organization_type=OrganizationType.PARTNER,
            name="Membership RLS A", code=f"MRLSA-{suffix.upper()}",
        )
        org_b = Organization(
            organization_type=OrganizationType.PARTNER,
            name="Membership RLS B", code=f"MRLSB-{suffix.upper()}",
        )
        actor = User(email=f"membership-actor-{suffix}@example.test",
                     full_name="Membership Actor", password_hash="unused")
        colleague = User(email=f"membership-colleague-{suffix}@example.test",
                         full_name="Membership Colleague", password_hash="unused")
        db.add_all([org_a, org_b, actor, colleague])
        db.flush()

        set_tenant_context(db, org_a.id)
        own_a = Membership(user_id=actor.id, organization_id=org_a.id,
                           role=MembershipRole.PARTNER_ADMIN)
        colleague_a = Membership(user_id=colleague.id, organization_id=org_a.id,
                                 role=MembershipRole.MEMBER)
        db.add_all([own_a, colleague_a])
        db.flush()

        set_tenant_context(db, org_b.id)
        own_b = Membership(user_id=actor.id, organization_id=org_b.id,
                           role=MembershipRole.MEMBER)
        colleague_b = Membership(user_id=colleague.id, organization_id=org_b.id,
                                 role=MembershipRole.MEMBER)
        db.add_all([own_b, colleague_b])
        db.commit()

        set_user_context(db, actor.id)
        db.execute(text("SELECT set_config('app.current_organization_id', '', false)"))
        discovered = db.scalars(select(Membership).where(
            Membership.user_id == actor.id
        ).order_by(Membership.organization_id)).all()
        assert {row.id for row in discovered} == {own_a.id, own_b.id}
        # The colleague's membership must not leak into cross-tenant discovery.
        assert colleague_a.id not in {row.id for row in discovered}

        set_tenant_context(db, org_a.id)
        selected = db.scalars(select(Membership)).all()
        # The actor's own memberships remain discoverable across tenants;
        # other users' rows are visible only in the selected organization.
        assert {row.id for row in selected} == {own_a.id, own_b.id, colleague_a.id}
        assert colleague_b.id not in {row.id for row in selected}

        # A tenant-scoped insert cannot create a membership in another tenant.
        db.add(Membership(user_id=colleague.id, organization_id=org_b.id,
                          role=MembershipRole.MEMBER))
        with pytest.raises(DBAPIError):
            db.flush()
        db.rollback()
        db.execute(text("SELECT set_config('app.current_user_id', '', false)"))
        db.execute(text("SELECT set_config('app.current_organization_id', '', false)"))
        db.commit()


def test_refresh_session_rls_limits_pre_auth_lookup_to_presented_hash():
    suffix = uuid4().hex[:10]
    with SessionLocal() as db:
        user_a = User(email=f"refresh-a-{suffix}@example.test",
                      full_name="Refresh A", password_hash="unused")
        user_b = User(email=f"refresh-b-{suffix}@example.test",
                      full_name="Refresh B", password_hash="unused")
        db.add_all([user_a, user_b])
        db.flush()
        raw_a = f"raw-refresh-a-{suffix}"
        raw_b = f"raw-refresh-b-{suffix}"
        session_a = RefreshSession(
            user_id=user_a.id, token_hash=hash_refresh_token(raw_a),
            expires_at=datetime.now(timezone.utc) + timedelta(days=1),
        )
        session_b = RefreshSession(
            user_id=user_b.id, token_hash=hash_refresh_token(raw_b),
            expires_at=datetime.now(timezone.utc) + timedelta(days=1),
        )
        db.add(session_a)
        set_user_context(db, user_a.id)
        db.commit()

        db.add(session_b)
        set_user_context(db, user_b.id)
        db.commit()

        db.execute(text("SELECT set_config('app.current_user_id', '', false)"))
        set_refresh_token_context(db, hash_refresh_token(raw_a))
        visible = db.scalars(select(RefreshSession)).all()
        assert [row.id for row in visible] == [session_a.id]

        db.execute(text("SELECT set_config('app.current_refresh_token_hash', '', false)"))
        assert db.scalars(select(RefreshSession)).all() == []

        set_user_context(db, user_a.id)
        owned = db.scalars(select(RefreshSession)).all()
        assert [row.id for row in owned] == [session_a.id]
        db.execute(text("SELECT set_config('app.current_user_id', '', false)"))
        db.commit()
