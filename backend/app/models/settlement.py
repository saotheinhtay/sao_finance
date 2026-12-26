"""Provider settlement batches and statement reconciliation records."""
import enum
import uuid
from datetime import datetime, timezone
from sqlalchemy import BigInteger, Date, DateTime, Enum, ForeignKey, Index, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column
from app.db.base import Base
from app.models.provider import ProviderCode


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class SettlementBatchStatus(str, enum.Enum):
    MATCHED = "matched"
    EXCEPTION = "exception"
    APPROVED = "approved"
    REJECTED = "rejected"


class SettlementLineStatus(str, enum.Enum):
    MATCHED = "matched"
    UNMATCHED = "unmatched"
    AMOUNT_MISMATCH = "amount_mismatch"


class SettlementBatch(Base):
    __tablename__ = "settlement_batches"
    __table_args__ = (
        UniqueConstraint("organization_id", "provider", "statement_reference", name="uq_settlement_statement_ref"),
        Index("ix_settlement_batches_org_status", "organization_id", "status"),
    )
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False, index=True)
    provider: Mapped[ProviderCode] = mapped_column(Enum(ProviderCode, name="provider_code", values_callable=lambda items: [item.value for item in items]), nullable=False)
    statement_reference: Mapped[str] = mapped_column(String(160), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    statement_date: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    total_amount_minor: Mapped[int] = mapped_column(BigInteger, nullable=False)
    status: Mapped[SettlementBatchStatus] = mapped_column(Enum(SettlementBatchStatus, name="settlement_batch_status", values_callable=lambda items: [item.value for item in items]), nullable=False)
    imported_by_user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    approved_by_user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=True)
    journal_entry_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("journal_entries.id", ondelete="RESTRICT"), nullable=True, unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class SettlementLine(Base):
    __tablename__ = "settlement_lines"
    __table_args__ = (
        UniqueConstraint("batch_id", "provider_reference", name="uq_settlement_line_provider_ref"),
        UniqueConstraint("batch_id", "payment_attempt_id", name="uq_settlement_line_attempt"),
        Index("ix_settlement_lines_batch_status", "batch_id", "status"),
    )
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    batch_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("settlement_batches.id", ondelete="RESTRICT"), nullable=False, index=True)
    provider_reference: Mapped[str] = mapped_column(String(160), nullable=False)
    payment_attempt_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("payment_attempts.id", ondelete="RESTRICT"), nullable=True)
    amount_minor: Mapped[int] = mapped_column(BigInteger, nullable=False)
    status: Mapped[SettlementLineStatus] = mapped_column(Enum(SettlementLineStatus, name="settlement_line_status", values_callable=lambda items: [item.value for item in items]), nullable=False)
