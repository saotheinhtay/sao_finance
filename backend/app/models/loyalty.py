"""Non-cash loyalty points, tiers, and reward vouchers."""
import enum
import uuid
from datetime import datetime, timezone
from sqlalchemy import BigInteger, Boolean, CheckConstraint, DateTime, Enum, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column
from app.db.base import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class PointTransactionType(str, enum.Enum):
    EARN = "earn"
    REDEEM = "redeem"
    ADJUST = "adjust"
    EXPIRE = "expire"


class RewardRedemptionStatus(str, enum.Enum):
    ISSUED = "issued"
    REDEEMED = "redeemed"
    EXPIRED = "expired"


class LoyaltyProgram(Base):
    __tablename__ = "loyalty_programs"
    __table_args__ = (
        UniqueConstraint("organization_id", "currency", name="uq_loyalty_program_org_currency"),
        CheckConstraint("currency IN ('MMK', 'THB')", name="ck_loyalty_program_currency"),
        CheckConstraint("earn_points_per_major_unit >= 0", name="ck_loyalty_earn_rate_nonnegative"),
    )
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    earn_points_per_major_unit: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class LoyaltyTier(Base):
    __tablename__ = "loyalty_tiers"
    __table_args__ = (
        UniqueConstraint("program_id", "code", name="uq_loyalty_tier_code"),
        CheckConstraint("min_lifetime_points >= 0", name="ck_loyalty_tier_min_points"),
        CheckConstraint("discount_bps BETWEEN 0 AND 10000", name="ck_loyalty_tier_discount_bps"),
        Index("ix_loyalty_tiers_program_threshold", "program_id", "min_lifetime_points"),
    )
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    program_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("loyalty_programs.id", ondelete="RESTRICT"), nullable=False, index=True)
    code: Mapped[str] = mapped_column(String(40), nullable=False)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    min_lifetime_points: Mapped[int] = mapped_column(BigInteger, nullable=False)
    discount_bps: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class RewardDefinition(Base):
    __tablename__ = "reward_definitions"
    __table_args__ = (
        UniqueConstraint("program_id", "code", name="uq_reward_definition_code"),
        CheckConstraint("points_cost > 0", name="ck_reward_points_cost"),
        CheckConstraint("discount_bps BETWEEN 0 AND 10000", name="ck_reward_discount_bps"),
        CheckConstraint("max_discount_minor >= 0", name="ck_reward_max_discount_nonnegative"),
    )
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    program_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("loyalty_programs.id", ondelete="RESTRICT"), nullable=False, index=True)
    code: Mapped[str] = mapped_column(String(40), nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    points_cost: Mapped[int] = mapped_column(BigInteger, nullable=False)
    discount_bps: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    max_discount_minor: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class PointTransaction(Base):
    __tablename__ = "point_transactions"
    __table_args__ = (
        UniqueConstraint("organization_id", "idempotency_key", name="uq_point_transaction_org_idempotency"),
        CheckConstraint("points_delta <> 0", name="ck_point_transaction_nonzero"),
        Index("ix_point_transactions_member_created", "member_id", "created_at"),
    )
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False, index=True)
    program_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("loyalty_programs.id", ondelete="RESTRICT"), nullable=False)
    member_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("members.id", ondelete="RESTRICT"), nullable=False, index=True)
    transaction_type: Mapped[PointTransactionType] = mapped_column(Enum(PointTransactionType, name="point_transaction_type", values_callable=lambda items: [item.value for item in items]), nullable=False)
    points_delta: Mapped[int] = mapped_column(BigInteger, nullable=False)
    source_type: Mapped[str] = mapped_column(String(80), nullable=False)
    source_id: Mapped[str] = mapped_column(String(100), nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False)
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class RewardRedemption(Base):
    __tablename__ = "reward_redemptions"
    __table_args__ = (
        UniqueConstraint("voucher_code", name="uq_reward_redemption_voucher"),
        UniqueConstraint("point_transaction_id", name="uq_reward_redemption_point_transaction"),
        Index("ix_reward_redemptions_org_status", "organization_id", "status"),
    )
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False, index=True)
    program_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("loyalty_programs.id", ondelete="RESTRICT"), nullable=False)
    member_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("members.id", ondelete="RESTRICT"), nullable=False, index=True)
    reward_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("reward_definitions.id", ondelete="RESTRICT"), nullable=False)
    point_transaction_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("point_transactions.id", ondelete="RESTRICT"), nullable=False)
    applied_to_payment_intent_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("payment_intents.id", ondelete="RESTRICT"), nullable=True, unique=True)
    discount_minor: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    points_spent: Mapped[int] = mapped_column(BigInteger, nullable=False)
    voucher_code: Mapped[str] = mapped_column(String(40), nullable=False)
    status: Mapped[RewardRedemptionStatus] = mapped_column(Enum(RewardRedemptionStatus, name="reward_redemption_status", values_callable=lambda items: [item.value for item in items]), nullable=False, default=RewardRedemptionStatus.ISSUED)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    redeemed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
