from datetime import datetime
from typing import Literal
from pydantic import BaseModel, Field


class SettlementLineCreate(BaseModel):
    provider_reference: str = Field(min_length=1, max_length=160)
    amount_minor: int = Field(gt=0, le=10**15)


class SettlementBatchCreate(BaseModel):
    provider: Literal["mock", "mmpay", "promptpay"]
    statement_reference: str = Field(min_length=2, max_length=160)
    currency: Literal["MMK", "THB"]
    statement_date: datetime
    lines: list[SettlementLineCreate] = Field(min_length=1, max_length=10000)


from uuid import UUID


class SettlementApproval(BaseModel):
    cash_account_id: UUID
    merchant_payable_account_id: UUID
