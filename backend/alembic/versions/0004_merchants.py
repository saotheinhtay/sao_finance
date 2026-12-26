"""Add branch-scoped merchant onboarding profiles.

Revision ID: 0004_merchants
Revises: 0003_membership_partial_unique
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0004_merchants"
down_revision = "0003_membership_partial_unique"
branch_labels = None
depends_on = None

merchant_status = postgresql.ENUM("pending", "active", "suspended", name="merchant_status", create_type=False)


def upgrade() -> None:
    merchant_status.create(op.get_bind(), checkfirst=True)
    op.create_table(
        "merchants",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("branch_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("branches.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("merchant_code", sa.String(40), nullable=False),
        sa.Column("display_name", sa.String(160), nullable=False),
        sa.Column("category", sa.String(80), nullable=True),
        sa.Column("contact_phone", sa.String(32), nullable=True),
        sa.Column("contact_email", sa.String(254), nullable=True),
        sa.Column("status", merchant_status, nullable=False, server_default="pending"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("branch_id", "merchant_code", name="uq_merchant_branch_code"),
    )
    op.create_index("ix_merchants_organization_id", "merchants", ["organization_id"])
    op.create_index("ix_merchants_branch_id", "merchants", ["branch_id"])
    op.create_index("ix_merchants_org_status", "merchants", ["organization_id", "status"])


def downgrade() -> None:
    op.drop_index("ix_merchants_org_status", table_name="merchants")
    op.drop_index("ix_merchants_branch_id", table_name="merchants")
    op.drop_index("ix_merchants_organization_id", table_name="merchants")
    op.drop_table("merchants")
    merchant_status.drop(op.get_bind(), checkfirst=True)
