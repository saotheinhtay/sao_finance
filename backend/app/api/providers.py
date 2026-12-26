"""Provider payment attempts and signed webhook ingestion."""
import hashlib
import hmac
import json
import time
from datetime import datetime, timezone
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from app.api.deps import get_current_user
from app.api.organizations import require_branch_role
from app.core.config import settings
from app.core.rate_limit import enforce_rate_limit
from app.core.tenant import set_tenant_context, set_provider_webhook_mode, set_verified_provider_webhook
from app.db.session import get_db
from app.models.identity import AuditEvent, MembershipRole, User
from app.models.payment_intent import PaymentIntent, PaymentIntentStatus
from app.models.provider import PaymentAttempt, ProviderAttemptStatus, ProviderCode, ProviderWebhookEvent
from app.providers.base import PaymentRequest
from app.providers.registry import get_payment_provider, get_provider_capabilities
from app.schemas.provider import PaymentAttemptCreate

router = APIRouter(tags=["payment providers"])
pos_router = APIRouter(prefix="/organizations", tags=["payment providers"])


def _attempt_response(attempt: PaymentAttempt, result=None) -> dict:
    return {
        "id": str(attempt.id),
        "payment_intent_id": str(attempt.payment_intent_id),
        "provider": attempt.provider.value,
        "provider_reference": attempt.provider_reference,
        "attempt_number": attempt.attempt_number,
        "status": attempt.status.value,
        "qr_payload": result.qr_payload if result else None,
        "checkout_url": result.checkout_url if result else None,
    }


@pos_router.post("/{organization_id}/payment-intents/{intent_id}/attempts",
                 status_code=status.HTTP_201_CREATED)
def create_payment_attempt(organization_id: UUID, intent_id: UUID,
                           payload: PaymentAttemptCreate,
                           db: Session = Depends(get_db),
                           user: User = Depends(get_current_user)):
    set_tenant_context(db, organization_id)
    intent = db.scalar(select(PaymentIntent).where(
        PaymentIntent.id == intent_id,
        PaymentIntent.organization_id == organization_id,
    ).with_for_update())
    if not intent:
        raise HTTPException(status_code=404, detail="Payment intent not found")
    require_branch_role(
        db, user, organization_id, intent.branch_id,
        {MembershipRole.CASHIER, MembershipRole.BRANCH_MANAGER},
    )
    try:
        provider_code = ProviderCode(payload.provider)
        adapter = get_payment_provider(payload.provider)
    except NotImplementedError as exc:
        raise HTTPException(status_code=501, detail=str(exc))
    except ValueError:
        raise HTTPException(status_code=422, detail="Unsupported provider")

    existing = db.scalar(select(PaymentAttempt).where(
        PaymentAttempt.organization_id == organization_id,
        PaymentAttempt.provider == provider_code,
        PaymentAttempt.idempotency_key == payload.idempotency_key,
    ))
    if existing:
        if existing.payment_intent_id != intent.id:
            raise HTTPException(
                status_code=409,
                detail="Idempotency key was already used for a different payment intent",
            )
        return _attempt_response(existing)
    enforce_rate_limit(
        "provider-attempt-create",
        f"{organization_id}:{user.id}",
        settings.provider_attempt_rate_limit_per_minute,
    )
    now = datetime.now(timezone.utc)
    if intent.expires_at <= now:
        intent.status = PaymentIntentStatus.EXPIRED
        db.commit()
        raise HTTPException(status_code=409, detail="Payment intent has expired")
    if intent.status not in {PaymentIntentStatus.CREATED, PaymentIntentStatus.FAILED}:
        raise HTTPException(status_code=409, detail="Payment intent is not available for another attempt")
    pending = db.scalar(select(PaymentAttempt.id).where(
        PaymentAttempt.payment_intent_id == intent.id,
        PaymentAttempt.status == ProviderAttemptStatus.PENDING,
    ))
    if pending:
        raise HTTPException(status_code=409, detail="A provider attempt is already pending")

    last_number = db.scalar(select(func.max(PaymentAttempt.attempt_number)).where(
        PaymentAttempt.payment_intent_id == intent.id
    )) or 0
    result = adapter.create_payment(PaymentRequest(
        intent_id=str(intent.id), amount_minor=intent.amount_minor,
        currency=intent.currency, description=f"SAO Finance POS {intent.id}",
    ))
    attempt = PaymentAttempt(
        organization_id=organization_id, payment_intent_id=intent.id,
        provider=provider_code, provider_reference=result.provider_reference,
        attempt_number=last_number + 1, idempotency_key=payload.idempotency_key,
        status=ProviderAttemptStatus.PENDING,
    )
    db.add(attempt)
    intent.status = PaymentIntentStatus.SUBMITTED
    try:
        db.flush()
        db.add(AuditEvent(actor_user_id=user.id, organization_id=organization_id,
                          action="provider.payment_attempt.create",
                          resource_type="payment_attempt", resource_id=str(attempt.id)))
        db.commit()
    except IntegrityError:
        db.rollback()
        winner = db.scalar(select(PaymentAttempt).where(
            PaymentAttempt.organization_id == organization_id,
            PaymentAttempt.provider == provider_code,
            PaymentAttempt.idempotency_key == payload.idempotency_key,
        ))
        if winner:
            return _attempt_response(winner)
        raise HTTPException(status_code=409, detail="Provider attempt conflicts with an existing request")
    return _attempt_response(attempt, result)


@router.post("/webhooks/providers/{provider_code}")
async def receive_provider_webhook(provider_code: str, request: Request,
                                   db: Session = Depends(get_db)):
    secret_map = {
        "mock": settings.mock_webhook_secret,
        "mmpay": settings.mmpay_webhook_secret,
        "promptpay": settings.promptpay_webhook_secret,
    }
    secret = secret_map.get(provider_code)
    if not secret:
        raise HTTPException(status_code=503, detail="Provider webhook is not configured")
    try:
        provider = ProviderCode(provider_code)
    except ValueError:
        raise HTTPException(status_code=404, detail="Provider not found")

    body = await request.body()
    if len(body) > 1_000_000:
        raise HTTPException(status_code=413, detail="Webhook payload is too large")
    timestamp = request.headers.get("X-Provider-Timestamp", "")
    signature = request.headers.get("X-Provider-Signature", "")
    try:
        timestamp_value = int(timestamp)
    except ValueError:
        raise HTTPException(status_code=401, detail="Invalid webhook timestamp")
    if abs(int(time.time()) - timestamp_value) > settings.webhook_tolerance_seconds:
        raise HTTPException(status_code=401, detail="Webhook timestamp is outside the allowed window")
    signed_content = timestamp.encode("ascii") + b"." + body
    expected = hmac.new(secret.encode("utf-8"), signed_content, hashlib.sha256).hexdigest()
    supplied = signature.removeprefix("sha256=").strip()
    if not hmac.compare_digest(expected, supplied):
        raise HTTPException(status_code=401, detail="Invalid webhook signature")
    set_verified_provider_webhook(db, True)

    try:
        event = json.loads(body)
        event_id = str(event["event_id"])
        provider_reference = str(event["provider_reference"])
        outcome = str(event["status"])
    except (ValueError, KeyError, TypeError):
        raise HTTPException(status_code=400, detail="Malformed provider event")
    if not event_id or len(event_id) > 160 or outcome not in {"succeeded", "failed"}:
        raise HTTPException(status_code=422, detail="Unsupported provider event")
    payload_hash = hashlib.sha256(body).hexdigest()
    duplicate = db.scalar(select(ProviderWebhookEvent).where(
        ProviderWebhookEvent.provider == provider,
        ProviderWebhookEvent.event_id == event_id,
    ))
    if duplicate:
        if duplicate.payload_hash != payload_hash:
            raise HTTPException(status_code=409, detail="Webhook event ID was reused with different content")
        return {"accepted": True, "duplicate": True}

    set_provider_webhook_mode(db, True)
    attempt = db.scalar(select(PaymentAttempt).where(
        PaymentAttempt.provider == provider,
        PaymentAttempt.provider_reference == provider_reference,
    ).with_for_update())
    if not attempt:
        raise HTTPException(status_code=404, detail="Provider payment attempt not found")
    set_tenant_context(db, attempt.organization_id)
    set_provider_webhook_mode(db, False)
    target_status = ProviderAttemptStatus.SUCCEEDED if outcome == "succeeded" else ProviderAttemptStatus.FAILED
    if attempt.status != ProviderAttemptStatus.PENDING and attempt.status != target_status:
        raise HTTPException(status_code=409, detail="Provider attempt is already in a different terminal state")
    intent = db.get(PaymentIntent, attempt.payment_intent_id)
    if attempt.status == ProviderAttemptStatus.PENDING:
        attempt.status = target_status
        if intent:
            intent.status = PaymentIntentStatus.SUCCEEDED if outcome == "succeeded" else PaymentIntentStatus.FAILED
    receipt = ProviderWebhookEvent(
        provider=provider, event_id=event_id, payload_hash=payload_hash,
        processed_at=datetime.now(timezone.utc),
    )
    db.add(receipt)
    db.add(AuditEvent(actor_user_id=None, organization_id=attempt.organization_id,
                      action=f"provider.webhook.{outcome}",
                      resource_type="payment_attempt", resource_id=str(attempt.id)))
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        duplicate = db.scalar(select(ProviderWebhookEvent).where(
            ProviderWebhookEvent.provider == provider,
            ProviderWebhookEvent.event_id == event_id,
        ))
        if duplicate and duplicate.payload_hash == payload_hash:
            return {"accepted": True, "duplicate": True}
        raise HTTPException(status_code=409, detail="Webhook event conflicts with an existing event")
    return {"accepted": True, "duplicate": False, "payment_status": target_status.value}


@router.get("/providers/capabilities")
def provider_capabilities():
    return get_provider_capabilities()


router.include_router(pos_router)
