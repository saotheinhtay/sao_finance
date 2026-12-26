"""Provider-attempt idempotency must be scoped to the original intent payload."""
from uuid import uuid4

from fastapi.testclient import TestClient

from app.core.security import create_access_token
from app.core.tenant import set_tenant_context
from app.db.session import SessionLocal
from app.main import app
from app.models.identity import Branch, Membership, MembershipRole, Organization, OrganizationType, User
from app.models.merchant import Merchant, MerchantStatus

client = TestClient(app)


def setup_provider_attempt_case():
    suffix = uuid4().hex[:10].upper()
    with SessionLocal() as db:
        org = Organization(
            organization_type=OrganizationType.PARTNER,
            name="Provider Idempotency Partner",
            code=f"PROV-{suffix}",
        )
        cashier = User(
            email=f"provider-idem-{suffix.lower()}@example.test",
            full_name="Provider Idempotency Cashier",
            password_hash="unused",
            mfa_enabled=True,
        )
        db.add_all([org, cashier])
        db.flush()
        set_tenant_context(db, org.id)
        branch = Branch(organization_id=org.id, name="Provider Branch", code=f"PB-{suffix}")
        db.add(branch)
        db.flush()
        merchant = Merchant(
            organization_id=org.id,
            branch_id=branch.id,
            merchant_code=f"PM-{suffix}",
            display_name="Provider Merchant",
            status=MerchantStatus.ACTIVE,
        )
        db.add_all([
            merchant,
            Membership(
                user_id=cashier.id,
                organization_id=org.id,
                branch_id=branch.id,
                role=MembershipRole.CASHIER,
            ),
        ])
        db.commit()
        return org.id, branch.id, merchant.id, cashier.id


def create_intent(org_id, branch_id, merchant_id, token, key):
    response = client.post(
        f"/api/v1/organizations/{org_id}/branches/{branch_id}/payment-intents",
        json={
            "merchant_id": str(merchant_id),
            "amount_minor": 5000,
            "currency": "MMK",
            "idempotency_key": key,
        },
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


def test_provider_attempt_idempotency_key_cannot_be_reused_for_another_intent():
    org_id, branch_id, merchant_id, cashier_id = setup_provider_attempt_case()
    token = create_access_token(cashier_id)
    first_intent = create_intent(
        org_id, branch_id, merchant_id, token, f"intent-{uuid4().hex}"
    )
    second_intent = create_intent(
        org_id, branch_id, merchant_id, token, f"intent-{uuid4().hex}"
    )
    provider_key = f"provider-{uuid4().hex}"
    headers = {"Authorization": f"Bearer {token}"}

    first = client.post(
        f"/api/v1/organizations/{org_id}/payment-intents/{first_intent}/attempts",
        json={"provider": "mock", "idempotency_key": provider_key},
        headers=headers,
    )
    assert first.status_code == 201, first.text
    assert first.json()["payment_intent_id"] == first_intent

    replay_against_different_intent = client.post(
        f"/api/v1/organizations/{org_id}/payment-intents/{second_intent}/attempts",
        json={"provider": "mock", "idempotency_key": provider_key},
        headers=headers,
    )
    assert replay_against_different_intent.status_code == 409
    assert "different payment intent" in replay_against_different_intent.json()["detail"]
