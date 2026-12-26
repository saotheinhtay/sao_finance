"""Add user-scoped membership and refresh-session row security.

Revision ID: 0016_identity_rls
Revises: 0015_audit_events_append_only
"""
from alembic import op

revision = "0016_identity_rls"
down_revision = "0015_audit_events_append_only"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Users may discover their own memberships across organizations. All
    # organization-wide membership access is restricted to the selected tenant.
    op.execute("ALTER TABLE memberships ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE memberships FORCE ROW LEVEL SECURITY")
    op.execute("""
        CREATE POLICY membership_select_scope ON memberships
        FOR SELECT
        USING (
            user_id::text = nullif(current_setting('app.current_user_id', true), '')
            OR organization_id::text = nullif(current_setting('app.current_organization_id', true), '')
        )
    """)
    op.execute("""
        CREATE POLICY membership_insert_scope ON memberships
        FOR INSERT
        WITH CHECK (
            organization_id::text = nullif(current_setting('app.current_organization_id', true), '')
        )
    """)
    op.execute("""
        CREATE POLICY membership_update_scope ON memberships
        FOR UPDATE
        USING (
            organization_id::text = nullif(current_setting('app.current_organization_id', true), '')
        )
        WITH CHECK (
            organization_id::text = nullif(current_setting('app.current_organization_id', true), '')
        )
    """)
    op.execute("""
        CREATE POLICY membership_delete_scope ON memberships
        FOR DELETE
        USING (
            organization_id::text = nullif(current_setting('app.current_organization_id', true), '')
        )
    """)

    # During refresh, the opaque presented token hash grants visibility to
    # exactly one session. Once resolved, the verified owner context permits
    # normal own-session rotation and logout.
    op.execute("ALTER TABLE refresh_sessions ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE refresh_sessions FORCE ROW LEVEL SECURITY")
    op.execute("""
        CREATE POLICY refresh_session_select_scope ON refresh_sessions
        FOR SELECT
        USING (
            user_id::text = nullif(current_setting('app.current_user_id', true), '')
            OR token_hash = nullif(current_setting('app.current_refresh_token_hash', true), '')
        )
    """)
    op.execute("""
        CREATE POLICY refresh_session_insert_scope ON refresh_sessions
        FOR INSERT
        WITH CHECK (
            user_id::text = nullif(current_setting('app.current_user_id', true), '')
        )
    """)
    op.execute("""
        CREATE POLICY refresh_session_update_scope ON refresh_sessions
        FOR UPDATE
        USING (
            user_id::text = nullif(current_setting('app.current_user_id', true), '')
            OR token_hash = nullif(current_setting('app.current_refresh_token_hash', true), '')
        )
        WITH CHECK (
            user_id::text = nullif(current_setting('app.current_user_id', true), '')
        )
    """)
    op.execute("""
        CREATE POLICY refresh_session_delete_scope ON refresh_sessions
        FOR DELETE
        USING (
            user_id::text = nullif(current_setting('app.current_user_id', true), '')
        )
    """)


def downgrade() -> None:
    for table, policies in (
        ("refresh_sessions", [
            "refresh_session_select_scope", "refresh_session_insert_scope",
            "refresh_session_update_scope", "refresh_session_delete_scope",
        ]),
        ("memberships", [
            "membership_select_scope", "membership_insert_scope",
            "membership_update_scope", "membership_delete_scope",
        ]),
    ):
        for policy in policies:
            op.execute(f"DROP POLICY IF EXISTS {policy} ON {table}")
        op.execute(f"ALTER TABLE {table} NO FORCE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY")
