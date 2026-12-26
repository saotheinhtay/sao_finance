from datetime import datetime
from typing import Literal
from uuid import UUID
from pydantic import BaseModel, Field
from app.models.commercial import SubscriptionStatus


class SubscriptionPlanCreate(BaseModel):
    code: str = Field(min_length=2, max_length=40, pattern=r"^[A-Za-z0-9_-]+$")
    name: str = Field(min_length=2, max_length=120)
    description: str | None = None
    currency: Literal["MMK", "THB"]
    monthly_fee_minor: int = Field(default=0, ge=0, le=10**14)
    max_branches: int | None = Field(default=None, ge=1)
    max_merchants: int | None = Field(default=None, ge=1)
    features: dict = Field(default_factory=dict)


class CommissionRuleCreate(BaseModel):
    service_code: str = Field(min_length=2, max_length=80, pattern=r"^[A-Za-z0-9._-]+$")
    currency: Literal["MMK", "THB"]
    version: int = Field(ge=1)
    merchant_fee_bps: int = Field(default=0, ge=0, le=10000)
    merchant_fixed_fee_minor: int = Field(default=0, ge=0)
    customer_fee_bps: int = Field(default=0, ge=0, le=10000)
    customer_fixed_fee_minor: int = Field(default=0, ge=0)
    partner_share_bps: int = Field(default=0, ge=0, le=10000)
    partner_fixed_fee_minor: int = Field(default=0, ge=0)
    effective_from: datetime
    effective_to: datetime | None = None


class SubscriptionCreate(BaseModel):
    plan_id: UUID


class FeeQuoteRequest(BaseModel):
    service_code: str = Field(min_length=2, max_length=80)
    currency: Literal["MMK", "THB"]
    amount_minor: int = Field(gt=0, le=10**14)
    estimated_provider_cost_minor: int = Field(default=0, ge=0, le=10**14)
