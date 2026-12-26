"""Authentication, session management, and TOTP multi-factor authentication."""
import hashlib
import logging
import secrets
from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

import jwt
import pyotp
from cryptography.fernet import Fernet, InvalidToken
from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, EmailStr, Field
from redis import Redis
from redis.exceptions import RedisError
from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import settings
from app.core.mfa_policy import user_requires_mfa
from app.core.mailer import send_email_verification_email, send_password_reset_email
from app.core.security_alerts import notify_security_event
from app.core.security import (
    create_access_token, decode_access_token_session_id, hash_password, hash_refresh_token,
    verify_password,
)
from app.core.tenant import set_user_context, set_refresh_token_context
from app.db.session import get_db
from app.models.identity import AuditEvent, MFARecoveryCode, RefreshSession, User

router = APIRouter(prefix="/auth", tags=["authentication"])
logger = logging.getLogger(__name__)
redis_client = Redis.from_url(
    settings.redis_url, decode_responses=True,
    socket_timeout=2, socket_connect_timeout=2,
)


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


def _fernet() -> Fernet:
    key = settings.mfa_encryption_key
    if not key:
        raise HTTPException(status_code=503, detail="MFA is not configured on this server")
    try:
        return Fernet(key.encode("ascii"))
    except (ValueError, UnicodeEncodeError) as exc:
        raise HTTPException(status_code=503, detail="MFA encryption key is invalid") from exc


def _encrypt_mfa_secret(secret: str) -> str:
    return _fernet().encrypt(secret.encode("utf-8")).decode("ascii")


def _decrypt_mfa_secret(encrypted: str) -> str:
    try:
        return _fernet().decrypt(encrypted.encode("ascii")).decode("utf-8")
    except (InvalidToken, ValueError, UnicodeDecodeError) as exc:
        raise HTTPException(status_code=503, detail="Stored MFA secret cannot be decrypted") from exc


def _verify_totp(secret: str, code: str, now: datetime) -> int | None:
    totp = pyotp.TOTP(secret)
    current = totp.timecode(now)
    # RFC 6238, one 30-second step of clock skew in either direction.
    for counter in (current - 1, current, current + 1):
        if counter >= 0 and secrets.compare_digest(totp.generate_otp(counter), code):
            return counter
    return None


def _new_recovery_codes() -> list[str]:
    return [secrets.token_urlsafe(12).replace("-", "A").replace("_", "B") for _ in range(10)]


def _store_recovery_codes(db: Session, user: User) -> list[str]:
    codes = _new_recovery_codes()
    db.execute(delete(MFARecoveryCode).where(MFARecoveryCode.user_id == user.id))
    db.add_all([
        MFARecoveryCode(user_id=user.id, code_hash=hash_password(code))
        for code in codes
    ])
    return codes


def _consume_mfa_factor(
    db: Session, user: User, code: str | None, recovery_code: str | None,
) -> str:
    if bool(code) == bool(recovery_code):
        raise HTTPException(status_code=422, detail="Provide exactly one TOTP code or recovery code")
    if recovery_code:
        rows = db.scalars(
            select(MFARecoveryCode)
            .where(MFARecoveryCode.user_id == user.id, MFARecoveryCode.used_at.is_(None))
            .with_for_update()
        ).all()
        for row in rows:
            if verify_password(recovery_code, row.code_hash):
                row.used_at = datetime.now(timezone.utc)
                return "recovery"
        raise HTTPException(status_code=401, detail="Invalid MFA verification code")
    if not user.mfa_secret_encrypted:
        raise HTTPException(status_code=401, detail="MFA is unavailable")
    counter = _verify_totp(
        _decrypt_mfa_secret(user.mfa_secret_encrypted),
        code or "", datetime.now(timezone.utc),
    )
    if counter is None or (user.mfa_last_totp_counter is not None and counter <= user.mfa_last_totp_counter):
        raise HTTPException(status_code=401, detail="Invalid MFA verification code")
    user.mfa_last_totp_counter = counter
    return "totp"


def _is_new_device(db: Session, user: User, request: Request) -> bool:
    """Detect a previously unseen user-agent without making geographic assumptions."""
    user_agent = (request.headers.get("user-agent") or "")[:512]
    if not user_agent:
        return True
    return db.scalar(select(RefreshSession.id).where(
        RefreshSession.user_id == user.id, RefreshSession.user_agent == user_agent,
    ).limit(1)) is None


def _issue_tokens(user: User, db: Session, request: Request) -> "TokenOutput":
    refresh = secrets.token_urlsafe(48)
    now = datetime.now(timezone.utc)
    session_id = uuid4()
    session = RefreshSession(
        id=session_id, user_id=user.id, token_hash=hash_refresh_token(refresh),
        expires_at=now + timedelta(days=settings.refresh_token_days),
        user_agent=(request.headers.get("user-agent") or "")[:512] or None,
        ip_address=(request.client.host if request.client else None),
        last_used_at=now,
    )
    db.add(session)
    return TokenOutput(
        access_token=create_access_token(user.id, user.auth_token_version, session_id),
        refresh_token=refresh,
    )


def _enforce_mfa_attempt_limit(user_id: UUID) -> None:
    key = "sao:auth:mfa:attempt:" + str(user_id)
    try:
        attempts = redis_client.incr(key)
        if attempts == 1:
            redis_client.expire(key, 300)
    except RedisError as exc:
        raise HTTPException(status_code=503, detail="MFA attempt limiter is unavailable") from exc
    if attempts > 5:
        raise HTTPException(status_code=429, detail="Too many MFA attempts. Restart login later.")


def _create_mfa_challenge(user: User, purpose: str = "login") -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user.id), "iat": now,
        "exp": now + timedelta(minutes=5), "type": "mfa_challenge",
        "purpose": purpose, "jti": secrets.token_urlsafe(24),
    }
    return jwt.encode(payload, settings.secret_key, algorithm="HS256")


def _decode_mfa_challenge(token: str, purpose: str = "login") -> tuple[UUID, str]:
    try:
        payload = jwt.decode(
            token, settings.secret_key, algorithms=["HS256"],
            options={"require": ["exp", "sub", "jti"]},
        )
        if payload.get("type") != "mfa_challenge" or payload.get("purpose") != purpose:
            raise jwt.InvalidTokenError("Wrong challenge type")
        return UUID(payload["sub"]), str(payload["jti"])
    except (jwt.PyJWTError, ValueError, KeyError) as exc:
        raise HTTPException(status_code=401, detail="MFA challenge is invalid or expired") from exc


class RegisterInput(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=160)
    password: str = Field(min_length=12, max_length=128)


class LoginInput(BaseModel):
    email: EmailStr
    password: str


class PasswordResetRequestInput(BaseModel):
    email: EmailStr


class EmailVerificationRequestInput(BaseModel):
    email: EmailStr


class EmailVerificationConfirmInput(BaseModel):
    token: str = Field(min_length=40, max_length=128)


class PasswordResetConfirmInput(BaseModel):
    token: str = Field(min_length=40, max_length=128)
    new_password: str = Field(min_length=12, max_length=128)


class RefreshInput(BaseModel):
    refresh_token: str


class TokenOutput(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"


class LoginOutput(BaseModel):
    access_token: str | None = None
    refresh_token: str | None = None
    token_type: str = "bearer"
    mfa_required: bool = False
    mfa_challenge_token: str | None = None
    mfa_challenge_purpose: str | None = None


class MFAEnrollOutput(BaseModel):
    secret: str
    provisioning_uri: str
    issuer: str


class MFACodeInput(BaseModel):
    code: str = Field(pattern=r"^\d{6}$")


class MFALoginInput(BaseModel):
    challenge_token: str
    code: str | None = Field(default=None, pattern=r"^\d{6}$")
    recovery_code: str | None = Field(default=None, min_length=12, max_length=64)


class MFADisableInput(BaseModel):
    password: str
    code: str | None = Field(default=None, pattern=r"^\d{6}$")
    recovery_code: str | None = Field(default=None, min_length=12, max_length=64)


class MFARecoveryInput(BaseModel):
    code: str = Field(pattern=r"^\d{6}$")


class MFAEnrollmentChallengeInput(BaseModel):
    challenge_token: str


class MFAEnrollmentConfirmInput(MFAEnrollmentChallengeInput):
    code: str = Field(pattern=r"^\d{6}$")


class MFARequiredTokenOutput(TokenOutput):
    recovery_codes: list[str]


@router.post("/register", status_code=status.HTTP_201_CREATED)
def register(payload: RegisterInput, db: Session = Depends(get_db)):
    email = payload.email.lower()
    if db.scalar(select(User).where(User.email == email)):
        raise HTTPException(status_code=409, detail="Email is already registered")
    user = User(
        email=email, full_name=payload.full_name.strip(),
        password_hash=hash_password(payload.password), email_verified=False,
    )
    db.add(user)
    db.flush()
    set_user_context(db, user.id)
    db.add(AuditEvent(actor_user_id=user.id, action="auth.register", resource_type="user", resource_id=str(user.id)))
    db.commit()
    token = secrets.token_urlsafe(48)
    token_key = "sao:auth:email-verification:token:" + hashlib.sha256(token.encode("utf-8")).hexdigest()
    try:
        redis_client.set(token_key, str(user.id), ex=86400)
        send_email_verification_email(email, token)
    except Exception as exc:
        try:
            redis_client.delete(token_key)
        except RedisError:
            logger.exception("Unable to clean up failed email verification token")
        logger.exception("Email verification delivery failed")
        raise HTTPException(status_code=503, detail="Account created, but verification email could not be delivered. Request a new verification email.") from exc
    return {"message": "Account created. Check your email for a verification link before signing in."}


@router.post("/email-verification/request", status_code=status.HTTP_202_ACCEPTED)
def request_email_verification(payload: EmailVerificationRequestInput, request: Request, db: Session = Depends(get_db)):
    """Resend verification instructions without disclosing account existence or state."""
    if not settings.smtp_host or not settings.smtp_from_email:
        raise HTTPException(status_code=503, detail="Email verification delivery is not configured")
    client_ip = request.client.host if request.client else "unknown"
    email = payload.email.lower()
    ip_digest = hashlib.sha256(client_ip.encode("utf-8")).hexdigest()
    email_digest = hashlib.sha256(email.encode("utf-8")).hexdigest()
    ip_key = f"sao:auth:email-verification:ip:{ip_digest}"
    email_key = f"sao:auth:email-verification:email:{email_digest}"
    try:
        ip_attempts = redis_client.incr(ip_key)
        email_attempts = redis_client.incr(email_key)
        if ip_attempts == 1:
            redis_client.expire(ip_key, 900)
        if email_attempts == 1:
            redis_client.expire(email_key, 900)
    except RedisError as exc:
        raise HTTPException(status_code=503, detail="Email verification service is unavailable") from exc
    if ip_attempts > settings.email_verification_rate_limit or email_attempts > settings.email_verification_rate_limit:
        raise HTTPException(status_code=429, detail="Too many verification requests. Try again later.")

    user = db.scalar(select(User).where(User.email == email, User.is_active.is_(True), User.email_verified.is_(False)))
    if user:
        token = secrets.token_urlsafe(48)
        token_key = "sao:auth:email-verification:token:" + hashlib.sha256(token.encode("utf-8")).hexdigest()
        try:
            redis_client.set(token_key, str(user.id), ex=86400)
            send_email_verification_email(email, token)
        except Exception:
            try:
                redis_client.delete(token_key)
            except RedisError:
                logger.exception("Unable to clean up failed email verification token")
            logger.exception("Email verification email delivery failed")
    return {"message": "If the account exists and needs verification, instructions will be sent."}


@router.post("/email-verification/confirm", status_code=status.HTTP_200_OK)
def confirm_email_verification(payload: EmailVerificationConfirmInput, db: Session = Depends(get_db)):
    token_key = "sao:auth:email-verification:token:" + hashlib.sha256(payload.token.encode("utf-8")).hexdigest()
    try:
        user_id_value = redis_client.getdel(token_key)
    except RedisError as exc:
        raise HTTPException(status_code=503, detail="Email verification service is unavailable") from exc
    if not user_id_value:
        raise HTTPException(status_code=400, detail="Email verification link is invalid or expired")
    try:
        user_id = UUID(user_id_value)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Email verification link is invalid or expired") from exc
    user = db.scalar(select(User).where(User.id == user_id).with_for_update())
    if not user or not user.is_active or user.email_verified:
        raise HTTPException(status_code=400, detail="Email verification link is invalid or expired")
    now = datetime.now(timezone.utc)
    set_user_context(db, user.id)
    user.email_verified = True
    user.email_verified_at = now
    db.add(AuditEvent(
        actor_user_id=user.id, action="auth.email.verified",
        resource_type="user", resource_id=str(user.id),
    ))
    db.commit()
    notify_security_event(user, "email_verified", "Your SAO Finance email address was successfully verified.")
    return {"message": "Email address verified. You can now sign in."}


@router.post("/password-reset/request", status_code=status.HTTP_202_ACCEPTED)
def request_password_reset(payload: PasswordResetRequestInput, request: Request, db: Session = Depends(get_db)):
    """Always return the same public response to avoid account enumeration."""
    if not settings.smtp_host or not settings.smtp_from_email:
        raise HTTPException(status_code=503, detail="Account recovery email is not configured")

    client_ip = request.client.host if request.client else "unknown"
    email = payload.email.lower()
    ip_digest = hashlib.sha256(client_ip.encode("utf-8")).hexdigest()
    email_digest = hashlib.sha256(email.encode("utf-8")).hexdigest()
    try:
        ip_attempts = redis_client.incr(f"sao:auth:password-reset:ip:{ip_digest}")
        email_attempts = redis_client.incr(f"sao:auth:password-reset:email:{email_digest}")
        if ip_attempts == 1:
            redis_client.expire(f"sao:auth:password-reset:ip:{ip_digest}", 900)
        if email_attempts == 1:
            redis_client.expire(f"sao:auth:password-reset:email:{email_digest}", 900)
    except RedisError as exc:
        raise HTTPException(status_code=503, detail="Account recovery service is unavailable") from exc
    if ip_attempts > settings.password_reset_rate_limit or email_attempts > settings.password_reset_rate_limit:
        raise HTTPException(status_code=429, detail="Too many recovery requests. Try again later.")

    user = db.scalar(select(User).where(User.email == email, User.is_active.is_(True)))
    if user:
        token = secrets.token_urlsafe(48)
        token_key = "sao:auth:password-reset:token:" + hashlib.sha256(token.encode("utf-8")).hexdigest()
        try:
            redis_client.set(token_key, str(user.id), ex=900)
            send_password_reset_email(email, token)
        except Exception as exc:
            try:
                redis_client.delete(token_key)
            except RedisError:
                logger.exception("Unable to clean up failed password reset token")
            # Do not reveal whether the address belongs to an account.
            logger.exception("Password reset email delivery failed")
    return {"message": "If the account exists, password reset instructions will be sent."}


@router.post("/password-reset/confirm", status_code=status.HTTP_200_OK)
def confirm_password_reset(payload: PasswordResetConfirmInput, request: Request, db: Session = Depends(get_db)):
    client_ip = request.client.host if request.client else "unknown"
    ip_digest = hashlib.sha256(client_ip.encode("utf-8")).hexdigest()
    rate_key = f"sao:auth:password-reset:confirm:{ip_digest}"
    try:
        attempts = redis_client.incr(rate_key)
        if attempts == 1:
            redis_client.expire(rate_key, 300)
    except RedisError as exc:
        raise HTTPException(status_code=503, detail="Account recovery service is unavailable") from exc
    if attempts > 10:
        raise HTTPException(status_code=429, detail="Too many password reset attempts. Try again later.")

    token_key = "sao:auth:password-reset:token:" + hashlib.sha256(payload.token.encode("utf-8")).hexdigest()
    try:
        user_id_value = redis_client.getdel(token_key)
    except RedisError as exc:
        raise HTTPException(status_code=503, detail="Account recovery service is unavailable") from exc
    if not user_id_value:
        raise HTTPException(status_code=400, detail="Password reset link is invalid or expired")

    try:
        user_id = UUID(user_id_value)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Password reset link is invalid or expired") from exc
    user = db.scalar(select(User).where(User.id == user_id).with_for_update())
    if not user or not user.is_active:
        raise HTTPException(status_code=400, detail="Password reset link is invalid or expired")

    now = datetime.now(timezone.utc)
    set_user_context(db, user.id)
    user.password_hash = hash_password(payload.new_password)
    user.password_changed_at = now
    user.auth_token_version += 1
    db.execute(update(RefreshSession).where(
        RefreshSession.user_id == user.id,
        RefreshSession.revoked_at.is_(None),
    ).values(revoked_at=now))
    db.add(AuditEvent(
        actor_user_id=user.id, action="auth.password.reset",
        resource_type="user", resource_id=str(user.id),
    ))
    db.commit()
    notify_security_event(user, "password_reset", "Your SAO Finance password was reset. All existing sessions were revoked.")
    return {"message": "Password reset successfully. Sign in with your new password."}


@router.post("/login", response_model=LoginOutput)
def login(payload: LoginInput, request: Request, db: Session = Depends(get_db)):
    _enforce_login_rate_limit(request)
    user = db.scalar(select(User).where(User.email == payload.email.lower()).with_for_update())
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
        locked = user.locked_until is not None and user.locked_until > now
        db.commit()
        if locked:
            notify_security_event(user, "repeated_failed_login", "Multiple unsuccessful sign-in attempts triggered the account lockout protection.")
        raise HTTPException(status_code=401, detail="Invalid email or password")
    user.failed_login_attempts = 0
    user.locked_until = None
    set_user_context(db, user.id)
    if not user.email_verified:
        db.add(AuditEvent(actor_user_id=user.id, action="auth.login.email_verification_required", resource_type="user", resource_id=str(user.id)))
        db.commit()
        raise HTTPException(
            status_code=403,
            detail={"code": "email_verification_required", "message": "Verify your email address before signing in."},
        )
    if user.mfa_enabled:
        db.add(AuditEvent(actor_user_id=user.id, action="auth.login.mfa_challenge", resource_type="user", resource_id=str(user.id)))
        db.commit()
        return LoginOutput(mfa_required=True, mfa_challenge_token=_create_mfa_challenge(user), mfa_challenge_purpose="login")
    if user_requires_mfa(db, user.id):
        db.add(AuditEvent(actor_user_id=user.id, action="auth.login.mfa_enrollment_required", resource_type="user", resource_id=str(user.id)))
        db.commit()
        return LoginOutput(mfa_required=True, mfa_challenge_token=_create_mfa_challenge(user, "privileged_enrollment"), mfa_challenge_purpose="privileged_enrollment")
    new_device = _is_new_device(db, user, request)
    user.last_login_at = now
    tokens = _issue_tokens(user, db, request)
    db.add(AuditEvent(actor_user_id=user.id, action="auth.login", resource_type="user", resource_id=str(user.id)))
    db.commit()
    if new_device:
        notify_security_event(user, "new_device_login", "A successful sign-in was detected from a browser or device not previously used by this account.")
    return LoginOutput(**tokens.model_dump())


@router.post("/login/mfa", response_model=TokenOutput)
def login_mfa(payload: MFALoginInput, request: Request, db: Session = Depends(get_db)):
    _enforce_login_rate_limit(request)
    user_id, challenge_id = _decode_mfa_challenge(payload.challenge_token)
    user = db.scalar(select(User).where(User.id == user_id).with_for_update())
    if not user or not user.is_active or not user.mfa_enabled:
        raise HTTPException(status_code=401, detail="MFA challenge is invalid or expired")
    set_user_context(db, user.id)
    _enforce_mfa_attempt_limit(user.id)
    now = datetime.now(timezone.utc)
    if user.locked_until and user.locked_until > now:
        raise HTTPException(status_code=401, detail="Invalid MFA verification code")
    try:
        factor = _consume_mfa_factor(db, user, payload.code, payload.recovery_code)
    except HTTPException as exc:
        if exc.status_code == 401:
            user.failed_login_attempts += 1
            if user.failed_login_attempts >= settings.login_lockout_attempts:
                user.failed_login_attempts = 0
                user.locked_until = now + timedelta(minutes=settings.login_lockout_minutes)
            db.add(AuditEvent(actor_user_id=user.id, action="auth.login.mfa.failed", resource_type="user", resource_id=str(user.id)))
            db.commit()
        raise
    try:
        consumed = redis_client.set(
            "sao:auth:mfa:challenge:" + hashlib.sha256(challenge_id.encode()).hexdigest(),
            "1", nx=True, ex=300,
        )
    except RedisError as exc:
        db.rollback()
        raise HTTPException(status_code=503, detail="MFA challenge service is unavailable") from exc
    if not consumed:
        db.rollback()
        raise HTTPException(status_code=401, detail="MFA challenge has already been used")
    user.failed_login_attempts = 0
    user.locked_until = None
    new_device = _is_new_device(db, user, request)
    user.last_login_at = datetime.now(timezone.utc)
    tokens = _issue_tokens(user, db, request)
    db.add(AuditEvent(actor_user_id=user.id, action=f"auth.login.mfa.{factor}", resource_type="user", resource_id=str(user.id)))
    db.commit()
    if new_device:
        notify_security_event(user, "new_device_login", "A successful MFA sign-in was detected from a browser or device not previously used by this account.")
    return tokens


@router.post("/mfa/required/enroll", response_model=MFAEnrollOutput)
def mfa_required_enroll(payload: MFAEnrollmentChallengeInput, request: Request, db: Session = Depends(get_db)):
    _enforce_login_rate_limit(request)
    """Start mandatory MFA enrollment without issuing a normal access token."""
    user_id, _ = _decode_mfa_challenge(payload.challenge_token, "privileged_enrollment")
    user = db.scalar(select(User).where(User.id == user_id).with_for_update())
    if not user or not user.is_active or user.mfa_enabled:
        raise HTTPException(status_code=401, detail="MFA enrollment challenge is invalid or expired")
    set_user_context(db, user.id)
    if not user_requires_mfa(db, user.id):
        raise HTTPException(status_code=403, detail="Mandatory MFA enrollment is not required")
    secret = pyotp.random_base32()
    user.mfa_pending_secret_encrypted = _encrypt_mfa_secret(secret)
    db.add(AuditEvent(actor_user_id=user.id, action="auth.mfa.required_enrollment_started", resource_type="user", resource_id=str(user.id)))
    db.commit()
    issuer = "SAO Finance"
    return MFAEnrollOutput(
        secret=secret,
        provisioning_uri=pyotp.TOTP(secret).provisioning_uri(name=user.email, issuer_name=issuer),
        issuer=issuer,
    )


@router.post("/mfa/required/confirm", response_model=MFARequiredTokenOutput)
def mfa_required_confirm(payload: MFAEnrollmentConfirmInput, request: Request, db: Session = Depends(get_db)):
    """Confirm mandatory enrollment and issue tokens only after verified TOTP."""
    _enforce_login_rate_limit(request)
    user_id, challenge_id = _decode_mfa_challenge(payload.challenge_token, "privileged_enrollment")
    _enforce_mfa_attempt_limit(user_id)
    user = db.scalar(select(User).where(User.id == user_id).with_for_update())
    if not user or not user.is_active or user.mfa_enabled or not user.mfa_pending_secret_encrypted:
        raise HTTPException(status_code=401, detail="MFA enrollment challenge is invalid or expired")
    set_user_context(db, user.id)
    if not user_requires_mfa(db, user.id):
        raise HTTPException(status_code=403, detail="Mandatory MFA enrollment is not required")
    secret = _decrypt_mfa_secret(user.mfa_pending_secret_encrypted)
    now = datetime.now(timezone.utc)
    counter = _verify_totp(secret, payload.code, now)
    if counter is None:
        raise HTTPException(status_code=401, detail="Invalid MFA verification code")
    try:
        consumed = redis_client.set(
            "sao:auth:mfa:challenge:" + hashlib.sha256(challenge_id.encode()).hexdigest(),
            "1", nx=True, ex=300,
        )
    except RedisError as exc:
        raise HTTPException(status_code=503, detail="MFA challenge service is unavailable") from exc
    if not consumed:
        raise HTTPException(status_code=401, detail="MFA enrollment challenge has already been used")
    user.mfa_secret_encrypted = user.mfa_pending_secret_encrypted
    user.mfa_pending_secret_encrypted = None
    user.mfa_enabled = True
    user.mfa_last_totp_counter = counter
    user.last_login_at = now
    new_device = _is_new_device(db, user, request)
    recovery_codes = _store_recovery_codes(db, user)
    tokens = _issue_tokens(user, db, request)
    db.add(AuditEvent(actor_user_id=user.id, action="auth.mfa.required_enrollment_confirmed", resource_type="user", resource_id=str(user.id)))
    db.commit()
    notify_security_event(user, "mfa_enabled", "Multi-factor authentication was enabled as required for your account.")
    if new_device:
        notify_security_event(user, "new_device_login", "A successful sign-in was detected from a browser or device not previously used by this account.")
    # Recovery codes are intentionally returned once with the first authenticated session.
    return {**tokens.model_dump(), "recovery_codes": recovery_codes}


@router.post("/mfa/enroll", response_model=MFAEnrollOutput)
def mfa_enroll(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    user = db.scalar(select(User).where(User.id == current_user.id).with_for_update())
    if user.mfa_enabled:
        raise HTTPException(status_code=409, detail="MFA is already enabled")
    secret = pyotp.random_base32()
    user.mfa_pending_secret_encrypted = _encrypt_mfa_secret(secret)
    db.add(AuditEvent(actor_user_id=user.id, action="auth.mfa.enrollment_started", resource_type="user", resource_id=str(user.id)))
    db.commit()
    issuer = "SAO Finance"
    uri = pyotp.TOTP(secret).provisioning_uri(name=user.email, issuer_name=issuer)
    return MFAEnrollOutput(secret=secret, provisioning_uri=uri, issuer=issuer)


@router.post("/mfa/confirm")
def mfa_confirm(payload: MFACodeInput, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    user = db.scalar(select(User).where(User.id == current_user.id).with_for_update())
    if user.mfa_enabled or not user.mfa_pending_secret_encrypted:
        raise HTTPException(status_code=409, detail="No pending MFA enrollment exists")
    secret = _decrypt_mfa_secret(user.mfa_pending_secret_encrypted)
    counter = _verify_totp(secret, payload.code, datetime.now(timezone.utc))
    if counter is None:
        raise HTTPException(status_code=401, detail="Invalid MFA verification code")
    user.mfa_secret_encrypted = user.mfa_pending_secret_encrypted
    user.mfa_pending_secret_encrypted = None
    user.mfa_enabled = True
    user.mfa_last_totp_counter = counter
    recovery_codes = _store_recovery_codes(db, user)
    db.execute(update(RefreshSession).where(
        RefreshSession.user_id == user.id, RefreshSession.revoked_at.is_(None),
    ).values(revoked_at=datetime.now(timezone.utc)))
    db.add(AuditEvent(actor_user_id=user.id, action="auth.mfa.enabled", resource_type="user", resource_id=str(user.id)))
    db.commit()
    notify_security_event(user, "mfa_enabled", "Multi-factor authentication was enabled for your account.")
    return {"enabled": True, "recovery_codes": recovery_codes}


@router.post("/mfa/recovery-codes")
def mfa_regenerate_recovery_codes(payload: MFARecoveryInput, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    user = db.scalar(select(User).where(User.id == current_user.id).with_for_update())
    if not user.mfa_enabled:
        raise HTTPException(status_code=409, detail="MFA is not enabled")
    _consume_mfa_factor(db, user, payload.code, None)
    codes = _store_recovery_codes(db, user)
    db.add(AuditEvent(actor_user_id=user.id, action="auth.mfa.recovery_codes_regenerated", resource_type="user", resource_id=str(user.id)))
    db.commit()
    notify_security_event(user, "mfa_recovery_codes_rotated", "Your multi-factor authentication recovery codes were replaced. Previous codes are no longer valid.")
    return {"recovery_codes": codes}


@router.post("/mfa/disable")
def mfa_disable(payload: MFADisableInput, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    user = db.scalar(select(User).where(User.id == current_user.id).with_for_update())
    if not user.mfa_enabled:
        raise HTTPException(status_code=409, detail="MFA is not enabled")
    if not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid password")
    _consume_mfa_factor(db, user, payload.code, payload.recovery_code)
    user.mfa_enabled = False
    user.mfa_secret_encrypted = None
    user.mfa_pending_secret_encrypted = None
    user.mfa_last_totp_counter = None
    db.execute(delete(MFARecoveryCode).where(MFARecoveryCode.user_id == user.id))
    db.execute(update(RefreshSession).where(
        RefreshSession.user_id == user.id, RefreshSession.revoked_at.is_(None),
    ).values(revoked_at=datetime.now(timezone.utc)))
    db.add(AuditEvent(actor_user_id=user.id, action="auth.mfa.disabled", resource_type="user", resource_id=str(user.id)))
    db.commit()
    notify_security_event(user, "mfa_disabled", "Multi-factor authentication was disabled. Existing sessions were revoked.")
    return {"enabled": False}


@router.post("/refresh", response_model=TokenOutput)
def refresh(payload: RefreshInput, request: Request, db: Session = Depends(get_db)):
    token_hash = hash_refresh_token(payload.refresh_token)
    set_refresh_token_context(db, token_hash)
    # Read the owner without locking the session, then lock in the same
    # user-before-session order used by MFA enrollment to avoid deadlocks.
    candidate = db.scalar(select(RefreshSession).where(RefreshSession.token_hash == token_hash))
    if not candidate:
        raise HTTPException(status_code=401, detail="Refresh token is invalid or expired")
    user = db.scalar(select(User).where(User.id == candidate.user_id).with_for_update())
    if not user or not user.is_active:
        raise HTTPException(status_code=401, detail="User is unavailable")
    set_user_context(db, user.id)
    session = db.scalar(select(RefreshSession).where(
        RefreshSession.id == candidate.id,
        RefreshSession.token_hash == token_hash,
    ).with_for_update())
    now = datetime.now(timezone.utc)
    if not session or session.revoked_at or session.expires_at <= now:
        raise HTTPException(status_code=401, detail="Refresh token is invalid or expired")
    if user.mfa_enabled:
        session.revoked_at = now
        db.commit()
        raise HTTPException(status_code=401, detail="Please sign in again with MFA")
    if user_requires_mfa(db, user.id):
        session.revoked_at = now
        db.commit()
        raise HTTPException(status_code=401, detail="Privileged accounts must complete MFA enrollment before refreshing sessions")
    session.revoked_at = now
    tokens = _issue_tokens(user, db, request)
    db.add(AuditEvent(actor_user_id=user.id, action="auth.refresh", resource_type="refresh_session", resource_id=str(session.id)))
    db.commit()
    return tokens


@router.post("/logout", status_code=204)
def logout(payload: RefreshInput, request: Request, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    session = db.scalar(select(RefreshSession).where(
        RefreshSession.token_hash == hash_refresh_token(payload.refresh_token),
        RefreshSession.user_id == current_user.id,
    ).with_for_update())
    if session and not session.revoked_at:
        session.revoked_at = datetime.now(timezone.utc)
        db.add(AuditEvent(actor_user_id=current_user.id, action="auth.logout", resource_type="refresh_session", resource_id=str(session.id)))
        db.commit()
    return None


@router.get("/sessions")
def list_sessions(
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    authorization = request.headers.get("authorization", "")
    token = authorization[7:] if authorization.lower().startswith("bearer ") else ""
    try:
        current_session_id = decode_access_token_session_id(token) if token else None
    except (jwt.PyJWTError, ValueError):
        raise HTTPException(status_code=401, detail="Invalid access token")
    now = datetime.now(timezone.utc)
    sessions = db.scalars(
        select(RefreshSession)
        .where(RefreshSession.user_id == current_user.id)
        .order_by(RefreshSession.created_at.desc())
    ).all()
    return [{
        "id": str(item.id),
        "current": item.id == current_session_id,
        "created_at": item.created_at,
        "last_used_at": item.last_used_at,
        "expires_at": item.expires_at,
        "revoked_at": item.revoked_at,
        "active": item.revoked_at is None and item.expires_at > now,
        "user_agent": item.user_agent or "Unknown device",
        "ip_address": item.ip_address,
    } for item in sessions]


@router.delete("/sessions/revoke-others", status_code=status.HTTP_200_OK)
def revoke_other_sessions(
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    authorization = request.headers.get("authorization", "")
    token = authorization[7:] if authorization.lower().startswith("bearer ") else ""
    try:
        current_session_id = decode_access_token_session_id(token) if token else None
    except (jwt.PyJWTError, ValueError):
        raise HTTPException(status_code=401, detail="Invalid access token")
    if current_session_id is None:
        raise HTTPException(status_code=409, detail="Current session cannot be identified. Sign in again.")
    now = datetime.now(timezone.utc)
    result = db.execute(update(RefreshSession).where(
        RefreshSession.user_id == current_user.id,
        RefreshSession.id != current_session_id,
        RefreshSession.revoked_at.is_(None),
    ).values(revoked_at=now))
    db.add(AuditEvent(
        actor_user_id=current_user.id, action="auth.sessions.others_revoked",
        resource_type="user", resource_id=str(current_user.id),
    ))
    db.commit()
    return {"revoked_count": result.rowcount or 0}


@router.delete("/sessions/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
def revoke_session(
    session_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    session = db.scalar(select(RefreshSession).where(
        RefreshSession.id == session_id,
        RefreshSession.user_id == current_user.id,
    ).with_for_update())
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    if session.revoked_at is None:
        session.revoked_at = datetime.now(timezone.utc)
        db.add(AuditEvent(
            actor_user_id=current_user.id, action="auth.session.revoked",
            resource_type="refresh_session", resource_id=str(session.id),
        ))
        db.commit()
    return None


@router.get("/security/activity")
def security_activity(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Return only this account's recent authentication/security audit events."""
    rows = db.scalars(
        select(AuditEvent)
        .where(AuditEvent.actor_user_id == current_user.id, AuditEvent.action.like("auth.%"))
        .order_by(AuditEvent.created_at.desc())
        .limit(50)
    ).all()
    return [{
        "id": str(row.id), "action": row.action,
        "resource_type": row.resource_type, "created_at": row.created_at,
    } for row in rows]


@router.get("/me")
def me(current_user: User = Depends(get_current_user)):
    return {
        "id": str(current_user.id), "email": current_user.email,
        "full_name": current_user.full_name,
        "is_platform_user": current_user.is_platform_user,
        "mfa_enabled": current_user.mfa_enabled,
    }
