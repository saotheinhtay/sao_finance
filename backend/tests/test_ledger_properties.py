"""Property-based PostgreSQL tests for ledger invariants."""
from uuid import uuid4

import pytest
from fastapi import HTTPException
from hypothesis import given, settings, strategies as st

from app.core.tenant import set_tenant_context
from app.db.session import SessionLocal
from app.models.identity import Organization, OrganizationType, User
from app.models.ledger import LedgerAccount, LedgerAccountType
from app.schemas.ledger import JournalEntryCreate, JournalLineCreate
from app.services.ledger import post_journal_entry

def make_ledger_fixture():
    suffix = uuid4().hex[:12].upper()
    with SessionLocal() as db:
        organization = Organization(
            organization_type=OrganizationType.HOLDING,
            name="Property Test Holding",
            code=f"PROP-{suffix}",
        )
        user = User(
            email=f"ledger-property-{suffix.lower()}@example.test",
            full_name="Ledger Property Test",
            password_hash="unused",
        )
        db.add_all([organization, user])
        db.flush()
        set_tenant_context(db, organization.id)
        debit = LedgerAccount(
            organization_id=organization.id, code="CASH", name="Cash",
            account_type=LedgerAccountType.ASSET, currency="MMK",
        )
        credit = LedgerAccount(
            organization_id=organization.id, code="REVENUE", name="Revenue",
            account_type=LedgerAccountType.REVENUE, currency="MMK",
        )
        db.add_all([debit, credit])
        db.commit()
        return organization.id, user.id, debit.id, credit.id




AMOUNTS = st.integers(min_value=1, max_value=10**9)


@settings(max_examples=8, deadline=None)
@given(amount=AMOUNTS)
def test_property_balanced_posting_preserves_debit_credit_equality(amount: int):
    organization_id, user_id, debit_id, credit_id = make_ledger_fixture()
    payload = JournalEntryCreate(
        currency="MMK",
        idempotency_key=f"prop-balance-{uuid4().hex}",
        description="Property balance invariant",
        lines=[
            JournalLineCreate(account_id=debit_id, debit_minor=amount),
            JournalLineCreate(account_id=credit_id, credit_minor=amount),
        ],
    )

    with SessionLocal() as db:
        set_tenant_context(db, organization_id)
        actor = db.get(User, user_id)
        result = post_journal_entry(db, organization_id, actor, payload)
        debits = sum(line["debit_minor"] for line in result["lines"])
        credits = sum(line["credit_minor"] for line in result["lines"])
        assert debits == credits == amount


@settings(max_examples=8, deadline=None)
@given(amount=AMOUNTS)
def test_property_idempotent_replay_returns_same_entry_and_conflict_is_rejected(amount: int):
    organization_id, user_id, debit_id, credit_id = make_ledger_fixture()
    key = f"prop-idempotency-{uuid4().hex}"
    original = JournalEntryCreate(
        currency="MMK",
        idempotency_key=key,
        description="Property idempotency invariant",
        lines=[
            JournalLineCreate(account_id=debit_id, debit_minor=amount),
            JournalLineCreate(account_id=credit_id, credit_minor=amount),
        ],
    )
    changed_amount = amount + 1
    changed = JournalEntryCreate(
        currency="MMK",
        idempotency_key=key,
        description="Property idempotency invariant",
        lines=[
            JournalLineCreate(account_id=debit_id, debit_minor=changed_amount),
            JournalLineCreate(account_id=credit_id, credit_minor=changed_amount),
        ],
    )

    with SessionLocal() as db:
        set_tenant_context(db, organization_id)
        actor = db.get(User, user_id)
        first = post_journal_entry(db, organization_id, actor, original)
        replay = post_journal_entry(db, organization_id, actor, original)
        assert replay["id"] == first["id"]
        with pytest.raises(HTTPException) as exc:
            post_journal_entry(db, organization_id, actor, changed)
        assert exc.value.status_code == 409


@settings(max_examples=8, deadline=None)
@given(amount=AMOUNTS, currency=st.sampled_from(["MMK", "THB"]))
def test_property_currency_isolation_rejects_entry_currency_mismatch(amount: int, currency: str):
    organization_id, user_id, debit_id, credit_id = make_ledger_fixture()
    payload = JournalEntryCreate(
        currency=currency,
        idempotency_key=f"prop-currency-{uuid4().hex}",
        description="Property currency isolation invariant",
        lines=[
            JournalLineCreate(account_id=debit_id, debit_minor=amount),
            JournalLineCreate(account_id=credit_id, credit_minor=amount),
        ],
    )

    with SessionLocal() as db:
        set_tenant_context(db, organization_id)
        actor = db.get(User, user_id)
        if currency == "MMK":
            result = post_journal_entry(db, organization_id, actor, payload)
            assert result["currency"] == "MMK"
        else:
            with pytest.raises(HTTPException) as exc:
                post_journal_entry(db, organization_id, actor, payload)
            assert exc.value.status_code == 422
