"""Signed provider webhook integration tests."""
import hashlib
import hmac
import json
import time
from uuid import uuid4
from fastapi.testclient import TestClient
from app.core.config import settings
from app.db.session import SessionLocal
from app.core.tenant import set_tenant_context
from app.main import app
from app.models.identity import Organization, OrganizationType, User, Branch
from app.models.merchant import Merchant, MerchantStatus
from app.models.payment_intent import PaymentIntent, PaymentIntentStatus
from app.models.provider import PaymentAttempt, ProviderAttemptStatus, ProviderCode
from app.models.ledger import JournalEntry

client = TestClient(app)


def create_pending_attempt():
    suffix = uuid4().hex[:10]
    with SessionLocal() as db:
        org = Organization(organization_type=OrganizationType.PARTNER,
                           name="Webhook Test Partner", code=f"WEB-{suffix.upper()}")
        user = User(email=f"webhook-{suffix}@example.test", full_name="Webhook Test",
                    password_hash="not-used")
        db.add_all([org, user])
        db.flush()
        set_tenant_context(db, org.id)
        branch = Branch(organization_id=org.id, name="Test Branch", code="MAIN")
        db.add(branch)
        db.flush()
        merchant = Merchant(organization_id=org.id, branch_id=branch.id,
                            merchant_code="TEST-MERCHANT", display_name="Test Merchant",
                            status=MerchantStatus.ACTIVE)
        db.add(merchant)
        db.flush()
        from datetime import datetime, timedelta, timezone
        intent = PaymentIntent(
            organization_id=org.id, branch_id=branch.id, merchant_id=merchant.id,
            created_by_user_id=user.id, idempotency_key=f"intent-{suffix}",
            subtotal_minor=1200, discount_minor=0, amount_minor=1200, currency="MMK", status=PaymentIntentStatus.SUBMITTED,
            expires_at=datetime.now(timezone.utc) + timedelta(minutes=10),
        )
        db.add(intent)
        db.flush()
        reference = f"mock-ref-{suffix}"
        attempt = PaymentAttempt(
            organization_id=org.id, payment_intent_id=intent.id,
            provider=ProviderCode.MOCK, provider_reference=reference,
            attempt_number=1, idempotency_key=f"attempt-{suffix}",
            status=ProviderAttemptStatus.PENDING,
        )
        db.add(attempt)
        db.commit()
        return org.id, intent.id, attempt.id, reference


def sign(body: bytes, timestamp: str, secret: str) -> str:
    message = timestamp.encode("ascii") + b"." + body
    return hmac.new(secret.encode(), message, hashlib.sha256).hexdigest()


def test_signed_webhook_is_idempotent_and_does_not_post_ledger(monkeypatch):
    secret = "integration-test-webhook-secret"
    monkeypatch.setattr(settings, "mock_webhook_secret", secret)
    organization_id, intent_id, attempt_id, reference = create_pending_attempt()
    body = json.dumps({
        "event_id": f"evt-{uuid4().hex}",
        "provider_reference": reference,
        "status": "succeeded",
    }, separators=(",", ":")).encode()
    timestamp = str(int(time.time()))
    headers = {
        "X-Provider-Timestamp": timestamp,
        "X-Provider-Signature": sign(body, timestamp, secret),
        "Content-Type": "application/json",
    }

    first = client.post("/api/v1/webhooks/providers/mock", content=body, headers=headers)
    assert first.status_code == 200
    assert first.json()["payment_status"] == "succeeded"
    replay = client.post("/api/v1/webhooks/providers/mock", content=body, headers=headers)
    assert replay.status_code == 200
    assert replay.json()["duplicate"] is True

    # Reusing a provider event ID with altered content must never be accepted.
    changed_body = json.dumps({
        "event_id": json.loads(body)["event_id"],
        "provider_reference": reference,
        "status": "failed",
    }, separators=(",", ":")).encode()
    changed_headers = {
        **headers,
        "X-Provider-Signature": sign(changed_body, timestamp, secret),
    }
    changed_replay = client.post(
        "/api/v1/webhooks/providers/mock", content=changed_body, headers=changed_headers
    )
    assert changed_replay.status_code == 409

    # A different event ID cannot reverse an already successful attempt to failed.
    conflicting_body = json.dumps({
        "event_id": f"evt-{uuid4().hex}",
        "provider_reference": reference,
        "status": "failed",
    }, separators=(",", ":")).encode()
    conflicting_headers = {
        **headers,
        "X-Provider-Signature": sign(conflicting_body, timestamp, secret),
    }
    terminal_conflict = client.post(
        "/api/v1/webhooks/providers/mock",
        content=conflicting_body,
        headers=conflicting_headers,
    )
    assert terminal_conflict.status_code == 409

    with SessionLocal() as db:
        set_tenant_context(db, organization_id)
        attempt = db.get(PaymentAttempt, attempt_id)
        intent = db.get(PaymentIntent, intent_id)
        assert attempt.status == ProviderAttemptStatus.SUCCEEDED
        assert intent.status == PaymentIntentStatus.SUCCEEDED
        # Provider payment success is not settlement and must not create a journal.
        assert db.query(JournalEntry).filter(JournalEntry.organization_id == organization_id).count() == 0


def test_webhook_rejects_invalid_signature(monkeypatch):
    monkeypatch.setattr(settings, "mock_webhook_secret", "correct-secret")
    body = json.dumps({
        "event_id": f"evt-{uuid4().hex}",
        "provider_reference": "not-used",
        "status": "succeeded",
    }).encode()
    timestamp = str(int(time.time()))
    response = client.post(
        "/api/v1/webhooks/providers/mock",
        content=body,
        headers={
            "X-Provider-Timestamp": timestamp,
            "X-Provider-Signature": "0" * 64,
            "Content-Type": "application/json",
        },
    )
    assert response.status_code == 401


def test_webhook_rejects_stale_timestamp(monkeypatch):
    secret = "stale-timestamp-secret"
    monkeypatch.setattr(settings, "mock_webhook_secret", secret)
    body = json.dumps({
        "event_id": f"evt-{uuid4().hex}",
        "provider_reference": "not-used",
        "status": "succeeded",
    }).encode()
    timestamp = str(int(time.time()) - settings.webhook_tolerance_seconds - 10)
    response = client.post(
        "/api/v1/webhooks/providers/mock",
        content=body,
        headers={
            "X-Provider-Timestamp": timestamp,
            "X-Provider-Signature": sign(body, timestamp, secret),
        },
    )
    assert response.status_code == 401


def test_webhook_rejects_oversized_body_before_parsing(monkeypatch):
    monkeypatch.setattr(settings, "mock_webhook_secret", "oversized-payload-secret")
    response = client.post(
        "/api/v1/webhooks/providers/mock",
        content=b"x" * 1_000_001,
    )
    assert response.status_code == 413
