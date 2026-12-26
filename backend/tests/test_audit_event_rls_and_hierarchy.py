"""Audit-event RLS and organization hierarchy integration tests."""
from uuid import UUID, uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError

from app.api.organizations import create_partner
from app.core.tenant import set_tenant_context, set_user_context
from app.db.session import SessionLocal
from app.models.identity import (
    AuditEvent, Membership, MembershipRole, Organization, OrganizationType, User,
)
from app.schemas.organization import PartnerCreate


def _user(email: str) -> User:
    return User(email=email, full_name="Security Test User", password_hash="unused")


def test_audit_event_rls_scopes_tenant_and_global_security_events():
    suffix = uuid4().hex[:10]
    with SessionLocal() as db:
        org_a = Organization(organization_type=OrganizationType.PARTNER,
                             name="Audit Scope A", code=f"AUD-A-{suffix.upper()}")
        org_b = Organization(organization_type=OrganizationType.PARTNER,
                             name="Audit Scope B", code=f"AUD-B-{suffix.upper()}")
        user_a = _user(f"audit-a-{suffix}@example.test")
        user_b = _user(f"audit-b-{suffix}@example.test")
        db.add_all([org_a, org_b, user_a, user_b])
        db.flush()

        set_user_context(db, user_a.id)
        set_tenant_context(db, org_a.id)
        event_a = AuditEvent(actor_user_id=user_a.id, organization_id=org_a.id,
                             action="tenant.a", resource_type="test")
        global_a = AuditEvent(actor_user_id=user_a.id, action="auth.login",
                              resource_type="user")
        db.add_all([event_a, global_a])
        db.flush()

        set_user_context(db, user_b.id)
        set_tenant_context(db, org_b.id)
        event_b = AuditEvent(actor_user_id=user_b.id, organization_id=org_b.id,
                             action="tenant.b", resource_type="test")
        global_b = AuditEvent(actor_user_id=user_b.id, action="auth.login",
                              resource_type="user")
        db.add_all([event_b, global_b])
        db.commit()

        set_user_context(db, user_a.id)
        set_tenant_context(db, org_a.id)
        visible = db.scalars(select(AuditEvent)).all()
        visible_ids = {row.id for row in visible}
        assert event_a.id in visible_ids
        assert global_a.id in visible_ids
        assert event_b.id not in visible_ids
        assert global_b.id not in visible_ids

        # A user cannot create an audit event attributed to another tenant.
        db.add(AuditEvent(actor_user_id=user_a.id, organization_id=org_b.id,
                          action="forbidden.cross_tenant", resource_type="test"))
        with pytest.raises(DBAPIError):
            db.flush()
        db.rollback()


def test_audit_event_global_security_events_are_private_to_actor():
    suffix = uuid4().hex[:10]
    with SessionLocal() as db:
        actor = _user(f"audit-private-a-{suffix}@example.test")
        other = _user(f"audit-private-b-{suffix}@example.test")
        db.add_all([actor, other])
        db.flush()
        set_user_context(db, actor.id)
        own = AuditEvent(actor_user_id=actor.id, action="auth.register",
                         resource_type="user")
        db.add(own)
        db.commit()

        set_user_context(db, other.id)
        db.execute(text("SELECT set_config('app.current_organization_id', '', false)"))
        assert db.scalars(select(AuditEvent)).all() == []


def test_only_holding_super_admin_can_provision_child_partner():
    suffix = uuid4().hex[:10].upper()
    with SessionLocal() as db:
        holding_a = Organization(organization_type=OrganizationType.HOLDING,
                                 name="Holding A", code=f"HIER-A-{suffix}")
        holding_b = Organization(organization_type=OrganizationType.HOLDING,
                                 name="Holding B", code=f"HIER-B-{suffix}")
        partner = Organization(organization_type=OrganizationType.PARTNER,
                               name="Existing Partner", code=f"HIER-P-{suffix}")
        admin = _user(f"hierarchy-admin-{suffix.lower()}@example.test")
        initial_admin = _user(f"initial-admin-{suffix.lower()}@example.test")
        db.add_all([holding_a, holding_b, partner, admin, initial_admin])
        db.flush()
        partner.parent_id = holding_a.id
        set_tenant_context(db, holding_a.id)
        db.add(Membership(user_id=admin.id, organization_id=holding_a.id,
                          role=MembershipRole.SUPER_ADMIN))
        set_user_context(db, admin.id)
        db.commit()

        # A holding admin cannot use another holding's parent scope.
        payload = PartnerCreate(parent_id=holding_b.id, name="Cross Holding",
                                code=f"CHILD-B-{suffix}",
                                initial_admin_user_id=initial_admin.id)
        with pytest.raises(HTTPException) as denied:
            create_partner(payload, db=db, user=admin)
        assert denied.value.status_code == 403
        db.rollback()

        # A partner organization is never a valid parent, even for its own
        # partner administrator role; hierarchy depth is holding -> partner.
        set_tenant_context(db, partner.id)
        db.add(Membership(user_id=admin.id, organization_id=partner.id,
                          role=MembershipRole.SUPER_ADMIN))
        db.commit()
        payload = PartnerCreate(parent_id=partner.id, name="Nested Partner",
                                code=f"NESTED-{suffix}",
                                initial_admin_user_id=initial_admin.id)
        with pytest.raises(HTTPException) as invalid_parent:
            create_partner(payload, db=db, user=admin)
        assert invalid_parent.value.status_code == 400
        db.rollback()

        # A holding with child partners cannot be retyped as a partner.
        with pytest.raises(DBAPIError):
            holding_a.organization_type = OrganizationType.PARTNER
            db.flush()
        db.rollback()
        holding_a = db.get(Organization, holding_a.id)

        # Direct database writes cannot create a nested partner or make a
        # holding organization a child, even if application checks are bypassed.
        with pytest.raises(DBAPIError):
            db.add(Organization(
                parent_id=partner.id,
                organization_type=OrganizationType.PARTNER,
                name="Nested DB Partner",
                code=f"NESTDB-{suffix}",
            ))
            db.flush()
        db.rollback()

        with pytest.raises(DBAPIError):
            db.add(Organization(
                parent_id=holding_a.id,
                organization_type=OrganizationType.HOLDING,
                name="Nested Holding",
                code=f"NESTH-{suffix}",
            ))
            db.flush()
        db.rollback()

        # A valid holding super-admin can provision a partner under its own
        # holding and grant that partner's initial administrator.
        payload = PartnerCreate(parent_id=holding_a.id, name="Valid Child",
                                code=f"VALID-{suffix}",
                                initial_admin_user_id=initial_admin.id)
        created = create_partner(payload, db=db, user=admin)
        assert created["type"] == OrganizationType.PARTNER.value
        assert created["id"]
        set_tenant_context(db, UUID(created["id"]))
        membership = db.scalar(select(Membership).where(
            Membership.user_id == initial_admin.id,
            Membership.organization_id == UUID(created["id"]),
            Membership.role == MembershipRole.PARTNER_ADMIN,
        ))
        assert membership is not None
