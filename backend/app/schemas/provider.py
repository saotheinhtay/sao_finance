from typing import Literal
from pydantic import BaseModel, Field


class PaymentAttemptCreate(BaseModel):
    provider: Literal["mock", "mmpay", "promptpay"]
    idempotency_key: str = Field(min_length=16, max_length=128, pattern=r"^[A-Za-z0-9._:-]+$")
