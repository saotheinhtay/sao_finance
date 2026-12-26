from uuid import uuid4
import pytest
from fastapi import HTTPException
from sqlalchemy.dialects import postgresql
from app.api.organizations import require_org_role
from app.models.identity import MembershipRole


class FakeScalarResult:
    def __init__(self, value):
        self.value = value

    def scalar_one_or_none(self):
        return self.value


class FakeSession:
    def __init__(self, value):
        self.value = value
        self.statement = None

    def scalar(self, query):
        self.statement = query
        return self.value


def test_require_org_role_denies_without_membership():
    db = FakeSession(None)
    with pytest.raises(HTTPException) as exc:
        require_org_role(db, type("U", (), {"id": uuid4()})(),
                         uuid4(), {MembershipRole.PARTNER_ADMIN})
    assert exc.value.status_code == 403


def test_require_org_role_returns_authorized_membership():
    membership = object()
    result = require_org_role(FakeSession(membership),
                              type("U", (), {"id": uuid4()})(),
                              uuid4(), {MembershipRole.PARTNER_ADMIN})
    assert result is membership


def test_require_org_role_query_is_scoped_to_user_tenant_and_org_level():
    user_id = uuid4()
    organization_id = uuid4()
    db = FakeSession(object())

    require_org_role(
        db,
        type("U", (), {"id": user_id})(),
        organization_id,
        {MembershipRole.PARTNER_ADMIN},
    )

    sql = str(db.statement.compile(
        dialect=postgresql.dialect(),
        compile_kwargs={"literal_binds": True},
    ))
    assert str(user_id) in sql
    assert str(organization_id) in sql
    assert "memberships.branch_id IS NULL" in sql
    assert "memberships.is_active IS true" in sql
    assert "memberships.role IN" in sql


def test_require_org_role_does_not_accept_branch_only_membership():
    # The organization-role helper must only resolve organization-level grants.
    db = FakeSession(None)
    with pytest.raises(HTTPException) as exc:
        require_org_role(
            db,
            type("U", (), {"id": uuid4()})(),
            uuid4(),
            {MembershipRole.PARTNER_ADMIN},
        )
    assert exc.value.status_code == 403
    sql = str(db.statement.compile(
        dialect=postgresql.dialect(),
        compile_kwargs={"literal_binds": True},
    ))
    assert "memberships.branch_id IS NULL" in sql
