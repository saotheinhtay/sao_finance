from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import HTTPException

from app.api import organizations
from app.models.identity import OrganizationType
from app.schemas.organization import BranchStatusUpdate


class FakeBranchSession:
    def __init__(self, organization, branch):
        self.organization = organization
        self.branch = branch
        self.events = []
        self.commits = 0

    def get(self, model, identity):
        return self.organization

    def scalar(self, statement):
        return self.branch

    def add(self, event):
        self.events.append(event)

    def commit(self):
        self.commits += 1


def make_partner_and_branch():
    organization_id = uuid4()
    branch_id = uuid4()
    organization = SimpleNamespace(
        id=organization_id,
        organization_type=OrganizationType.PARTNER,
        is_active=True,
    )
    branch = SimpleNamespace(
        id=branch_id,
        organization_id=organization_id,
        name="Central",
        code="CENTRAL",
        is_active=True,
    )
    user = SimpleNamespace(id=uuid4())
    return organization, branch, user


def test_partner_admin_can_deactivate_branch_with_audit(monkeypatch):
    organization, branch, user = make_partner_and_branch()
    db = FakeBranchSession(organization, branch)
    monkeypatch.setattr(organizations, "require_org_role", lambda *args, **kwargs: object())

    result = organizations.update_branch_status(
        organization.id, branch.id, BranchStatusUpdate(is_active=False), db, user
    )

    assert result["is_active"] is False
    assert result["changed"] is True
    assert db.commits == 1
    assert len(db.events) == 1
    assert db.events[0].action == "organization.branch.deactivate"
    assert db.events[0].resource_id == str(branch.id)


def test_branch_status_repeat_is_idempotent_and_does_not_duplicate_audit(monkeypatch):
    organization, branch, user = make_partner_and_branch()
    branch.is_active = False
    db = FakeBranchSession(organization, branch)
    monkeypatch.setattr(organizations, "require_org_role", lambda *args, **kwargs: object())

    result = organizations.update_branch_status(
        organization.id, branch.id, BranchStatusUpdate(is_active=False), db, user
    )

    assert result["is_active"] is False
    assert result["changed"] is False
    assert db.commits == 0
    assert db.events == []


def test_branch_status_cannot_target_branch_from_another_partner(monkeypatch):
    organization, branch, user = make_partner_and_branch()
    branch.organization_id = uuid4()
    # The organization-scoped SELECT must not return a branch owned by another partner.
    db = FakeBranchSession(organization, None)
    monkeypatch.setattr(organizations, "require_org_role", lambda *args, **kwargs: object())

    with pytest.raises(HTTPException) as exc:
        organizations.update_branch_status(
            organization.id, branch.id, BranchStatusUpdate(is_active=False), db, user
        )

    assert exc.value.status_code == 404
    assert db.commits == 0
    assert db.events == []
