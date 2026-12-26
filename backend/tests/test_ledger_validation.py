import pytest
from fastapi import HTTPException
from uuid import uuid4
from app.models.identity import User
from app.schemas.ledger import JournalEntryCreate, JournalLineCreate
from app.services.ledger import post_journal_entry


class EmptySession:
    def execute(self, query, params=None):
        return None

    def scalar(self, query):
        return None


def make_payload(lines):
    return JournalEntryCreate(
        currency="MMK",
        idempotency_key="ledger-test-key-0001",
        description="Test posting",
        lines=lines,
    )


def test_ledger_rejects_unbalanced_entry_before_database_write():
    payload = make_payload([
        JournalLineCreate(account_id=uuid4(), debit_minor=100),
        JournalLineCreate(account_id=uuid4(), credit_minor=90),
    ])
    with pytest.raises(HTTPException) as exc:
        post_journal_entry(EmptySession(), uuid4(), User(id=uuid4()), payload)
    assert exc.value.status_code == 422
    assert "balance" in exc.value.detail.lower()


@pytest.mark.parametrize(
    "line",
    [
        JournalLineCreate(account_id=uuid4(), debit_minor=0, credit_minor=0),
        JournalLineCreate(account_id=uuid4(), debit_minor=100, credit_minor=100),
    ],
)
def test_ledger_rejects_lines_with_zero_or_two_sides(line):
    payload = make_payload([line, JournalLineCreate(account_id=uuid4(), credit_minor=100)])
    with pytest.raises(HTTPException) as exc:
        post_journal_entry(EmptySession(), uuid4(), User(id=uuid4()), payload)
    assert exc.value.status_code == 422
    assert "either a debit or a credit" in exc.value.detail


def test_ledger_requires_positive_balanced_totals():
    payload = make_payload([
        JournalLineCreate(account_id=uuid4(), debit_minor=0),
        JournalLineCreate(account_id=uuid4(), credit_minor=0),
    ])
    with pytest.raises(HTTPException) as exc:
        post_journal_entry(EmptySession(), uuid4(), User(id=uuid4()), payload)
    assert exc.value.status_code == 422
