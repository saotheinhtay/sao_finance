from collections.abc import Generator
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker
from app.core.config import settings

engine = create_engine(settings.database_url, pool_pre_ping=True, future=True)
SessionLocal = sessionmaker(bind=engine, class_=Session, autoflush=False, autocommit=False, expire_on_commit=False)


def _clear_request_context(db: Session) -> None:
    for setting in (
        "app.current_organization_id",
        "app.current_user_id",
        "app.current_refresh_token_hash",
        "app.current_invitation_id",
        "app.verified_provider_webhook",
    ):
        db.execute(
            text("SELECT set_config(:setting_name, '', false)"),
            {"setting_name": setting},
        )
    db.execute(text("SELECT set_config('app.provider_webhook_mode', 'false', false)"))


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        # Clear pooled connection state before processing a new request.
        _clear_request_context(db)
        db.commit()
        yield db
    finally:
        try:
            db.rollback()
            _clear_request_context(db)
            db.commit()
        except Exception:
            db.rollback()
        finally:
            db.close()
