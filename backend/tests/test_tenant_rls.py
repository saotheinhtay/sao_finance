"""Database-level RLS test: unscoped and cross-tenant member reads are blocked."""
from uuid import uuid4
from sqlalchemy import select, text
from app.db.session import SessionLocal
from app.core.tenant import set_tenant_context
from app.models.identity import Organization, OrganizationType, User
from app.models.member import Member


def test_postgres_rls_limits_member_rows_to_current_tenant():
    suffix = uuid4().hex[:10]
    with SessionLocal() as db:
        org_a = Organization(organization_type=OrganizationType.PARTNER,
                             name="RLS Partner A", code=f"RLSA-{suffix.upper()}")
        org_b = Organization(organization_type=OrganizationType.PARTNER,
                             name="RLS Partner B", code=f"RLSB-{suffix.upper()}")
        user_a = User(email=f"rls-a-{suffix}@example.test", full_name="RLS A", password_hash="unused")
        user_b = User(email=f"rls-b-{suffix}@example.test", full_name="RLS B", password_hash="unused")
        db.add_all([org_a, org_b, user_a, user_b])
        db.flush()

        set_tenant_context(db, org_a.id)
        member_a = Member(organization_id=org_a.id, user_id=user_a.id, member_number=f"A-{suffix}")
        db.add(member_a)
        db.flush()

        set_tenant_context(db, org_b.id)
        member_b = Member(organization_id=org_b.id, user_id=user_b.id, member_number=f"B-{suffix}")
        db.add(member_b)
        db.commit()

        set_tenant_context(db, org_a.id)
        visible_a = db.scalars(select(Member)).all()
        assert [row.id for row in visible_a] == [member_a.id]

        set_tenant_context(db, org_b.id)
        visible_b = db.scalars(select(Member)).all()
        assert [row.id for row in visible_b] == [member_b.id]

        db.execute(text("SELECT set_config('app.current_organization_id', '', false)"))
        unscoped = db.scalars(select(Member)).all()
        assert unscoped == []
