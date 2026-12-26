from uuid import uuid4
import pytest
from fastapi import HTTPException
from sqlalchemy.dialects import postgresql
from app.api.organizations import require_org_role, require_branch_role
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

    def execute(self, query, params=None):
        return None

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



def test_require_branch_role_checks_tenant_branch_and_active_membership():
    user_id = uuid4()
    organization_id = uuid4()
    branch_id = uuid4()
    branch = type("B", (), {"id": branch_id})()
    membership = object()

    class BranchSession:
        def __init__(self):
            self.statements = []
        def execute(self, query, params=None):
            return None
        def scalar(self, query):
            self.statements.append(query)
            return branch if len(self.statements) == 1 else membership

    db = BranchSession()
    result = require_branch_role(
        db, type("U", (), {"id": user_id})(),
        organization_id, branch_id, {MembershipRole.CASHIER},
    )
    assert result is membership
    branch_sql = str(db.statements[0].compile(
        dialect=postgresql.dialect(), compile_kwargs={"literal_binds": True}
    ))
    member_sql = str(db.statements[1].compile(
        dialect=postgresql.dialect(), compile_kwargs={"literal_binds": True}
    ))
    assert str(branch_id) in branch_sql and str(organization_id) in branch_sql
    assert "branches.is_active IS true" in branch_sql
    assert str(user_id) in member_sql and str(organization_id) in member_sql
    assert str(branch_id) in member_sql
    assert "memberships.is_active IS true" in member_sql
    assert "memberships.role IN" in member_sql


def test_require_branch_role_rejects_unknown_or_cross_tenant_branch():
    class MissingBranchSession:
        def execute(self, query, params=None):
            return None
        def scalar(self, query):
            return None

    with pytest.raises(HTTPException) as exc:
        require_branch_role(
            MissingBranchSession(), type("U", (), {"id": uuid4()})(),
            uuid4(), uuid4(), {MembershipRole.CASHIER},
        )
    assert exc.value.status_code == 404
