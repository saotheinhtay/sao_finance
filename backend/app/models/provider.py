"""External provider attempt and signed webhook receipt records."""
import enum
import uuid
from datetime import datetime, timezone
from sqlalchemy import DateTime, Enum, ForeignKey, Index, Integer, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column
from app.db.base import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class ProviderCode(str, enum.Enum):
    MOCK = "mock"
    MMPAY = "mmpay"
    PROMPTPAY = "promptpay"


class ProviderAttemptStatus(str, enum.Enum):
    PENDING = "pending"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    SETTLED = "settled"
    REFUNDED = "refunded"


class PaymentAttempt(Base):
    __tablename__ = "payment_attempts"
    __table_args__ = (
        UniqueConstraint("organization_id", "provider", "idempotency_key", name="uq_payment_attempt_org_provider_key"),
        UniqueConstraint("provider", "provider_reference", name="uq_payment_attempt_provider_reference"),
        UniqueConstraint("payment_intent_id", "attempt_number", name="uq_payment_attempt_number"),
        Index("ix_payment_attempts_intent_status", "payment_intent_id", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False, index=True)
    payment_intent_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("payment_intents.id", ondelete="RESTRICT"), nullable=False, index=True)
    provider: Mapped[ProviderCode] = mapped_column(Enum(ProviderCode, name="provider_code", values_callable=lambda items: [item.value for item in items]), nullable=False)
    provider_reference: Mapped[str] = mapped_column(String(160), nullable=False)
    attempt_number: Mapped[int] = mapped_column(Integer, nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False)
    status: Mapped[ProviderAttemptStatus] = mapped_column(Enum(ProviderAttemptStatus, name="provider_attempt_status", values_callable=lambda items: [item.value for item in items]), nullable=False, default=ProviderAttemptStatus.PENDING)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class ProviderWebhookEvent(Base):
    __tablename__ = "provider_webhook_events"
    __table_args__ = (
        UniqueConstraint("provider", "event_id", name="uq_provider_webhook_event"),
        Index("ix_provider_webhook_received", "provider", "received_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    provider: Mapped[ProviderCode] = mapped_column(Enum(ProviderCode, name="provider_code", values_callable=lambda items: [item.value for item in items]), nullable=False)
    event_id: Mapped[str] = mapped_column(String(160), nullable=False)
    payload_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
