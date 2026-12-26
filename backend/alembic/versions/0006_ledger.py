"""Add immutable double-entry ledger.

Revision ID: 0006_ledger
Revises: 0005_payment_intents
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0006_ledger"
down_revision = "0005_payment_intents"
branch_labels = None
depends_on = None

ledger_account_type = postgresql.ENUM(
    "asset", "liability", "equity", "revenue", "expense",
    name="ledger_account_type", create_type=False,
)


def upgrade() -> None:
    ledger_account_type.create(op.get_bind(), checkfirst=True)
    op.create_table(
        "ledger_accounts",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("code", sa.String(40), nullable=False),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column("account_type", ledger_account_type, nullable=False),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("organization_id", "code", "currency", name="uq_ledger_account_org_code_currency"),
        sa.CheckConstraint("currency IN ('MMK', 'THB')", name="ck_ledger_account_currency"),
    )
    op.create_index("ix_ledger_accounts_organization_id", "ledger_accounts", ["organization_id"])
    op.create_index("ix_ledger_accounts_org_active", "ledger_accounts", ["organization_id", "is_active"])

    op.create_table(
        "journal_entries",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("idempotency_key", sa.String(128), nullable=False),
        sa.Column("request_hash", sa.String(64), nullable=False),
        sa.Column("description", sa.String(255), nullable=False),
        sa.Column("reference_type", sa.String(80), nullable=True),
        sa.Column("reference_id", sa.String(100), nullable=True),
        sa.Column("reversal_of_entry_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("journal_entries.id", ondelete="RESTRICT"), nullable=True),
        sa.Column("created_by_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("posted_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("organization_id", "idempotency_key", name="uq_journal_entry_org_idempotency"),
        sa.UniqueConstraint("reversal_of_entry_id", name="uq_journal_entry_reversal"),
        sa.CheckConstraint("currency IN ('MMK', 'THB')", name="ck_journal_entry_currency"),
    )
    op.create_index("ix_journal_entries_organization_id", "journal_entries", ["organization_id"])
    op.create_index("ix_journal_entries_org_posted", "journal_entries", ["organization_id", "posted_at"])

    op.create_table(
        "journal_lines",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("journal_entry_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("journal_entries.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("account_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("ledger_accounts.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("line_number", sa.Integer(), nullable=False),
        sa.Column("debit_minor", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("credit_minor", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("memo", sa.String(255), nullable=True),
        sa.UniqueConstraint("journal_entry_id", "line_number", name="uq_journal_line_entry_number"),
        sa.CheckConstraint("debit_minor >= 0 AND credit_minor >= 0", name="ck_journal_line_nonnegative"),
        sa.CheckConstraint("(debit_minor > 0 AND credit_minor = 0) OR (credit_minor > 0 AND debit_minor = 0)", name="ck_journal_line_one_side"),
    )
    op.create_index("ix_journal_lines_journal_entry_id", "journal_lines", ["journal_entry_id"])
    op.create_index("ix_journal_lines_account", "journal_lines", ["account_id"])

    op.execute("""
    CREATE FUNCTION reject_ledger_mutation() RETURNS trigger
    LANGUAGE plpgsql AS $$
    BEGIN
        RAISE EXCEPTION 'posted journal entries and lines are immutable; create a reversal instead';
    END;
    $$;
    """)
    op.execute("""
    CREATE TRIGGER trg_immutable_journal_entries
    BEFORE UPDATE OR DELETE ON journal_entries
    FOR EACH ROW EXECUTE FUNCTION reject_ledger_mutation();
    """)
    op.execute("""
    CREATE TRIGGER trg_immutable_journal_lines
    BEFORE UPDATE OR DELETE ON journal_lines
    FOR EACH ROW EXECUTE FUNCTION reject_ledger_mutation();
    """)
    op.execute("""
    CREATE FUNCTION enforce_journal_entry_balance() RETURNS trigger
    LANGUAGE plpgsql AS $$
    DECLARE
        target_entry_id uuid;
        line_count bigint;
        debit_total numeric;
        credit_total numeric;
    BEGIN
        IF TG_TABLE_NAME = 'journal_entries' THEN
            target_entry_id := NEW.id;
        ELSE
            target_entry_id := NEW.journal_entry_id;
        END IF;
        SELECT COUNT(*), COALESCE(SUM(debit_minor), 0), COALESCE(SUM(credit_minor), 0)
          INTO line_count, debit_total, credit_total
          FROM journal_lines WHERE journal_entry_id = target_entry_id;
        IF line_count < 2 OR debit_total <= 0 OR debit_total <> credit_total THEN
            RAISE EXCEPTION 'journal entry % is not balanced', target_entry_id;
        END IF;
        RETURN NULL;
    END;
    $$;
    """)
    op.execute("""
    CREATE CONSTRAINT TRIGGER trg_balance_journal_entry
    AFTER INSERT ON journal_entries
    DEFERRABLE INITIALLY DEFERRED
    FOR EACH ROW EXECUTE FUNCTION enforce_journal_entry_balance();
    """)
    op.execute("""
    CREATE CONSTRAINT TRIGGER trg_balance_journal_lines
    AFTER INSERT ON journal_lines
    DEFERRABLE INITIALLY DEFERRED
    FOR EACH ROW EXECUTE FUNCTION enforce_journal_entry_balance();
    """)


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS trg_balance_journal_lines ON journal_lines")
    op.execute("DROP TRIGGER IF EXISTS trg_balance_journal_entry ON journal_entries")
    op.execute("DROP TRIGGER IF EXISTS trg_immutable_journal_lines ON journal_lines")
    op.execute("DROP TRIGGER IF EXISTS trg_immutable_journal_entries ON journal_entries")
    op.execute("DROP FUNCTION IF EXISTS enforce_journal_entry_balance()")
    op.execute("DROP FUNCTION IF EXISTS reject_ledger_mutation()")
    op.drop_index("ix_journal_lines_account", table_name="journal_lines")
    op.drop_index("ix_journal_lines_journal_entry_id", table_name="journal_lines")
    op.drop_table("journal_lines")
    op.drop_index("ix_journal_entries_org_posted", table_name="journal_entries")
    op.drop_index("ix_journal_entries_organization_id", table_name="journal_entries")
    op.drop_table("journal_entries")
    op.drop_index("ix_ledger_accounts_org_active", table_name="ledger_accounts")
    op.drop_index("ix_ledger_accounts_organization_id", table_name="ledger_accounts")
    op.drop_table("ledger_accounts")
    ledger_account_type.drop(op.get_bind(), checkfirst=True)
