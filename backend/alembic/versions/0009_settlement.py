"""Add provider settlement batches and reconciliation lines.

Revision ID: 0009_settlement
Revises: 0008_commercial
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0009_settlement"
down_revision = "0008_commercial"
branch_labels = None
depends_on = None

provider_code = postgresql.ENUM("mock", "mmpay", "promptpay", name="provider_code", create_type=False)
batch_status = postgresql.ENUM("matched", "exception", "approved", "rejected", name="settlement_batch_status", create_type=False)
line_status = postgresql.ENUM("matched", "unmatched", "amount_mismatch", name="settlement_line_status", create_type=False)


def upgrade() -> None:
    bind = op.get_bind()
    batch_status.create(bind, checkfirst=True)
    line_status.create(bind, checkfirst=True)
    op.create_table(
        "settlement_batches",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("provider", provider_code, nullable=False),
        sa.Column("statement_reference", sa.String(160), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("statement_date", sa.DateTime(timezone=True), nullable=False),
        sa.Column("total_amount_minor", sa.BigInteger(), nullable=False),
        sa.Column("status", batch_status, nullable=False),
        sa.Column("imported_by_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("approved_by_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=True),
        sa.Column("journal_entry_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("journal_entries.id", ondelete="RESTRICT"), nullable=True, unique=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("organization_id", "provider", "statement_reference", name="uq_settlement_statement_ref"),
        sa.CheckConstraint("currency IN ('MMK', 'THB')", name="ck_settlement_batch_currency"),
        sa.CheckConstraint("total_amount_minor > 0", name="ck_settlement_batch_positive_total"),
    )
    op.create_index("ix_settlement_batches_organization_id", "settlement_batches", ["organization_id"])
    op.create_index("ix_settlement_batches_org_status", "settlement_batches", ["organization_id", "status"])

    op.create_table(
        "settlement_lines",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("batch_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("settlement_batches.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("provider_reference", sa.String(160), nullable=False),
        sa.Column("payment_attempt_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("payment_attempts.id", ondelete="RESTRICT"), nullable=True),
        sa.Column("amount_minor", sa.BigInteger(), nullable=False),
        sa.Column("status", line_status, nullable=False),
        sa.UniqueConstraint("batch_id", "provider_reference", name="uq_settlement_line_provider_ref"),
        sa.UniqueConstraint("batch_id", "payment_attempt_id", name="uq_settlement_line_attempt"),
        sa.CheckConstraint("amount_minor > 0", name="ck_settlement_line_positive_amount"),
    )
    op.create_index("ix_settlement_lines_batch_id", "settlement_lines", ["batch_id"])
    op.create_index("ix_settlement_lines_batch_status", "settlement_lines", ["batch_id", "status"])


def downgrade() -> None:
    op.drop_index("ix_settlement_lines_batch_status", table_name="settlement_lines")
    op.drop_index("ix_settlement_lines_batch_id", table_name="settlement_lines")
    op.drop_table("settlement_lines")
    op.drop_index("ix_settlement_batches_org_status", table_name="settlement_batches")
    op.drop_index("ix_settlement_batches_organization_id", table_name="settlement_batches")
    op.drop_table("settlement_batches")
    line_status.drop(op.get_bind(), checkfirst=True)
    batch_status.drop(op.get_bind(), checkfirst=True)
