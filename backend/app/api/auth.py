"""Initial email/password authentication endpoints."""
import secrets
from datetime import datetime, timedelta, timezone
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.api.deps import get_current_user
from app.core.security import create_access_token, hash_password, hash_refresh_token, verify_password
from app.core.config import settings
from app.db.session import get_db
from app.models.identity import AuditEvent, RefreshSession, User

router = APIRouter(prefix="/auth", tags=["authentication"])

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
    db.add(AuditEvent(actor_user_id=user.id, action="auth.register", resource_type="user", resource_id=str(user.id)))
    tokens = _issue_tokens(user, db)
    db.commit()
    return tokens

@router.post("/login", response_model=TokenOutput)
def login(payload: LoginInput, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == payload.email.lower()))
    if not user or not user.is_active or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid email or password")
    tokens = _issue_tokens(user, db)
    db.add(AuditEvent(actor_user_id=user.id, action="auth.login", resource_type="user", resource_id=str(user.id)))
    db.commit()
    return tokens

@router.post("/refresh", response_model=TokenOutput)
def refresh(payload: RefreshInput, db: Session = Depends(get_db)):
    token_hash = hash_refresh_token(payload.refresh_token)
    session = db.scalar(select(RefreshSession).where(RefreshSession.token_hash == token_hash).with_for_update())
    now = datetime.now(timezone.utc)
    if not session or session.revoked_at or session.expires_at <= now:
        raise HTTPException(status_code=401, detail="Refresh token is invalid or expired")
    user = db.get(User, session.user_id)
    if not user or not user.is_active:
        raise HTTPException(status_code=401, detail="User is unavailable")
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
