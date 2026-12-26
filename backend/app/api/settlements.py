"""Finance-controlled provider settlement import, matching, and approval."""
from datetime import datetime, timezone
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from app.api.deps import get_current_user
from app.api.organizations import require_org_role
from app.db.session import get_db
from app.core.tenant import set_tenant_context
from app.models.identity import AuditEvent, MembershipRole, Organization, OrganizationType, User
from app.models.payment_intent import PaymentIntent
from app.models.provider import PaymentAttempt, ProviderAttemptStatus, ProviderCode
from app.models.ledger import LedgerAccount, LedgerAccountType
from app.schemas.ledger import JournalEntryCreate, JournalLineCreate
from app.services.ledger import post_journal_entry
from app.models.settlement import SettlementBatch, SettlementBatchStatus, SettlementLine, SettlementLineStatus
from app.models.member import Member, MemberStatus
from app.models.loyalty import LoyaltyProgram, PointTransaction, PointTransactionType
from app.schemas.settlement import SettlementApproval, SettlementBatchCreate

router = APIRouter(prefix="/organizations", tags=["settlements"])
IMPORT_ROLES = {MembershipRole.SUPER_ADMIN, MembershipRole.FINANCE_DIRECTOR}
APPROVAL_ROLES = {MembershipRole.SUPER_ADMIN, MembershipRole.FINANCE_DIRECTOR}


def _require_finance_role(db: Session, user: User, organization_id: UUID, roles: set[MembershipRole]) -> Organization:
    require_org_role(db, user, organization_id, roles)
    organization = db.get(Organization, organization_id)
    if not organization or organization.organization_type != OrganizationType.PARTNER or not organization.is_active:
        raise HTTPException(status_code=404, detail="Partner organization not found")
    return organization


def _batch_response(db: Session, batch: SettlementBatch) -> dict:
    # Reassert the owning tenant before reading child rows. This keeps the
    # response correct after commit boundaries and makes the RLS dependency explicit.
    set_tenant_context(db, batch.organization_id)
    lines = db.scalars(select(SettlementLine).where(
        SettlementLine.batch_id == batch.id
    ).order_by(SettlementLine.id)).all()
    return {
        "id": str(batch.id), "organization_id": str(batch.organization_id),
        "provider": batch.provider.value, "statement_reference": batch.statement_reference,
        "currency": batch.currency, "statement_date": batch.statement_date.isoformat(),
        "total_amount_minor": batch.total_amount_minor, "status": batch.status.value,
        "imported_by_user_id": str(batch.imported_by_user_id),
        "approved_by_user_id": str(batch.approved_by_user_id) if batch.approved_by_user_id else None,
        "journal_entry_id": str(batch.journal_entry_id) if batch.journal_entry_id else None,
        "lines": [{
            "provider_reference": line.provider_reference,
            "payment_attempt_id": str(line.payment_attempt_id) if line.payment_attempt_id else None,
            "amount_minor": line.amount_minor, "status": line.status.value,
        } for line in lines],
    }


@router.post("/{organization_id}/settlements/batches", status_code=status.HTTP_201_CREATED)
def import_settlement_batch(organization_id: UUID, payload: SettlementBatchCreate,
                            db: Session = Depends(get_db),
                            user: User = Depends(get_current_user)):
    _require_finance_role(db, user, organization_id, IMPORT_ROLES)
    if payload.statement_date.tzinfo is None:
        raise HTTPException(status_code=422, detail="statement_date must include a timezone")
    references = [line.provider_reference for line in payload.lines]
    if len(references) != len(set(references)):
        raise HTTPException(status_code=422, detail="Statement contains duplicate provider references")
    provider = ProviderCode(payload.provider)
    total = sum(line.amount_minor for line in payload.lines)
    batch = SettlementBatch(
        organization_id=organization_id, provider=provider,
        statement_reference=payload.statement_reference,
        currency=payload.currency, statement_date=payload.statement_date,
        total_amount_minor=total, status=SettlementBatchStatus.MATCHED,
        imported_by_user_id=user.id,
    )
    db.add(batch)
    try:
        db.flush()
        for line in payload.lines:
            match = db.execute(
                select(PaymentAttempt, PaymentIntent).join(
                    PaymentIntent, PaymentIntent.id == PaymentAttempt.payment_intent_id
                ).where(
                    PaymentAttempt.organization_id == organization_id,
                    PaymentAttempt.provider == provider,
                    PaymentAttempt.provider_reference == line.provider_reference,
                    PaymentAttempt.status == ProviderAttemptStatus.SUCCEEDED,
                )
            ).first()
            line_status = SettlementLineStatus.UNMATCHED
            attempt_id = None
            if match:
                attempt, intent = match
                if intent.currency == payload.currency and intent.amount_minor == line.amount_minor:
                    line_status = SettlementLineStatus.MATCHED
                    attempt_id = attempt.id
                else:
                    line_status = SettlementLineStatus.AMOUNT_MISMATCH
            else:
                line_status = SettlementLineStatus.UNMATCHED
            db.add(SettlementLine(
                batch_id=batch.id, provider_reference=line.provider_reference,
                payment_attempt_id=attempt_id, amount_minor=line.amount_minor,
                status=line_status,
            ))
            if line_status != SettlementLineStatus.MATCHED:
                batch.status = SettlementBatchStatus.EXCEPTION
        db.add(AuditEvent(actor_user_id=user.id, organization_id=organization_id,
                          action="settlement.batch.import", resource_type="settlement_batch",
                          resource_id=str(batch.id)))
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Settlement statement reference or line already exists")
    return _batch_response(db, batch)


@router.get("/{organization_id}/settlements/batches")
def list_settlement_batches(organization_id: UUID,
                            limit: int = Query(default=50, ge=1, le=100),
                            offset: int = Query(default=0, ge=0),
                            db: Session = Depends(get_db),
                            user: User = Depends(get_current_user)):
    _require_finance_role(db, user, organization_id, IMPORT_ROLES | APPROVAL_ROLES)
    batches = db.scalars(select(SettlementBatch).where(
        SettlementBatch.organization_id == organization_id
    ).order_by(SettlementBatch.created_at.desc()).limit(limit).offset(offset)).all()
    return [_batch_response(db, batch) for batch in batches]


@router.post("/{organization_id}/settlements/batches/{batch_id}/approve")
def approve_settlement_batch(organization_id: UUID, batch_id: UUID,
                             payload: SettlementApproval,
                             db: Session = Depends(get_db),
                             user: User = Depends(get_current_user)):
    _require_finance_role(db, user, organization_id, APPROVAL_ROLES)
    batch = db.scalar(select(SettlementBatch).where(
        SettlementBatch.id == batch_id,
        SettlementBatch.organization_id == organization_id,
    ).with_for_update())
    if not batch:
        raise HTTPException(status_code=404, detail="Settlement batch not found")
    if batch.status == SettlementBatchStatus.APPROVED:
        return _batch_response(db, batch)
    if batch.imported_by_user_id == user.id:
        raise HTTPException(status_code=403, detail="Settlement importer cannot approve the same batch")
    if batch.status != SettlementBatchStatus.MATCHED:
        raise HTTPException(status_code=409, detail="Only fully matched settlement batches can be approved")
    lines = db.scalars(select(SettlementLine).where(
        SettlementLine.batch_id == batch.id
    ).with_for_update()).all()
    if not lines or any(line.status != SettlementLineStatus.MATCHED or not line.payment_attempt_id for line in lines):
        raise HTTPException(status_code=409, detail="Every settlement line must be matched")
    if payload.cash_account_id == payload.merchant_payable_account_id:
        raise HTTPException(status_code=422, detail="Cash and merchant payable accounts must be different")
    accounts = db.scalars(select(LedgerAccount).where(
        LedgerAccount.organization_id == organization_id,
        LedgerAccount.id.in_([payload.cash_account_id, payload.merchant_payable_account_id]),
        LedgerAccount.is_active.is_(True),
    )).all()
    account_map = {account.id: account for account in accounts}
    if len(account_map) != 2:
        raise HTTPException(status_code=422, detail="Settlement ledger accounts must be active and belong to this partner")
    cash_account = account_map[payload.cash_account_id]
    payable_account = account_map[payload.merchant_payable_account_id]
    if cash_account.currency != batch.currency or payable_account.currency != batch.currency:
        raise HTTPException(status_code=422, detail="Settlement ledger accounts must use the statement currency")
    if cash_account.account_type != LedgerAccountType.ASSET or payable_account.account_type != LedgerAccountType.LIABILITY:
        raise HTTPException(status_code=422, detail="Select an asset cash account and a liability merchant-payable account")

    journal = post_journal_entry(
        db, organization_id, user,
        JournalEntryCreate(
            currency=batch.currency,
            idempotency_key="settlement-batch-" + str(batch.id),
            description="Settled provider batch " + batch.statement_reference,
            reference_type="settlement_batch",
            reference_id=str(batch.id),
            lines=[
                JournalLineCreate(account_id=cash_account.id, debit_minor=batch.total_amount_minor),
                JournalLineCreate(account_id=payable_account.id, credit_minor=batch.total_amount_minor),
            ],
        ),
        commit=False,
    )
    batch.journal_entry_id = UUID(journal["id"])
    for line in lines:
        attempt = db.scalar(select(PaymentAttempt).where(
            PaymentAttempt.id == line.payment_attempt_id,
            PaymentAttempt.organization_id == organization_id,
            PaymentAttempt.status == ProviderAttemptStatus.SUCCEEDED,
        ).with_for_update())
        if not attempt:
            raise HTTPException(status_code=409, detail="A matched payment attempt is no longer eligible for settlement")
        attempt.status = ProviderAttemptStatus.SETTLED
        intent = db.get(PaymentIntent, attempt.payment_intent_id)
        if intent and intent.member_id:
            member = db.scalar(select(Member).where(
                Member.id == intent.member_id,
                Member.organization_id == organization_id,
                Member.status == MemberStatus.ACTIVE,
            ))
            program = db.scalar(select(LoyaltyProgram).where(
                LoyaltyProgram.organization_id == organization_id,
                LoyaltyProgram.currency == intent.currency,
                LoyaltyProgram.is_active.is_(True),
            ))
            if member and program and program.earn_points_per_major_unit > 0:
                minor_units_per_major = 1 if intent.currency == "MMK" else 100
                points = (intent.amount_minor // minor_units_per_major) * program.earn_points_per_major_unit
                if points > 0:
                    point_key = "settlement-earn-" + str(attempt.id)
                    existing_points = db.scalar(select(PointTransaction.id).where(
                        PointTransaction.organization_id == organization_id,
                        PointTransaction.idempotency_key == point_key,
                    ))
                    if not existing_points:
                        point_tx = PointTransaction(
                            organization_id=organization_id, program_id=program.id,
                            member_id=member.id, transaction_type=PointTransactionType.EARN,
                            points_delta=points, source_type="settlement",
                            source_id=str(batch.id), idempotency_key=point_key,
                            created_by_user_id=user.id,
                        )
                        db.add(point_tx)
                        db.flush()
                        db.add(AuditEvent(actor_user_id=user.id, organization_id=organization_id,
                                          action="loyalty.points.earn", resource_type="point_transaction",
                                          resource_id=str(point_tx.id)))
    batch.status = SettlementBatchStatus.APPROVED
    batch.approved_by_user_id = user.id
    batch.approved_at = datetime.now(timezone.utc)
    db.add(AuditEvent(actor_user_id=user.id, organization_id=organization_id,
                      action="settlement.batch.approve", resource_type="settlement_batch",
                      resource_id=str(batch.id)))
    db.commit()
    return _batch_response(db, batch)
