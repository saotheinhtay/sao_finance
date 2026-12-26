"""Prevent parent deletion from mutating immutable audit references.

Revision ID: 0017_audit_reference_restrict
Revises: 0016_identity_rls
"""
from alembic import op

revision = "0017_audit_reference_restrict"
down_revision = "0016_identity_rls"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_constraint("audit_events_actor_user_id_fkey", "audit_events", type_="foreignkey")
    op.create_foreign_key(
        "audit_events_actor_user_id_fkey", "audit_events", "users",
        ["actor_user_id"], ["id"], ondelete="RESTRICT",
    )
    op.drop_constraint("audit_events_organization_id_fkey", "audit_events", type_="foreignkey")
    op.create_foreign_key(
        "audit_events_organization_id_fkey", "audit_events", "organizations",
        ["organization_id"], ["id"], ondelete="RESTRICT",
    )


def downgrade() -> None:
    op.drop_constraint("audit_events_organization_id_fkey", "audit_events", type_="foreignkey")
    op.create_foreign_key(
        "audit_events_organization_id_fkey", "audit_events", "organizations",
        ["organization_id"], ["id"], ondelete="SET NULL",
    )
    op.drop_constraint("audit_events_actor_user_id_fkey", "audit_events", type_="foreignkey")
    op.create_foreign_key(
        "audit_events_actor_user_id_fkey", "audit_events", "users",
        ["actor_user_id"], ["id"], ondelete="SET NULL",
    )
