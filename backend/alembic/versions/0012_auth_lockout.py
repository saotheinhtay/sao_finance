"""Add login lockout fields to users.

Revision ID: 0012_auth_lockout
Revises: 0011_tenant_rls
"""
from alembic import op
import sqlalchemy as sa

revision = "0012_auth_lockout"
down_revision = "0011_tenant_rls"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("failed_login_attempts", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("users", sa.Column("locked_until", sa.DateTime(timezone=True), nullable=True))
    op.add_column("users", sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("users", sa.Column("password_changed_at", sa.DateTime(timezone=True), nullable=True))
    op.execute("UPDATE users SET password_changed_at = created_at WHERE password_changed_at IS NULL")
    op.alter_column("users", "password_changed_at", nullable=False)
    op.create_check_constraint("ck_users_failed_login_attempts_nonnegative", "users", "failed_login_attempts >= 0")


def downgrade() -> None:
    op.drop_constraint("ck_users_failed_login_attempts_nonnegative", "users", type_="check")
    op.drop_column("users", "password_changed_at")
    op.drop_column("users", "last_login_at")
    op.drop_column("users", "locked_until")
    op.drop_column("users", "failed_login_attempts")
