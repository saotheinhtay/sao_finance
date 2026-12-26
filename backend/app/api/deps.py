from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy import select
from sqlalchemy.orm import Session
import jwt
from app.core.security import decode_access_token_session_id, decode_access_token_with_version
from app.core.tenant import set_user_context
from app.core.mfa_policy import user_requires_mfa
from app.db.session import get_db
from app.models.identity import RefreshSession, User
from datetime import datetime, timezone

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login")


def get_current_user(token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)) -> User:
    try:
        user_id, token_version = decode_access_token_with_version(token)
        session_id = decode_access_token_session_id(token)
    except (jwt.PyJWTError, ValueError):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired access token", headers={"WWW-Authenticate": "Bearer"})
    user = db.get(User, user_id)
    if user is None or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User is inactive or unavailable")
    if token_version != user.auth_token_version:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Access token has been revoked")
    # Identity context is derived only from a verified access token.
    set_user_context(db, user.id)
    if session_id is not None:
        session = db.scalar(
            select(RefreshSession).where(
                RefreshSession.id == session_id,
                RefreshSession.user_id == user.id,
            )
        )
        now = datetime.now(timezone.utc)
        if session is None or session.revoked_at is not None or session.expires_at <= now:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Session has been revoked or expired")
    # Re-evaluate membership roles on every request so newly privileged users
    # cannot keep using a previously issued password-only access token.
    if user_requires_mfa(db, user.id) and not user.mfa_enabled:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "mfa_enrollment_required", "message": "Complete MFA enrollment before accessing SAO Finance."},
        )
    return user
