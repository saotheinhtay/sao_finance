from typing import Literal
from uuid import UUID
from pydantic import BaseModel, Field


class PaymentIntentCreate(BaseModel):
    merchant_id: UUID
    member_id: UUID | None = None
    amount_minor: int = Field(gt=0, le=10**14)
    currency: Literal["MMK", "THB"]
    idempotency_key: str = Field(min_length=16, max_length=128, pattern=r"^[A-Za-z0-9._:-]+$")
