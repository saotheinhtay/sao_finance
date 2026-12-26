"""Transaction-safe tenant and authenticated-user context for PostgreSQL RLS."""
from uuid import UUID
from sqlalchemy import text
from sqlalchemy.orm import Session


def set_tenant_context(db: Session, organization_id: UUID) -> None:
    # Session-level so it survives service commits within one request.
    # get_db resets it before returning the connection to the pool.
    db.execute(
        text("SELECT set_config('app.current_organization_id', :organization_id, false)"),
        {"organization_id": str(organization_id)},
    )


def set_user_context(db: Session, user_id: UUID) -> None:
    """Set identity only from a user resolved by trusted authentication code."""
    db.execute(
        text("SELECT set_config('app.current_user_id', :user_id, false)"),
        {"user_id": str(user_id)},
    )


def set_provider_webhook_mode(db: Session, enabled: bool) -> None:
    # Used only after a provider webhook signature has been verified.
    db.execute(
        text("SELECT set_config('app.provider_webhook_mode', :enabled, false)"),
        {"enabled": "true" if enabled else "false"},
    )
