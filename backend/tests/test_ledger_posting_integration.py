"""PostgreSQL integration tests for the double-entry ledger."""
from uuid import UUID, uuid4
import pytest
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.exc import DBAPIError
from app.db.session import SessionLocal
from app.core.tenant import set_tenant_context
from app.models.identity import Organization, OrganizationType, User
from app.models.ledger import LedgerAccount, LedgerAccountType, JournalEntry, JournalLine
from app.schemas.ledger import JournalEntryCreate, JournalLineCreate
from app.services.ledger import post_journal_entry


def make_ledger_fixture():
    suffix = uuid4().hex[:12]
    with SessionLocal() as db:
        org = Organization(
            organization_type=OrganizationType.HOLDING,
            name="Ledger Test Holding",
            code=f"LGR-{suffix.upper()}",
        )
        user = User(
            email=f"ledger-{suffix}@example.test",
            full_name="Ledger Test User",
            password_hash="not-used-in-this-test",
        )
        db.add_all([org, user])
        db.flush()
        set_tenant_context(db, org.id)
        debit = LedgerAccount(
            organization_id=org.id, code="CASH", name="Cash",
            account_type=LedgerAccountType.ASSET, currency="MMK",
        )
        credit = LedgerAccount(
            organization_id=org.id, code="REVENUE", name="Revenue",
            account_type=LedgerAccountType.REVENUE, currency="MMK",
        )
        db.add_all([debit, credit])
        db.commit()
        return org.id, user.id, debit.id, credit.id


def test_posting_is_balanced_idempotent_and_immutable():
    organization_id, user_id, debit_id, credit_id = make_ledger_fixture()
    key = f"ledger-post-{uuid4().hex}"
    payload = JournalEntryCreate(
        currency="MMK",
        idempotency_key=key,
        description="POS settlement test",
        lines=[
            JournalLineCreate(account_id=debit_id, debit_minor=25000),
            JournalLineCreate(account_id=credit_id, credit_minor=25000),
        ],
    )

    with SessionLocal() as db:
        set_tenant_context(db, organization_id)
        actor = db.get(User, user_id)
        first = post_journal_entry(db, organization_id, actor, payload)
        replay = post_journal_entry(db, organization_id, actor, payload)
        assert first["id"] == replay["id"]
        assert sum(line["debit_minor"] for line in first["lines"]) == 25000
        assert sum(line["credit_minor"] for line in first["lines"]) == 25000
        entry = db.get(JournalEntry, UUID(first["id"]))
        entry.description = "Attempted mutation"
        with pytest.raises(DBAPIError):
            db.commit()
        db.rollback()


def test_idempotency_key_cannot_be_reused_for_different_payload():
    organization_id, user_id, debit_id, credit_id = make_ledger_fixture()
    key = f"ledger-conflict-{uuid4().hex}"
    with SessionLocal() as db:
        set_tenant_context(db, organization_id)
        actor = db.get(User, user_id)
        original = JournalEntryCreate(
            currency="MMK", idempotency_key=key, description="Original",
            lines=[
                JournalLineCreate(account_id=debit_id, debit_minor=100),
                JournalLineCreate(account_id=credit_id, credit_minor=100),
            ],
        )
        post_journal_entry(db, organization_id, actor, original)
        changed = JournalEntryCreate(
            currency="MMK", idempotency_key=key, description="Changed",
            lines=[
                JournalLineCreate(account_id=debit_id, debit_minor=200),
                JournalLineCreate(account_id=credit_id, credit_minor=200),
            ],
        )
        with pytest.raises(HTTPException) as exc:
            post_journal_entry(db, organization_id, actor, changed)
        assert exc.value.status_code == 409


def test_cross_tenant_ledger_account_is_rejected():
    organization_id, user_id, debit_id, credit_id = make_ledger_fixture()
    other_org_id, _, other_debit_id, _ = make_ledger_fixture()
    payload = JournalEntryCreate(
        currency="MMK",
        idempotency_key=f"ledger-cross-{uuid4().hex}",
        description="Cross tenant attempt",
        lines=[
            JournalLineCreate(account_id=debit_id, debit_minor=100),
            JournalLineCreate(account_id=other_debit_id, credit_minor=100),
        ],
    )
    with SessionLocal() as db:
        set_tenant_context(db, organization_id)
        actor = db.get(User, user_id)
        with pytest.raises(HTTPException) as exc:
            post_journal_entry(db, organization_id, actor, payload)
        assert exc.value.status_code == 422
