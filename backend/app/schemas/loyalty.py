from uuid import UUID
from typing import Literal
from pydantic import BaseModel, Field


class LoyaltyProgramCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    currency: Literal["MMK", "THB"]
    earn_points_per_major_unit: int = Field(default=1, ge=0, le=10000)


class LoyaltyTierCreate(BaseModel):
    program_id: UUID
    code: str = Field(min_length=2, max_length=40, pattern=r"^[A-Za-z0-9_-]+$")
    name: str = Field(min_length=2, max_length=100)
    min_lifetime_points: int = Field(ge=0, le=10**15)
    discount_bps: int = Field(default=0, ge=0, le=10000)


class RewardDefinitionCreate(BaseModel):
    program_id: UUID
    code: str = Field(min_length=2, max_length=40, pattern=r"^[A-Za-z0-9_-]+$")
    name: str = Field(min_length=2, max_length=120)
    description: str | None = None
    points_cost: int = Field(gt=0, le=10**15)
    discount_bps: int = Field(default=0, ge=0, le=10000)
    max_discount_minor: int = Field(default=0, ge=0, le=10**15)


class RewardRedeemCreate(BaseModel):
    program_id: UUID
    reward_id: UUID
    idempotency_key: str = Field(min_length=16, max_length=128, pattern=r"^[A-Za-z0-9._:-]+$")


class VoucherApplyRequest(BaseModel):
    payment_intent_id: UUID
