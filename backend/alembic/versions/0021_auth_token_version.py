"""Add a version counter for immediate access-token revocation.

Revision ID: 0021_auth_token_version
Revises: 0020_mfa_totp
"""
from alembic import op
import sqlalchemy as sa

revision = "0021_auth_token_version"
down_revision = "0020_mfa_totp"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("auth_token_version", sa.Integer(), nullable=False, server_default=sa.text("0")),
    )


def downgrade() -> None:
    op.drop_column("users", "auth_token_version")
