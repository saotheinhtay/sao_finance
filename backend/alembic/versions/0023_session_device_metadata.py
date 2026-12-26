"""Add device metadata to refresh sessions.

Revision ID: 0023_session_device_metadata
Revises: 0022_email_verification
"""
from alembic import op
import sqlalchemy as sa

revision = "0023_session_device_metadata"
down_revision = "0022_email_verification"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("refresh_sessions", sa.Column("user_agent", sa.String(length=512), nullable=True))
    op.add_column("refresh_sessions", sa.Column("ip_address", sa.String(length=64), nullable=True))
    op.add_column("refresh_sessions", sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column("refresh_sessions", "last_used_at")
    op.drop_column("refresh_sessions", "ip_address")
    op.drop_column("refresh_sessions", "user_agent")
