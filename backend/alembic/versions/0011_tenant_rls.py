"""Enable PostgreSQL row-level tenant isolation.

Revision ID: 0011_tenant_rls
Revises: 0010_loyalty
"""
from alembic import op

revision = "0011_tenant_rls"
down_revision = "0010_loyalty"
branch_labels = None
depends_on = None

ORG_TABLES = [
    "branches",
    "members",
    "merchants",
    "payment_intents",
    "ledger_accounts",
    "journal_entries",
    "commission_rules",
    "organization_subscriptions",
    "settlement_batches",
    "loyalty_programs",
    "point_transactions",
    "reward_redemptions",
]


def upgrade() -> None:
    for table in ORG_TABLES:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY tenant_isolation ON {table} "
            "USING (organization_id::text = current_setting('app.current_organization_id', true)) "
            "WITH CHECK (organization_id::text = current_setting('app.current_organization_id', true))"
        )

    op.execute("ALTER TABLE payment_attempts ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE payment_attempts FORCE ROW LEVEL SECURITY")
    op.execute("""
        CREATE POLICY tenant_isolation ON payment_attempts
        USING (
            organization_id::text = current_setting('app.current_organization_id', true)
            OR current_setting('app.provider_webhook_mode', true) = 'true'
        )
        WITH CHECK (
            organization_id::text = current_setting('app.current_organization_id', true)
            OR current_setting('app.provider_webhook_mode', true) = 'true'
        )
    """)

    op.execute("ALTER TABLE journal_lines ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE journal_lines FORCE ROW LEVEL SECURITY")
    op.execute("""
        CREATE POLICY tenant_isolation ON journal_lines
        USING (EXISTS (
            SELECT 1 FROM journal_entries entry
            WHERE entry.id = journal_lines.journal_entry_id
              AND entry.organization_id::text = current_setting('app.current_organization_id', true)
        ))
        WITH CHECK (EXISTS (
            SELECT 1 FROM journal_entries entry
            WHERE entry.id = journal_lines.journal_entry_id
              AND entry.organization_id::text = current_setting('app.current_organization_id', true)
        ))
    """)

    op.execute("ALTER TABLE settlement_lines ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE settlement_lines FORCE ROW LEVEL SECURITY")
    op.execute("""
        CREATE POLICY tenant_isolation ON settlement_lines
        USING (EXISTS (
            SELECT 1 FROM settlement_batches batch
            WHERE batch.id = settlement_lines.batch_id
              AND batch.organization_id::text = current_setting('app.current_organization_id', true)
        ))
        WITH CHECK (EXISTS (
            SELECT 1 FROM settlement_batches batch
            WHERE batch.id = settlement_lines.batch_id
              AND batch.organization_id::text = current_setting('app.current_organization_id', true)
        ))
    """)

    for table in ["loyalty_tiers", "reward_definitions"]:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
    op.execute("""
        CREATE POLICY tenant_isolation ON loyalty_tiers
        USING (EXISTS (
            SELECT 1 FROM loyalty_programs program
            WHERE program.id = loyalty_tiers.program_id
              AND program.organization_id::text = current_setting('app.current_organization_id', true)
        ))
        WITH CHECK (EXISTS (
            SELECT 1 FROM loyalty_programs program
            WHERE program.id = loyalty_tiers.program_id
              AND program.organization_id::text = current_setting('app.current_organization_id', true)
        ))
    """)
    op.execute("""
        CREATE POLICY tenant_isolation ON reward_definitions
        USING (EXISTS (
            SELECT 1 FROM loyalty_programs program
            WHERE program.id = reward_definitions.program_id
              AND program.organization_id::text = current_setting('app.current_organization_id', true)
        ))
        WITH CHECK (EXISTS (
            SELECT 1 FROM loyalty_programs program
            WHERE program.id = reward_definitions.program_id
              AND program.organization_id::text = current_setting('app.current_organization_id', true)
        ))
    """)


def downgrade() -> None:
    for table in ["payment_attempts", "loyalty_tiers", "reward_definitions", "journal_lines", "settlement_lines"] + ORG_TABLES:
        op.execute(f"DROP POLICY IF EXISTS tenant_isolation ON {table}")
        op.execute(f"ALTER TABLE {table} NO FORCE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY")
