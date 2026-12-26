"""Cashier-scoped POS intent creation. No funds are moved by this API."""
from datetime import datetime, timedelta, timezone
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from app.api.deps import get_current_user
from app.api.organizations import require_branch_role
from app.core.tenant import set_tenant_context
from app.core.rate_limit import enforce_rate_limit
from app.core.config import settings
from app.db.session import get_db
from app.models.identity import AuditEvent, Branch, Membership, MembershipRole, User
from app.models.merchant import Merchant, MerchantStatus
from app.models.member import Member, MemberStatus
from app.models.payment_intent import PaymentIntent, PaymentIntentStatus
from app.schemas.payment_intent import PaymentIntentCreate

router = APIRouter(prefix="/organizations", tags=["POS payment intents"])


def _response(intent: PaymentIntent) -> dict:
    return {
        "id": str(intent.id),
        "organization_id": str(intent.organization_id),
        "branch_id": str(intent.branch_id),
        "merchant_id": str(intent.merchant_id),
        "member_id": str(intent.member_id) if intent.member_id else None,
        "subtotal_minor": intent.subtotal_minor,
        "discount_minor": intent.discount_minor,
        "amount_minor": intent.amount_minor,
        "currency": intent.currency,
        "status": intent.status.value,
        "expires_at": intent.expires_at.isoformat(),
        "created_at": intent.created_at.isoformat(),
    }


@router.post("/{organization_id}/branches/{branch_id}/payment-intents",
             status_code=status.HTTP_201_CREATED)
def create_payment_intent(organization_id: UUID, branch_id: UUID,
                          payload: PaymentIntentCreate,
                          db: Session = Depends(get_db),
                          user: User = Depends(get_current_user)):
    require_branch_role(
        db, user, organization_id, branch_id,
        {MembershipRole.CASHIER, MembershipRole.BRANCH_MANAGER},
    )
    merchant = db.scalar(select(Merchant).where(
        Merchant.id == payload.merchant_id,
        Merchant.organization_id == organization_id,
        Merchant.branch_id == branch_id,
        Merchant.status == MerchantStatus.ACTIVE,
    ))
    if not merchant:
        raise HTTPException(status_code=404, detail="Active merchant not found in this branch")
    member = None
    if payload.member_id is not None:
        member = db.scalar(select(Member).where(
            Member.id == payload.member_id,
            Member.organization_id == organization_id,
            Member.status == MemberStatus.ACTIVE,
        ))
        if not member:
            raise HTTPException(status_code=404, detail="Active member not found in this partner")

    existing = db.scalar(select(PaymentIntent).where(
        PaymentIntent.organization_id == organization_id,
        PaymentIntent.idempotency_key == payload.idempotency_key,
    ))
    if existing:
        same_request = (
            existing.branch_id == branch_id
            and existing.merchant_id == merchant.id
            and existing.subtotal_minor == payload.amount_minor
            and existing.currency == payload.currency
            and existing.created_by_user_id == user.id
            and existing.member_id == payload.member_id
        )
        if not same_request:
            raise HTTPException(status_code=409, detail="Idempotency key was already used for a different request")
        return _response(existing)

    enforce_rate_limit(
        "payment-intent-create",
        f"{organization_id}:{user.id}",
        settings.payment_intent_rate_limit_per_minute,
    )

    now = datetime.now(timezone.utc)
    intent = PaymentIntent(
        organization_id=organization_id,
        branch_id=branch_id,
        merchant_id=merchant.id,
        member_id=member.id if member else None,
        created_by_user_id=user.id,
        idempotency_key=payload.idempotency_key,
        subtotal_minor=payload.amount_minor,
        discount_minor=0,
        amount_minor=payload.amount_minor,
        currency=payload.currency,
        status=PaymentIntentStatus.CREATED,
        expires_at=now + timedelta(minutes=15),
    )
    db.add(intent)
    try:
        db.flush()
        db.add(AuditEvent(actor_user_id=user.id, organization_id=organization_id,
                          action="pos.payment_intent.create",
                          resource_type="payment_intent", resource_id=str(intent.id)))
        db.commit()
    except IntegrityError:
        db.rollback()
        # Rollback ends the failed transaction. Re-establish trusted request
        # context before reading the winning row under forced tenant RLS.
        set_tenant_context(db, organization_id)
        # A concurrent request may have won the idempotency-key race.
        winner = db.scalar(select(PaymentIntent).where(
            PaymentIntent.organization_id == organization_id,
            PaymentIntent.idempotency_key == payload.idempotency_key,
        ))
        if winner and (
            winner.branch_id == branch_id
            and winner.merchant_id == merchant.id
            and winner.subtotal_minor == payload.amount_minor
            and winner.currency == payload.currency
            and winner.created_by_user_id == user.id
            and winner.member_id == payload.member_id
        ):
            return _response(winner)
        raise HTTPException(status_code=409, detail="Idempotency key has already been used")
    return _response(intent)



@router.get("/{organization_id}/branches/{branch_id}/payment-intents")
def list_payment_intents(organization_id: UUID, branch_id: UUID,
                         limit: int = 50, offset: int = 0,
                         db: Session = Depends(get_db),
                         user: User = Depends(get_current_user)):
    if limit < 1 or limit > 100 or offset < 0:
        raise HTTPException(status_code=422, detail="Invalid pagination parameters")
    partner_admin = db.scalar(select(Membership.id).where(
        Membership.user_id == user.id,
        Membership.organization_id == organization_id,
        Membership.branch_id.is_(None),
        Membership.role == MembershipRole.PARTNER_ADMIN,
        Membership.is_active.is_(True),
    ))
    if partner_admin:
        set_tenant_context(db, organization_id)
        branch = db.scalar(select(Branch).where(
            Branch.id == branch_id, Branch.organization_id == organization_id,
            Branch.is_active.is_(True),
        ))
        if not branch:
            raise HTTPException(status_code=404, detail="Active branch not found")
    else:
        require_branch_role(
            db, user, organization_id, branch_id,
            {MembershipRole.CASHIER, MembershipRole.BRANCH_MANAGER},
        )
    intents = db.scalars(select(PaymentIntent).where(
        PaymentIntent.organization_id == organization_id,
        PaymentIntent.branch_id == branch_id,
    ).order_by(PaymentIntent.created_at.desc()).limit(limit).offset(offset)).all()
    return [_response(intent) for intent in intents]
