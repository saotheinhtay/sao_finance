"""Add organization-scoped member profiles.

Revision ID: 0002_member_profiles
Revises: 0001_identity_tenancy
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0002_member_profiles"
down_revision = "0001_identity_tenancy"
branch_labels = None
depends_on = None

member_status = postgresql.ENUM("active", "suspended", name="member_status", create_type=False)


def upgrade() -> None:
    bind = op.get_bind()
    member_status.create(bind, checkfirst=True)
    op.create_table(
        "members",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("member_number", sa.String(40), nullable=False),
        sa.Column("phone", sa.String(32), nullable=True),
        sa.Column("status", member_status, nullable=False, server_default="active"),
        sa.Column("joined_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("organization_id", "user_id", name="uq_member_org_user"),
        sa.UniqueConstraint("organization_id", "member_number", name="uq_member_org_number"),
    )
    op.create_index("ix_members_organization_id", "members", ["organization_id"])
    op.create_index("ix_members_user_id", "members", ["user_id"])


def downgrade() -> None:
    op.drop_index("ix_members_user_id", table_name="members")
    op.drop_index("ix_members_organization_id", table_name="members")
    op.drop_table("members")
    member_status.drop(op.get_bind(), checkfirst=True)
