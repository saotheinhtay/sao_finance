from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import HTTPException

from app.api import members
from app.models.identity import OrganizationType, MembershipRole
from app.models.member import MemberStatus
from app.schemas.member import MemberStatusUpdate


class FakeMemberSession:
    def __init__(self, organization, member, membership):
        self.organization = organization
        self.rows = [member, membership]
        self.events = []
        self.commits = 0

    def get(self, model, identity):
        return self.organization

    def scalar(self, statement):
        return self.rows.pop(0)

    def add(self, event):
        self.events.append(event)

    def commit(self):
        self.commits += 1


def make_records():
    organization_id = uuid4()
    member = SimpleNamespace(
        id=uuid4(), organization_id=organization_id, user_id=uuid4(),
        member_number="MEMBER001", status=MemberStatus.ACTIVE,
    )
    membership = SimpleNamespace(
        user_id=member.user_id, organization_id=organization_id,
        branch_id=None, role=MembershipRole.MEMBER, is_active=True,
    )
    organization = SimpleNamespace(
        id=organization_id, organization_type=OrganizationType.PARTNER, is_active=True,
    )
    user = SimpleNamespace(id=uuid4())
    return organization, member, membership, user


def test_partner_admin_can_suspend_member_and_revoke_member_access(monkeypatch):
    organization, member, membership, user = make_records()
    db = FakeMemberSession(organization, member, membership)
    monkeypatch.setattr(members, "require_org_role", lambda *args, **kwargs: object())

    result = members.update_member_status(
        organization.id, member.id, MemberStatusUpdate(status="suspended"), db, user
    )

    assert result["status"] == "suspended"
    assert result["changed"] is True
    assert membership.is_active is False
    assert db.commits == 1
    assert db.events[0].action == "member.suspend"


def test_member_status_repeat_is_idempotent(monkeypatch):
    organization, member, membership, user = make_records()
    member.status = MemberStatus.SUSPENDED
    membership.is_active = False
    db = FakeMemberSession(organization, member, membership)
    monkeypatch.setattr(members, "require_org_role", lambda *args, **kwargs: object())

    result = members.update_member_status(
        organization.id, member.id, MemberStatusUpdate(status="suspended"), db, user
    )

    assert result["changed"] is False
    assert db.commits == 0
    assert db.events == []


def test_member_status_cannot_cross_partner_boundary(monkeypatch):
    organization, member, membership, user = make_records()
    db = FakeMemberSession(organization, None, membership)
    monkeypatch.setattr(members, "require_org_role", lambda *args, **kwargs: object())

    with pytest.raises(HTTPException) as exc:
        members.update_member_status(
            organization.id, member.id, MemberStatusUpdate(status="suspended"), db, user
        )

    assert exc.value.status_code == 404
    assert db.commits == 0
    assert db.events == []
