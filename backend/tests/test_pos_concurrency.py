"""PostgreSQL concurrency tests for POS payment-intent idempotency."""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

from fastapi.testclient import TestClient

from app.core.security import create_access_token
from app.core.tenant import set_tenant_context
from app.db.session import SessionLocal
from app.main import app
from app.models.identity import Branch, Membership, MembershipRole, Organization, OrganizationType, User
from app.models.merchant import Merchant, MerchantStatus
from app.models.payment_intent import PaymentIntent

client = TestClient(app)


def setup_pos_concurrency_case():
    suffix = uuid4().hex[:10].upper()
    with SessionLocal() as db:
        org = Organization(
            organization_type=OrganizationType.PARTNER,
            name="POS Concurrency Partner",
            code=f"POSC-{suffix}",
        )
        cashier = User(
            email=f"pos-concurrency-{suffix.lower()}@example.test",
            full_name="POS Concurrency Cashier",
            password_hash="unused",\n            mfa_enabled=True,
        )
        db.add_all([org, cashier])
        db.flush()
        set_tenant_context(db, org.id)
        branch = Branch(organization_id=org.id, name="Concurrency Branch", code=f"BR-{suffix}")
        db.add(branch)
        db.flush()
        merchant = Merchant(
            organization_id=org.id,
            branch_id=branch.id,
            merchant_code=f"M-{suffix}",
            display_name="Concurrency Merchant",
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


def test_concurrent_same_pos_idempotency_key_creates_one_intent():
    org_id, branch_id, merchant_id, cashier_id = setup_pos_concurrency_case()
    token = create_access_token(cashier_id)
    idempotency_key = f"pos-concurrent-{uuid4().hex}"
    payload = {
        "merchant_id": str(merchant_id),
        "amount_minor": 12500,
        "currency": "MMK",
        "idempotency_key": idempotency_key,
    }
    headers = {"Authorization": f"Bearer {token}"}
    barrier = Barrier(2)

    def create_intent():
        barrier.wait(timeout=10)
        return client.post(
            f"/api/v1/organizations/{org_id}/branches/{branch_id}/payment-intents",
            json=payload,
            headers=headers,
        )

    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(lambda _: create_intent(), range(2)))

    assert all(response.status_code == 201 for response in responses), [
        (response.status_code, response.text) for response in responses
    ]
    assert responses[0].json()["id"] == responses[1].json()["id"]
    with SessionLocal() as db:
        set_tenant_context(db, org_id)
        intents = db.query(PaymentIntent).filter(
            PaymentIntent.organization_id == org_id,
            PaymentIntent.idempotency_key == idempotency_key,
        ).all()
        assert len(intents) == 1
        assert intents[0].amount_minor == 12500
        assert intents[0].currency == "MMK"
