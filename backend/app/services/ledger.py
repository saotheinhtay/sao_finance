"""Application service enforcing double-entry and immutable posting rules."""
import hashlib
import json
from datetime import datetime, timezone
from uuid import UUID
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from app.core.tenant import set_tenant_context, set_user_context
from app.models.identity import AuditEvent, User
from app.models.ledger import JournalEntry, JournalLine, LedgerAccount
from app.schemas.ledger import JournalEntryCreate


def _fingerprint(payload: dict) -> str:
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _entry_response(db: Session, entry: JournalEntry) -> dict:
    lines = db.scalars(select(JournalLine).where(
        JournalLine.journal_entry_id == entry.id
    ).order_by(JournalLine.line_number)).all()
    return {
        "id": str(entry.id), "organization_id": str(entry.organization_id),
        "currency": entry.currency, "description": entry.description,
        "reference_type": entry.reference_type, "reference_id": entry.reference_id,
        "reversal_of_entry_id": str(entry.reversal_of_entry_id) if entry.reversal_of_entry_id else None,
        "posted_at": entry.posted_at.isoformat(),
        "lines": [{
            "account_id": str(line.account_id), "line_number": line.line_number,
            "debit_minor": line.debit_minor, "credit_minor": line.credit_minor,
            "memo": line.memo,
        } for line in lines],
    }


def post_journal_entry(db: Session, organization_id: UUID, actor: User,
                       payload: JournalEntryCreate,
                       reversal_of_entry_id: UUID | None = None,
                       commit: bool = True) -> dict:
    # The service receives the actor only from trusted application code.
    set_user_context(db, actor.id)
    set_tenant_context(db, organization_id)
    line_data = [line.model_dump(mode="json") for line in payload.lines]
    request_data = {
        "currency": payload.currency, "description": payload.description.strip(),
        "reference_type": payload.reference_type, "reference_id": payload.reference_id,
        "lines": line_data, "reversal_of_entry_id": str(reversal_of_entry_id) if reversal_of_entry_id else None,
    }
    request_hash = _fingerprint(request_data)
    existing = db.scalar(select(JournalEntry).where(
        JournalEntry.organization_id == organization_id,
        JournalEntry.idempotency_key == payload.idempotency_key,
    ))
    if existing:
        if existing.request_hash != request_hash:
            raise HTTPException(status_code=409, detail="Idempotency key was used for a different journal entry")
        return _entry_response(db, existing)

    debit_total = 0
    credit_total = 0
    account_ids = set()
    for line in payload.lines:
        if (line.debit_minor > 0) == (line.credit_minor > 0):
            raise HTTPException(status_code=422, detail="Each journal line must contain either a debit or a credit")
        debit_total += line.debit_minor
        credit_total += line.credit_minor
        account_ids.add(line.account_id)
    if debit_total <= 0 or debit_total != credit_total:
        raise HTTPException(status_code=422, detail="Journal entry must balance to a positive amount")

    accounts = db.scalars(select(LedgerAccount).where(
        LedgerAccount.organization_id == organization_id,
        LedgerAccount.id.in_(account_ids),
        LedgerAccount.is_active.is_(True),
    )).all()
    account_map = {account.id: account for account in accounts}
    if len(account_map) != len(account_ids):
        raise HTTPException(status_code=422, detail="Every account must be active and belong to this organization")
    if any(account.currency != payload.currency for account in accounts):
        raise HTTPException(status_code=422, detail="All journal accounts must use the entry currency")

    entry = JournalEntry(
        organization_id=organization_id, currency=payload.currency,
        idempotency_key=payload.idempotency_key, request_hash=request_hash,
        description=payload.description.strip(), reference_type=payload.reference_type,
        reference_id=payload.reference_id, reversal_of_entry_id=reversal_of_entry_id,
        created_by_user_id=actor.id, posted_at=datetime.now(timezone.utc),
    )
    db.add(entry)
    try:
        db.flush()
        for number, line in enumerate(payload.lines, start=1):
            db.add(JournalLine(
                journal_entry_id=entry.id, account_id=line.account_id,
                line_number=number, debit_minor=line.debit_minor,
                credit_minor=line.credit_minor, memo=line.memo,
            ))
        db.add(AuditEvent(actor_user_id=actor.id, organization_id=organization_id,
                          action="ledger.journal.post", resource_type="journal_entry",
                          resource_id=str(entry.id)))
        db.flush()
        if commit:
            db.commit()
    except IntegrityError:
        db.rollback()
        winner = db.scalar(select(JournalEntry).where(
            JournalEntry.organization_id == organization_id,
            JournalEntry.idempotency_key == payload.idempotency_key,
        ))
        if winner and winner.request_hash == request_hash:
            return _entry_response(db, winner)
        raise HTTPException(status_code=409, detail="Journal entry conflicts with an existing idempotency or reversal record")
    return _entry_response(db, entry)
