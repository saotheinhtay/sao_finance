"""Add payment provider attempts and signed webhook receipts.

Revision ID: 0007_provider
Revises: 0006_ledger
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0007_provider"
down_revision = "0006_ledger"
branch_labels = None
depends_on = None

provider_code = postgresql.ENUM("mock", "mmpay", "promptpay", name="provider_code", create_type=False)
provider_attempt_status = postgresql.ENUM("pending", "succeeded", "failed", "settled", "refunded", name="provider_attempt_status", create_type=False)


def upgrade() -> None:
    bind = op.get_bind()
    provider_code.create(bind, checkfirst=True)
    provider_attempt_status.create(bind, checkfirst=True)
    op.create_table(
        "payment_attempts",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("payment_intent_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("payment_intents.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("provider", provider_code, nullable=False),
        sa.Column("provider_reference", sa.String(160), nullable=False),
        sa.Column("attempt_number", sa.Integer(), nullable=False),
        sa.Column("idempotency_key", sa.String(128), nullable=False),
        sa.Column("status", provider_attempt_status, nullable=False, server_default="pending"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("organization_id", "provider", "idempotency_key", name="uq_payment_attempt_org_provider_key"),
        sa.UniqueConstraint("provider", "provider_reference", name="uq_payment_attempt_provider_reference"),
        sa.UniqueConstraint("payment_intent_id", "attempt_number", name="uq_payment_attempt_number"),
    )
    op.create_index("ix_payment_attempts_organization_id", "payment_attempts", ["organization_id"])
    op.create_index("ix_payment_attempts_payment_intent_id", "payment_attempts", ["payment_intent_id"])
    op.create_index("ix_payment_attempts_intent_status", "payment_attempts", ["payment_intent_id", "status"])

    op.create_table(
        "provider_webhook_events",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("provider", provider_code, nullable=False),
        sa.Column("event_id", sa.String(160), nullable=False),
        sa.Column("payload_hash", sa.String(64), nullable=False),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("processed_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("provider", "event_id", name="uq_provider_webhook_event"),
    )
    op.create_index("ix_provider_webhook_received", "provider_webhook_events", ["provider", "received_at"])


def downgrade() -> None:
    op.drop_index("ix_provider_webhook_received", table_name="provider_webhook_events")
    op.drop_table("provider_webhook_events")
    op.drop_index("ix_payment_attempts_intent_status", table_name="payment_attempts")
    op.drop_index("ix_payment_attempts_payment_intent_id", table_name="payment_attempts")
    op.drop_index("ix_payment_attempts_organization_id", table_name="payment_attempts")
    op.drop_table("payment_attempts")
    provider_attempt_status.drop(op.get_bind(), checkfirst=True)
    provider_code.drop(op.get_bind(), checkfirst=True)
