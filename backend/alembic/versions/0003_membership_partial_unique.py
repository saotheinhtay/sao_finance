"""Fix membership uniqueness for nullable branch scope.

Revision ID: 0003_membership_partial_unique
Revises: 0002_member_profiles
"""
from alembic import op
import sqlalchemy as sa

revision = "0003_membership_partial_unique"
down_revision = "0002_member_profiles"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_constraint("uq_membership_scope", "memberships", type_="unique")
    op.create_index(
        "uq_membership_org_user_no_branch",
        "memberships",
        ["user_id", "organization_id"],
        unique=True,
        postgresql_where=sa.text("branch_id IS NULL"),
    )
    op.create_index(
        "uq_membership_org_user_branch",
        "memberships",
        ["user_id", "organization_id", "branch_id"],
        unique=True,
        postgresql_where=sa.text("branch_id IS NOT NULL"),
    )


def downgrade() -> None:
    op.drop_index("uq_membership_org_user_branch", table_name="memberships")
    op.drop_index("uq_membership_org_user_no_branch", table_name="memberships")
    op.create_unique_constraint(
        "uq_membership_scope",
        "memberships",
        ["user_id", "organization_id", "branch_id"],
    )
