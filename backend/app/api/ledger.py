"""Tenant-scoped chart of accounts and double-entry journal endpoints."""
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from app.api.deps import get_current_user
from app.api.organizations import require_org_role
from app.db.session import get_db
from app.models.identity import AuditEvent, MembershipRole, Organization, OrganizationType, User
from app.models.ledger import JournalEntry, JournalLine, LedgerAccount
from app.schemas.ledger import LedgerAccountCreate, JournalEntryCreate, JournalReverse
from app.services.ledger import _entry_response, post_journal_entry

router = APIRouter(prefix="/organizations", tags=["ledger"])
FINANCE_ROLES = {MembershipRole.SUPER_ADMIN, MembershipRole.FINANCE_DIRECTOR, MembershipRole.PARTNER_ADMIN}


def _require_finance(db: Session, user: User, organization_id: UUID) -> None:
    require_org_role(db, user, organization_id, FINANCE_ROLES)
    organization = db.get(Organization, organization_id)
    if not organization or not organization.is_active:
        raise HTTPException(status_code=404, detail="Organization not found")


@router.post("/{organization_id}/ledger/accounts", status_code=status.HTTP_201_CREATED)
def create_ledger_account(organization_id: UUID, payload: LedgerAccountCreate,
                          db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    _require_finance(db, user, organization_id)
    account = LedgerAccount(
        organization_id=organization_id, code=payload.code.strip().upper(),
        name=payload.name.strip(), account_type=payload.account_type,
        currency=payload.currency, is_active=True,
    )
    db.add(account)
    try:
        db.flush()
        db.add(AuditEvent(actor_user_id=user.id, organization_id=organization_id,
                          action="ledger.account.create", resource_type="ledger_account",
                          resource_id=str(account.id)))
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Account code already exists for this currency")
    return {"id": str(account.id), "code": account.code, "name": account.name,
            "account_type": account.account_type.value, "currency": account.currency,
            "is_active": account.is_active}


@router.get("/{organization_id}/ledger/accounts")
def list_ledger_accounts(organization_id: UUID, currency: str | None = None,
                         db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    _require_finance(db, user, organization_id)
    query = select(LedgerAccount).where(LedgerAccount.organization_id == organization_id)
    if currency is not None:
        if currency not in {"MMK", "THB"}:
            raise HTTPException(status_code=422, detail="Currency must be MMK or THB")
        query = query.where(LedgerAccount.currency == currency)
    accounts = db.scalars(query.order_by(LedgerAccount.code)).all()
    return [{"id": str(a.id), "code": a.code, "name": a.name,
             "account_type": a.account_type.value, "currency": a.currency,
             "is_active": a.is_active} for a in accounts]


@router.post("/{organization_id}/ledger/journal-entries", status_code=status.HTTP_201_CREATED)
def create_journal_entry(organization_id: UUID, payload: JournalEntryCreate,
                         db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    _require_finance(db, user, organization_id)
    return post_journal_entry(db, organization_id, user, payload)


@router.get("/{organization_id}/ledger/journal-entries")
def list_journal_entries(organization_id: UUID, limit: int = Query(default=50, ge=1, le=100),
                         offset: int = Query(default=0, ge=0),
                         db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    _require_finance(db, user, organization_id)
    entries = db.scalars(select(JournalEntry).where(
        JournalEntry.organization_id == organization_id
    ).order_by(JournalEntry.posted_at.desc()).limit(limit).offset(offset)).all()
    return [_entry_response(db, entry) for entry in entries]


@router.post("/{organization_id}/ledger/journal-entries/{entry_id}/reverse",
             status_code=status.HTTP_201_CREATED)
def reverse_journal_entry(organization_id: UUID, entry_id: UUID,
                          payload: JournalReverse,
                          db: Session = Depends(get_db),
                          user: User = Depends(get_current_user)):
    _require_finance(db, user, organization_id)
    original = db.scalar(select(JournalEntry).where(
        JournalEntry.id == entry_id,
        JournalEntry.organization_id == organization_id,
    ).with_for_update())
    if not original:
        raise HTTPException(status_code=404, detail="Journal entry not found")
    existing_reversal = db.scalar(select(JournalEntry).where(
        JournalEntry.reversal_of_entry_id == original.id
    ))
    if existing_reversal:
        if existing_reversal.idempotency_key == payload.idempotency_key:
            return _entry_response(db, existing_reversal)
        raise HTTPException(status_code=409, detail="Journal entry has already been reversed")
    original_lines = db.scalars(select(JournalLine).where(
        JournalLine.journal_entry_id == original.id
    ).order_by(JournalLine.line_number)).all()
    if original.reversal_of_entry_id is not None:
        raise HTTPException(status_code=409, detail="A reversal entry cannot itself be reversed")
    from app.schemas.ledger import JournalLineCreate
    reverse_payload = JournalEntryCreate(
        currency=original.currency,
        idempotency_key=payload.idempotency_key,
        description=(payload.description or f"Reversal: {original.description}")[:255],
        reference_type="reversal",
        reference_id=str(original.id),
        lines=[JournalLineCreate(
            account_id=line.account_id,
            debit_minor=line.credit_minor,
            credit_minor=line.debit_minor,
            memo=f"Reversal: {line.memo}" if line.memo else "Reversal",
        ) for line in original_lines],
    )
    return post_journal_entry(db, organization_id, user, reverse_payload,
                              reversal_of_entry_id=original.id)
