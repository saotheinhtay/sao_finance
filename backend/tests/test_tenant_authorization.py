from uuid import uuid4
import pytest
from fastapi import HTTPException
from app.api.organizations import require_org_role
from app.models.identity import MembershipRole

class FakeScalarResult:
    def __init__(self, value): self.value = value
    def scalar_one_or_none(self): return self.value

class FakeSession:
    def __init__(self, value): self.value = value
    def scalar(self, query): return self.value

def test_require_org_role_denies_without_membership():
    with pytest.raises(HTTPException) as exc:
        require_org_role(FakeSession(None), type("U", (), {"id": uuid4()})(),
                         uuid4(), {MembershipRole.PARTNER_ADMIN})
    assert exc.value.status_code == 403

def test_require_org_role_returns_authorized_membership():
    membership = object()
    result = require_org_role(FakeSession(membership),
                              type("U", (), {"id": uuid4()})(),
                              uuid4(), {MembershipRole.PARTNER_ADMIN})
    assert result is membership
