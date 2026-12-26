"""Require branch-scoped memberships to use a branch in the same tenant.

Revision ID: 0014_membership_branch_tenant_fk
Revises: 0013_invitations
"""
from alembic import op
import sqlalchemy as sa

revision = "0014_membership_branch_tenant_fk"
down_revision = "0013_invitations"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_unique_constraint(
        "uq_branch_id_organization",
        "branches",
        ["id", "organization_id"],
    )
    op.drop_constraint("memberships_branch_id_fkey", "memberships", type_="foreignkey")
    op.create_foreign_key(
        "fk_membership_branch_same_organization",
        "memberships",
        "branches",
        ["branch_id", "organization_id"],
        ["id", "organization_id"],
        ondelete="RESTRICT",
    )


def downgrade() -> None:
    op.drop_constraint(
        "fk_membership_branch_same_organization",
        "memberships",
        type_="foreignkey",
    )
    op.create_foreign_key(
        "memberships_branch_id_fkey",
        "memberships",
        "branches",
        ["branch_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.drop_constraint("uq_branch_id_organization", "branches", type_="unique")
