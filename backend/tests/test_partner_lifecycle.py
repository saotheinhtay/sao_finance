from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import HTTPException

from app.api import organizations
from app.models.identity import OrganizationType
from app.schemas.organization import PartnerStatusUpdate


class FakeScalarResult:
    def __init__(self, values):
        self.values = values

    def all(self):
        return self.values


class FakePartnerSession:
    def __init__(self, partner, holding_ids):
        self.partner = partner
        self.holding_ids = holding_ids
        self.events = []
        self.commits = 0

    def scalars(self, statement):
        return FakeScalarResult(self.holding_ids)

    def scalar(self, statement):
        return self.partner

    def add(self, event):
        self.events.append(event)

    def commit(self):
        self.commits += 1


def make_partner():
    holding_id = uuid4()
    partner = SimpleNamespace(
        id=uuid4(),
        parent_id=holding_id,
        organization_type=OrganizationType.PARTNER,
        name="Partner One",
        code="PARTNER_ONE",
        is_active=True,
    )
    user = SimpleNamespace(id=uuid4())
    return partner, holding_id, user


def test_holding_super_admin_can_suspend_partner_with_audit():
    partner, holding_id, user = make_partner()
    db = FakePartnerSession(partner, [holding_id])

    result = organizations.update_partner_status(
        partner.id, PartnerStatusUpdate(is_active=False), db, user
    )

    assert result["is_active"] is False
    assert result["changed"] is True
    assert db.commits == 1
    assert len(db.events) == 1
    assert db.events[0].action == "organization.partner.deactivate"
    assert db.events[0].resource_id == str(partner.id)


def test_partner_status_repeat_is_idempotent():
    partner, holding_id, user = make_partner()
    partner.is_active = False
    db = FakePartnerSession(partner, [holding_id])

    result = organizations.update_partner_status(
        partner.id, PartnerStatusUpdate(is_active=False), db, user
    )

    assert result["changed"] is False
    assert db.commits == 0
    assert db.events == []


def test_holding_super_admin_cannot_update_partner_outside_holding():
    partner, _holding_id, user = make_partner()
    db = FakePartnerSession(partner, [uuid4()])
    db.partner = None

    with pytest.raises(HTTPException) as exc:
        organizations.update_partner_status(
            partner.id, PartnerStatusUpdate(is_active=False), db, user
        )

    assert exc.value.status_code == 404
    assert db.commits == 0
    assert db.events == []
