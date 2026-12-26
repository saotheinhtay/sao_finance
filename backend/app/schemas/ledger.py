from typing import Literal
from uuid import UUID
from pydantic import BaseModel, Field
from app.models.ledger import LedgerAccountType


class LedgerAccountCreate(BaseModel):
    code: str = Field(min_length=2, max_length=40, pattern=r"^[A-Za-z0-9._-]+$")
    name: str = Field(min_length=2, max_length=160)
    account_type: LedgerAccountType
    currency: Literal["MMK", "THB"]


class JournalLineCreate(BaseModel):
    account_id: UUID
    debit_minor: int = Field(default=0, ge=0, le=10**15)
    credit_minor: int = Field(default=0, ge=0, le=10**15)
    memo: str | None = Field(default=None, max_length=255)


class JournalEntryCreate(BaseModel):
    currency: Literal["MMK", "THB"]
    idempotency_key: str = Field(min_length=16, max_length=128, pattern=r"^[A-Za-z0-9._:-]+$")
    description: str = Field(min_length=2, max_length=255)
    reference_type: str | None = Field(default=None, max_length=80)
    reference_id: str | None = Field(default=None, max_length=100)
    lines: list[JournalLineCreate] = Field(min_length=2, max_length=100)


class JournalReverse(BaseModel):
    idempotency_key: str = Field(min_length=16, max_length=128, pattern=r"^[A-Za-z0-9._:-]+$")
    description: str | None = Field(default=None, max_length=255)
