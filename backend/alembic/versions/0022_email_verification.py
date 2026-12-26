"""Add email verification state to user accounts.

Revision ID: 0022_email_verification
Revises: 0021_auth_token_version
"""
from alembic import op
import sqlalchemy as sa

revision = "0022_email_verification"
down_revision = "0021_auth_token_version"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Existing accounts remain usable; newly registered accounts explicitly start unverified.
    op.add_column(
        "users",
        sa.Column("email_verified", sa.Boolean(), nullable=False, server_default=sa.true()),
    )
    op.add_column("users", sa.Column("email_verified_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column("users", "email_verified_at")
    op.drop_column("users", "email_verified")
