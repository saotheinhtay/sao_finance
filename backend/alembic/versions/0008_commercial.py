"""Add subscription plans and versioned commission rules.

Revision ID: 0008_commercial
Revises: 0007_provider
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0008_commercial"
down_revision = "0007_provider"
branch_labels = None
depends_on = None

subscription_status = postgresql.ENUM(
    "pending", "trialing", "active", "past_due", "cancelled",
    name="subscription_status", create_type=False,
)


def upgrade() -> None:
    subscription_status.create(op.get_bind(), checkfirst=True)
    op.create_table(
        "subscription_plans",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("code", sa.String(40), nullable=False, unique=True),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("monthly_fee_minor", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("max_branches", sa.Integer(), nullable=True),
        sa.Column("max_merchants", sa.Integer(), nullable=True),
        sa.Column("features", sa.JSON(), nullable=False, server_default=sa.text("'{}'::json")),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("currency IN ('MMK', 'THB')", name="ck_subscription_plan_currency"),
        sa.CheckConstraint("monthly_fee_minor >= 0", name="ck_subscription_plan_fee_nonnegative"),
    )
    op.create_table(
        "merchant_subscriptions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("merchant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("merchants.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("plan_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("subscription_plans.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("status", subscription_status, nullable=False, server_default="pending"),
        sa.Column("current_period_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("current_period_end", sa.DateTime(timezone=True), nullable=False),
        sa.Column("cancel_at_period_end", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_merchant_subscriptions_organization_id", "merchant_subscriptions", ["organization_id"])
    op.create_index("ix_merchant_subscriptions_merchant_id", "merchant_subscriptions", ["merchant_id"])
    op.create_index("ix_merchant_subscriptions_org_status", "merchant_subscriptions", ["organization_id", "status"])
    op.create_index(
        "uq_merchant_subscription_open", "merchant_subscriptions", ["merchant_id"],
        unique=True,
        postgresql_where=sa.text("status IN ('pending', 'trialing', 'active', 'past_due')"),
    )

    op.create_table(
        "commission_rules",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("service_code", sa.String(80), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("merchant_fee_bps", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("merchant_fixed_fee_minor", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("customer_fee_bps", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("customer_fixed_fee_minor", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("partner_share_bps", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("partner_fixed_fee_minor", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("effective_from", sa.DateTime(timezone=True), nullable=False),
        sa.Column("effective_to", sa.DateTime(timezone=True), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("organization_id", "service_code", "currency", "version", name="uq_commission_rule_version"),
        sa.CheckConstraint("currency IN ('MMK', 'THB')", name="ck_commission_rule_currency"),
        sa.CheckConstraint("merchant_fee_bps BETWEEN 0 AND 10000", name="ck_commission_merchant_fee_bps"),
        sa.CheckConstraint("customer_fee_bps BETWEEN 0 AND 10000", name="ck_commission_customer_fee_bps"),
        sa.CheckConstraint("partner_share_bps BETWEEN 0 AND 10000", name="ck_commission_partner_share_bps"),
        sa.CheckConstraint("merchant_fixed_fee_minor >= 0 AND customer_fixed_fee_minor >= 0 AND partner_fixed_fee_minor >= 0", name="ck_commission_fixed_fees_nonnegative"),
        sa.CheckConstraint("effective_to IS NULL OR effective_to > effective_from", name="ck_commission_effective_window"),
    )
    op.create_index("ix_commission_rules_organization_id", "commission_rules", ["organization_id"])
    op.create_index("ix_commission_rules_effective", "commission_rules", ["organization_id", "service_code", "currency", "effective_from"])


def downgrade() -> None:
    op.drop_index("ix_commission_rules_effective", table_name="commission_rules")
    op.drop_index("ix_commission_rules_organization_id", table_name="commission_rules")
    op.drop_table("commission_rules")
    op.drop_index("uq_merchant_subscription_open", table_name="merchant_subscriptions")
    op.drop_index("ix_merchant_subscriptions_org_status", table_name="merchant_subscriptions")
    op.drop_index("ix_merchant_subscriptions_merchant_id", table_name="merchant_subscriptions")
    op.drop_index("ix_merchant_subscriptions_organization_id", table_name="merchant_subscriptions")
    op.drop_table("merchant_subscriptions")
    op.drop_table("subscription_plans")
    subscription_status.drop(op.get_bind(), checkfirst=True)
