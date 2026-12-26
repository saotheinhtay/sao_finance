"""Add member-linked non-cash loyalty points and reward vouchers.

Revision ID: 0010_loyalty
Revises: 0009_settlement
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0010_loyalty"
down_revision = "0009_settlement"
branch_labels = None
depends_on = None

point_type = postgresql.ENUM("earn", "redeem", "adjust", "expire", name="point_transaction_type", create_type=False)
redemption_status = postgresql.ENUM("issued", "redeemed", "expired", name="reward_redemption_status", create_type=False)


def upgrade() -> None:
    bind = op.get_bind()
    point_type.create(bind, checkfirst=True)
    redemption_status.create(bind, checkfirst=True)

    op.add_column("payment_intents", sa.Column("member_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.create_foreign_key("fk_payment_intents_member_id_members", "payment_intents", "members", ["member_id"], ["id"], ondelete="RESTRICT")
    op.create_index("ix_payment_intents_member_id", "payment_intents", ["member_id"])
    op.add_column("payment_intents", sa.Column("subtotal_minor", sa.BigInteger(), nullable=True))
    op.add_column("payment_intents", sa.Column("discount_minor", sa.BigInteger(), nullable=False, server_default="0"))
    op.execute("UPDATE payment_intents SET subtotal_minor = amount_minor WHERE subtotal_minor IS NULL")
    op.alter_column("payment_intents", "subtotal_minor", nullable=False)
    op.create_check_constraint("ck_payment_intent_subtotal_positive", "payment_intents", "subtotal_minor > 0")
    op.create_check_constraint("ck_payment_intent_discount_nonnegative", "payment_intents", "discount_minor >= 0")
    op.create_check_constraint("ck_payment_intent_discount_not_over_subtotal", "payment_intents", "discount_minor < subtotal_minor AND amount_minor = subtotal_minor - discount_minor")

    op.create_table(
        "loyalty_programs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("earn_points_per_major_unit", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("organization_id", "currency", name="uq_loyalty_program_org_currency"),
        sa.CheckConstraint("currency IN ('MMK', 'THB')", name="ck_loyalty_program_currency"),
        sa.CheckConstraint("earn_points_per_major_unit >= 0", name="ck_loyalty_earn_rate_nonnegative"),
    )
    op.create_index("ix_loyalty_programs_organization_id", "loyalty_programs", ["organization_id"])

    op.create_table(
        "loyalty_tiers",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("program_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("loyalty_programs.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("code", sa.String(40), nullable=False),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("min_lifetime_points", sa.BigInteger(), nullable=False),
        sa.Column("discount_bps", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("program_id", "code", name="uq_loyalty_tier_code"),
        sa.CheckConstraint("min_lifetime_points >= 0", name="ck_loyalty_tier_min_points"),
        sa.CheckConstraint("discount_bps BETWEEN 0 AND 10000", name="ck_loyalty_tier_discount_bps"),
    )
    op.create_index("ix_loyalty_tiers_program_id", "loyalty_tiers", ["program_id"])
    op.create_index("ix_loyalty_tiers_program_threshold", "loyalty_tiers", ["program_id", "min_lifetime_points"])

    op.create_table(
        "reward_definitions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("program_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("loyalty_programs.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("code", sa.String(40), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("points_cost", sa.BigInteger(), nullable=False),
        sa.Column("discount_bps", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("max_discount_minor", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("program_id", "code", name="uq_reward_definition_code"),
        sa.CheckConstraint("points_cost > 0", name="ck_reward_points_cost"),
        sa.CheckConstraint("discount_bps BETWEEN 0 AND 10000", name="ck_reward_discount_bps"),
        sa.CheckConstraint("max_discount_minor >= 0", name="ck_reward_max_discount_nonnegative"),
    )
    op.create_index("ix_reward_definitions_program_id", "reward_definitions", ["program_id"])

    op.create_table(
        "point_transactions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("program_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("loyalty_programs.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("member_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("members.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("transaction_type", point_type, nullable=False),
        sa.Column("points_delta", sa.BigInteger(), nullable=False),
        sa.Column("source_type", sa.String(80), nullable=False),
        sa.Column("source_id", sa.String(100), nullable=False),
        sa.Column("idempotency_key", sa.String(128), nullable=False),
        sa.Column("created_by_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("organization_id", "idempotency_key", name="uq_point_transaction_org_idempotency"),
        sa.CheckConstraint("points_delta <> 0", name="ck_point_transaction_nonzero"),
        sa.CheckConstraint("(transaction_type = 'earn' AND points_delta > 0) OR (transaction_type = 'redeem' AND points_delta < 0) OR transaction_type IN ('adjust', 'expire')", name="ck_point_transaction_sign"),
    )
    op.create_index("ix_point_transactions_organization_id", "point_transactions", ["organization_id"])
    op.create_index("ix_point_transactions_member_id", "point_transactions", ["member_id"])
    op.create_index("ix_point_transactions_member_created", "point_transactions", ["member_id", "created_at"])

    op.create_table(
        "reward_redemptions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("program_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("loyalty_programs.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("member_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("members.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("reward_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("reward_definitions.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("point_transaction_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("point_transactions.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("applied_to_payment_intent_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("payment_intents.id", ondelete="RESTRICT"), nullable=True, unique=True),
        sa.Column("discount_minor", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("points_spent", sa.BigInteger(), nullable=False),
        sa.Column("voucher_code", sa.String(40), nullable=False, unique=True),
        sa.Column("status", redemption_status, nullable=False, server_default="issued"),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("redeemed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("point_transaction_id", name="uq_reward_redemption_point_transaction"),
        sa.CheckConstraint("points_spent > 0", name="ck_reward_redemption_points_spent"),
        sa.CheckConstraint("discount_minor >= 0", name="ck_reward_redemption_discount_nonnegative"),
    )
    op.create_index("ix_reward_redemptions_organization_id", "reward_redemptions", ["organization_id"])
    op.create_index("ix_reward_redemptions_member_id", "reward_redemptions", ["member_id"])
    op.create_index("ix_reward_redemptions_org_status", "reward_redemptions", ["organization_id", "status"])

    op.execute("""
    CREATE FUNCTION reject_point_transaction_mutation() RETURNS trigger
    LANGUAGE plpgsql AS $$
    BEGIN
        RAISE EXCEPTION 'loyalty point transactions are immutable; append a correcting transaction';
    END;
    $$;
    """)
    op.execute("""
    CREATE TRIGGER trg_immutable_point_transactions
    BEFORE UPDATE OR DELETE ON point_transactions
    FOR EACH ROW EXECUTE FUNCTION reject_point_transaction_mutation();
    """)


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS trg_immutable_point_transactions ON point_transactions")
    op.execute("DROP FUNCTION IF EXISTS reject_point_transaction_mutation()")
    op.drop_index("ix_reward_redemptions_org_status", table_name="reward_redemptions")
    op.drop_index("ix_reward_redemptions_member_id", table_name="reward_redemptions")
    op.drop_index("ix_reward_redemptions_organization_id", table_name="reward_redemptions")
    op.drop_table("reward_redemptions")
    op.drop_index("ix_point_transactions_member_created", table_name="point_transactions")
    op.drop_index("ix_point_transactions_member_id", table_name="point_transactions")
    op.drop_index("ix_point_transactions_organization_id", table_name="point_transactions")
    op.drop_table("point_transactions")
    op.drop_index("ix_reward_definitions_program_id", table_name="reward_definitions")
    op.drop_table("reward_definitions")
    op.drop_index("ix_loyalty_tiers_program_threshold", table_name="loyalty_tiers")
    op.drop_index("ix_loyalty_tiers_program_id", table_name="loyalty_tiers")
    op.drop_table("loyalty_tiers")
    op.drop_index("ix_loyalty_programs_organization_id", table_name="loyalty_programs")
    op.drop_table("loyalty_programs")
    op.drop_index("ix_payment_intents_member_id", table_name="payment_intents")
    op.drop_constraint("fk_payment_intents_member_id_members", "payment_intents", type_="foreignkey")
    op.drop_column("payment_intents", "member_id")
    op.drop_constraint("ck_payment_intent_discount_not_over_subtotal", "payment_intents", type_="check")
    op.drop_constraint("ck_payment_intent_discount_nonnegative", "payment_intents", type_="check")
    op.drop_constraint("ck_payment_intent_subtotal_positive", "payment_intents", type_="check")
    op.drop_column("payment_intents", "discount_minor")
    op.drop_column("payment_intents", "subtotal_minor")
    redemption_status.drop(op.get_bind(), checkfirst=True)
    point_type.drop(op.get_bind(), checkfirst=True)
