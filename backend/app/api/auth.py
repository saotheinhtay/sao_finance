"""Initial email/password authentication endpoints."""
import secrets
import hashlib
from datetime import datetime, timedelta, timezone
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import select
from sqlalchemy.orm import Session
from redis import Redis
from redis.exceptions import RedisError
from app.api.deps import get_current_user
from app.core.security import create_access_token, hash_password, hash_refresh_token, verify_password
from app.core.config import settings
from app.db.session import get_db
from app.core.tenant import set_user_context, set_refresh_token_context
from app.models.identity import AuditEvent, RefreshSession, User

router = APIRouter(prefix="/auth", tags=["authentication"])
redis_client = Redis.from_url(settings.redis_url, decode_responses=True, socket_timeout=2, socket_connect_timeout=2)


def _enforce_login_rate_limit(request: Request) -> None:
    client_ip = request.client.host if request.client else "unknown"
    key = "sao:auth:login:" + hashlib.sha256(client_ip.encode("utf-8")).hexdigest()
    try:
        attempts = redis_client.incr(key)
        if attempts == 1:
            redis_client.expire(key, 60)
    except RedisError as exc:
        raise HTTPException(status_code=503, detail="Authentication rate limiter is unavailable") from exc
    if attempts > settings.login_rate_limit_per_minute:
        raise HTTPException(status_code=429, detail="Too many login attempts. Try again shortly.")

class RegisterInput(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=160)
    password: str = Field(min_length=12, max_length=128)

class LoginInput(BaseModel):
    email: EmailStr
    password: str

class RefreshInput(BaseModel):
    refresh_token: str

class TokenOutput(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"

def _issue_tokens(user: User, db: Session) -> TokenOutput:
    refresh = secrets.token_urlsafe(48)
    session = RefreshSession(user_id=user.id, token_hash=hash_refresh_token(refresh), expires_at=datetime.now(timezone.utc) + timedelta(days=settings.refresh_token_days))
    db.add(session)
    return TokenOutput(access_token=create_access_token(user.id), refresh_token=refresh)

@router.post("/register", response_model=TokenOutput, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterInput, db: Session = Depends(get_db)):
    email = payload.email.lower()
    if db.scalar(select(User).where(User.email == email)):
        raise HTTPException(status_code=409, detail="Email is already registered")
    user = User(email=email, full_name=payload.full_name.strip(), password_hash=hash_password(payload.password))
    db.add(user)
    db.flush()
    set_user_context(db, user.id)
    db.add(AuditEvent(actor_user_id=user.id, action="auth.register", resource_type="user", resource_id=str(user.id)))
    tokens = _issue_tokens(user, db)
    db.commit()
    return tokens

@router.post("/login", response_model=TokenOutput)
def login(payload: LoginInput, request: Request, db: Session = Depends(get_db)):
    _enforce_login_rate_limit(request)
    user = db.scalar(select(User).where(User.email == payload.email.lower()))
    now = datetime.now(timezone.utc)
    if not user or not user.is_active:
        raise HTTPException(status_code=401, detail="Invalid email or password")
    if user.locked_until and user.locked_until > now:
        set_user_context(db, user.id)
        db.add(AuditEvent(actor_user_id=user.id, action="auth.login.locked", resource_type="user", resource_id=str(user.id)))
        db.commit()
        raise HTTPException(status_code=401, detail="Invalid email or password")
    if user.locked_until and user.locked_until <= now:
        user.locked_until = None
        user.failed_login_attempts = 0
    if not verify_password(payload.password, user.password_hash):
        set_user_context(db, user.id)
        user.failed_login_attempts += 1
        if user.failed_login_attempts >= settings.login_lockout_attempts:
            user.failed_login_attempts = 0
            user.locked_until = now + timedelta(minutes=settings.login_lockout_minutes)
        db.add(AuditEvent(actor_user_id=user.id, action="auth.login.failed", resource_type="user", resource_id=str(user.id)))
        db.commit()
        raise HTTPException(status_code=401, detail="Invalid email or password")
    user.failed_login_attempts = 0
    user.locked_until = None
    user.last_login_at = now
    set_user_context(db, user.id)
    tokens = _issue_tokens(user, db)
    db.add(AuditEvent(actor_user_id=user.id, action="auth.login", resource_type="user", resource_id=str(user.id)))
    db.commit()
    return tokens

@router.post("/refresh", response_model=TokenOutput)
def refresh(payload: RefreshInput, db: Session = Depends(get_db)):
    token_hash = hash_refresh_token(payload.refresh_token)
    set_refresh_token_context(db, token_hash)
    session = db.scalar(select(RefreshSession).where(RefreshSession.token_hash == token_hash).with_for_update())
    now = datetime.now(timezone.utc)
    if not session or session.revoked_at or session.expires_at <= now:
        raise HTTPException(status_code=401, detail="Refresh token is invalid or expired")
    user = db.get(User, session.user_id)
    if not user or not user.is_active:
        raise HTTPException(status_code=401, detail="User is unavailable")
    # The token hash matched a live, unrevoked session; use its owner as trusted identity.
    set_user_context(db, user.id)
    session.revoked_at = now
    tokens = _issue_tokens(user, db)
    db.add(AuditEvent(actor_user_id=user.id, action="auth.refresh", resource_type="refresh_session", resource_id=str(session.id)))
    db.commit()
    return tokens

@router.post("/logout", status_code=204)
def logout(payload: RefreshInput, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    session = db.scalar(select(RefreshSession).where(RefreshSession.token_hash == hash_refresh_token(payload.refresh_token), RefreshSession.user_id == current_user.id).with_for_update())
    if session and not session.revoked_at:
        session.revoked_at = datetime.now(timezone.utc)
        db.add(AuditEvent(actor_user_id=current_user.id, action="auth.logout", resource_type="refresh_session", resource_id=str(session.id)))
        db.commit()
    return None

@router.get("/me")
def me(current_user: User = Depends(get_current_user)):
    return {"id": str(current_user.id), "email": current_user.email, "full_name": current_user.full_name, "is_platform_user": current_user.is_platform_user}
