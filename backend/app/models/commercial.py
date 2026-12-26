"""Subscription plans and versioned partner commercial rules."""
import enum
import uuid
from datetime import datetime, timezone
from sqlalchemy import BigInteger, Boolean, CheckConstraint, DateTime, Enum, ForeignKey, Index, Integer, JSON, String, Text, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column
from app.db.base import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class SubscriptionStatus(str, enum.Enum):
    PENDING = "pending"
    TRIALING = "trialing"
    ACTIVE = "active"
    PAST_DUE = "past_due"
    CANCELLED = "cancelled"


class SubscriptionPlan(Base):
    __tablename__ = "subscription_plans"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    monthly_fee_minor: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    max_branches: Mapped[int | None] = mapped_column(Integer, nullable=True)
    max_merchants: Mapped[int | None] = mapped_column(Integer, nullable=True)
    features: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    __table_args__ = (
        CheckConstraint("currency IN ('MMK', 'THB')", name="ck_subscription_plan_currency"),
        CheckConstraint("monthly_fee_minor >= 0", name="ck_subscription_plan_fee_nonnegative"),
    )


class MerchantSubscription(Base):
    __tablename__ = "merchant_subscriptions"
    __table_args__ = (
        Index(
            "uq_merchant_subscription_open",
            "merchant_id",
            unique=True,
            postgresql_where=text("status IN ('pending', 'trialing', 'active', 'past_due')"),
        ),
        Index("ix_merchant_subscriptions_org_status", "organization_id", "status"),
    )
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False, index=True)
    merchant_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("merchants.id", ondelete="RESTRICT"), nullable=False, index=True)
    plan_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("subscription_plans.id", ondelete="RESTRICT"), nullable=False)
    status: Mapped[SubscriptionStatus] = mapped_column(Enum(SubscriptionStatus, name="subscription_status", values_callable=lambda items: [item.value for item in items]), nullable=False, default=SubscriptionStatus.PENDING)
    current_period_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    current_period_end: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    cancel_at_period_end: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class CommissionRule(Base):
    __tablename__ = "commission_rules"
    __table_args__ = (
        UniqueConstraint("organization_id", "service_code", "currency", "version", name="uq_commission_rule_version"),
        CheckConstraint("currency IN ('MMK', 'THB')", name="ck_commission_rule_currency"),
        CheckConstraint("merchant_fee_bps BETWEEN 0 AND 10000", name="ck_commission_merchant_fee_bps"),
        CheckConstraint("customer_fee_bps BETWEEN 0 AND 10000", name="ck_commission_customer_fee_bps"),
        CheckConstraint("partner_share_bps BETWEEN 0 AND 10000", name="ck_commission_partner_share_bps"),
        CheckConstraint("merchant_fixed_fee_minor >= 0 AND customer_fixed_fee_minor >= 0 AND partner_fixed_fee_minor >= 0", name="ck_commission_fixed_fees_nonnegative"),
        Index("ix_commission_rules_effective", "organization_id", "service_code", "currency", "effective_from"),
    )
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False, index=True)
    service_code: Mapped[str] = mapped_column(String(80), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    merchant_fee_bps: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    merchant_fixed_fee_minor: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    customer_fee_bps: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    customer_fixed_fee_minor: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    partner_share_bps: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    partner_fixed_fee_minor: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    effective_from: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    effective_to: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
