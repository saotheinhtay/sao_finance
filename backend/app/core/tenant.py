"""Transaction-safe tenant, user, and one-time workflow context for PostgreSQL RLS."""
from uuid import UUID
from sqlalchemy import text
from sqlalchemy.orm import Session


def _set_context(db: Session, name: str, value: str) -> None:
    db.execute(
        text("SELECT set_config(:setting_name, :setting_value, false)"),
        {"setting_name": name, "setting_value": value},
    )


def set_tenant_context(db: Session, organization_id: UUID) -> None:
    _set_context(db, "app.current_organization_id", str(organization_id))


def set_user_context(db: Session, user_id: UUID) -> None:
    """Set identity only from a user resolved by trusted authentication code."""
    _set_context(db, "app.current_user_id", str(user_id))


def set_refresh_token_context(db: Session, token_hash: str) -> None:
    """Limit pre-auth refresh-session lookup to the presented token hash."""
    _set_context(db, "app.current_refresh_token_hash", token_hash)


def set_invitation_context(db: Session, invitation_id: UUID) -> None:
    """Permit one validated invitation to create its matching membership."""
    _set_context(db, "app.current_invitation_id", str(invitation_id))


def set_provider_webhook_mode(db: Session, enabled: bool) -> None:
    # Used only after a provider webhook signature has been verified.
    _set_context(db, "app.provider_webhook_mode", "true" if enabled else "false")


def set_verified_provider_webhook(db: Session, enabled: bool) -> None:
    """Mark the request as a signature-verified provider webhook for audit writes."""
    _set_context(db, "app.verified_provider_webhook", "true" if enabled else "false")
