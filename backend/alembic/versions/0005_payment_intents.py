"""Add idempotent POS payment intent records.

Revision ID: 0005_payment_intents
Revises: 0004_merchants
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0005_payment_intents"
down_revision = "0004_merchants"
branch_labels = None
depends_on = None

payment_intent_status = postgresql.ENUM(
    "created", "submitted", "succeeded", "failed", "cancelled", "expired",
    name="payment_intent_status", create_type=False,
)


def upgrade() -> None:
    payment_intent_status.create(op.get_bind(), checkfirst=True)
    op.create_table(
        "payment_intents",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("branch_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("branches.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("merchant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("merchants.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("created_by_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("idempotency_key", sa.String(128), nullable=False),
        sa.Column("amount_minor", sa.BigInteger(), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("status", payment_intent_status, nullable=False, server_default="created"),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("amount_minor > 0", name="ck_payment_intent_positive_amount"),
        sa.CheckConstraint("currency IN ('MMK', 'THB')", name="ck_payment_intent_supported_currency"),
        sa.UniqueConstraint("organization_id", "idempotency_key", name="uq_payment_intent_org_idempotency"),
    )
    op.create_index("ix_payment_intents_organization_id", "payment_intents", ["organization_id"])
    op.create_index("ix_payment_intents_branch_id", "payment_intents", ["branch_id"])
    op.create_index("ix_payment_intents_merchant_id", "payment_intents", ["merchant_id"])
    op.create_index("ix_payment_intents_branch_status", "payment_intents", ["branch_id", "status"])
    op.create_index("ix_payment_intents_merchant_created", "payment_intents", ["merchant_id", "created_at"])


def downgrade() -> None:
    op.drop_index("ix_payment_intents_merchant_created", table_name="payment_intents")
    op.drop_index("ix_payment_intents_branch_status", table_name="payment_intents")
    op.drop_index("ix_payment_intents_merchant_id", table_name="payment_intents")
    op.drop_index("ix_payment_intents_branch_id", table_name="payment_intents")
    op.drop_index("ix_payment_intents_organization_id", table_name="payment_intents")
    op.drop_table("payment_intents")
    payment_intent_status.drop(op.get_bind(), checkfirst=True)
