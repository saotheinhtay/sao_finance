"""Apply scoped read/write policies to audit history.

Revision ID: 0018_audit_event_rls
Revises: 0017_audit_reference_restrict
"""
from alembic import op

revision = "0018_audit_event_rls"
down_revision = "0017_audit_reference_restrict"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE audit_events ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE audit_events FORCE ROW LEVEL SECURITY")
    op.execute("""
        CREATE POLICY audit_event_select_scope ON audit_events
        FOR SELECT
        USING (
            (
                organization_id IS NOT NULL
                AND organization_id::text = nullif(current_setting('app.current_organization_id', true), '')
            )
            OR (
                organization_id IS NULL
                AND actor_user_id::text = nullif(current_setting('app.current_user_id', true), '')
            )
        )
    """)
    op.execute("""
        CREATE POLICY audit_event_update_guard ON audit_events
        FOR UPDATE
        USING (
            (
                organization_id IS NOT NULL
                AND organization_id::text = nullif(current_setting('app.current_organization_id', true), '')
            )
            OR (
                organization_id IS NULL
                AND actor_user_id::text = nullif(current_setting('app.current_user_id', true), '')
            )
        )
        WITH CHECK (false)
    """)
    op.execute("""
        CREATE POLICY audit_event_delete_guard ON audit_events
        FOR DELETE
        USING (
            (
                organization_id IS NOT NULL
                AND organization_id::text = nullif(current_setting('app.current_organization_id', true), '')
            )
            OR (
                organization_id IS NULL
                AND actor_user_id::text = nullif(current_setting('app.current_user_id', true), '')
            )
        )
    """)
    op.execute("""
        CREATE POLICY audit_event_insert_scope ON audit_events
        FOR INSERT
        WITH CHECK (
            (
                actor_user_id IS NOT NULL
                AND actor_user_id::text = nullif(current_setting('app.current_user_id', true), '')
                AND (
                    organization_id IS NULL
                    OR organization_id::text = nullif(current_setting('app.current_organization_id', true), '')
                )
            )
            OR (
                actor_user_id IS NULL
                AND action LIKE 'provider.webhook.%'
                AND organization_id::text = nullif(current_setting('app.current_organization_id', true), '')
                AND current_setting('app.verified_provider_webhook', true) = 'true'
            )
        )
    """)


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS audit_event_insert_scope ON audit_events")
    op.execute("DROP POLICY IF EXISTS audit_event_update_guard ON audit_events")
    op.execute("DROP POLICY IF EXISTS audit_event_delete_guard ON audit_events")
    op.execute("DROP POLICY IF EXISTS audit_event_select_scope ON audit_events")
    op.execute("ALTER TABLE audit_events NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE audit_events DISABLE ROW LEVEL SECURITY")
