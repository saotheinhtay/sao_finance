"""Add one-time organization invitations and membership uniqueness scopes.

Revision ID: 0013_invitations
Revises: 0012_auth_lockout
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0013_invitations"
down_revision = "0012_auth_lockout"
branch_labels = None
depends_on = None

membership_role = postgresql.ENUM(
    "super_admin", "finance_director", "auditor", "partner_admin",
    "branch_manager", "cashier", "member",
    name="membership_role", create_type=False,
)


def upgrade() -> None:
    op.create_index(
        "uq_membership_user_org_null_branch",
        "memberships", ["user_id", "organization_id"],
        unique=True, postgresql_where=sa.text("branch_id IS NULL"),
    )
    op.create_index(
        "uq_membership_user_org_branch_not_null",
        "memberships", ["user_id", "organization_id", "branch_id"],
        unique=True, postgresql_where=sa.text("branch_id IS NOT NULL"),
    )

    op.create_table(
        "organization_invitations",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("email", sa.String(320), nullable=False),
        sa.Column("role", membership_role, nullable=False),
        sa.Column("branch_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("branches.id", ondelete="RESTRICT"), nullable=True),
        sa.Column("token_hash", sa.String(64), nullable=False),
        sa.Column("invited_by_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("accepted_by_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("token_hash", name="uq_organization_invitation_token_hash"),
        sa.CheckConstraint("NOT (accepted_at IS NOT NULL AND revoked_at IS NOT NULL)", name="ck_invitation_not_accepted_and_revoked"),
    )
    op.create_index("ix_organization_invitations_organization_id", "organization_invitations", ["organization_id"])
    op.create_index("ix_org_invitations_org_email", "organization_invitations", ["organization_id", "email"])
    op.create_index("ix_org_invitations_org_expiry", "organization_invitations", ["organization_id", "expires_at"])
    op.create_index(
        "uq_org_invitation_pending_email",
        "organization_invitations", ["organization_id", "email"],
        unique=True,
        postgresql_where=sa.text("accepted_at IS NULL AND revoked_at IS NULL"),
    )

    op.execute("ALTER TABLE organization_invitations ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE organization_invitations FORCE ROW LEVEL SECURITY")
    op.execute("""
        CREATE POLICY tenant_isolation ON organization_invitations
        USING (organization_id::text = current_setting('app.current_organization_id', true))
        WITH CHECK (organization_id::text = current_setting('app.current_organization_id', true))
    """)


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON organization_invitations")
    op.execute("ALTER TABLE organization_invitations NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE organization_invitations DISABLE ROW LEVEL SECURITY")
    op.drop_index("uq_org_invitation_pending_email", table_name="organization_invitations")
    op.drop_index("ix_org_invitations_org_expiry", table_name="organization_invitations")
    op.drop_index("ix_org_invitations_org_email", table_name="organization_invitations")
    op.drop_index("ix_organization_invitations_organization_id", table_name="organization_invitations")
    op.drop_table("organization_invitations")
    op.drop_index("uq_membership_user_org_branch_not_null", table_name="memberships")
    op.drop_index("uq_membership_user_org_null_branch", table_name="memberships")
