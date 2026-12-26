"""End-to-end MFA enrollment, login challenge, replay, and recovery tests."""
import hashlib
from uuid import uuid4
import pyotp
import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from app.api.auth import _encrypt_mfa_secret, redis_client
from app.core.config import settings
from app.core.security import create_access_token, hash_password
from app.core.tenant import set_user_context, set_tenant_context
from app.db.session import SessionLocal
from app.main import app
from app.models.identity import (MFARecoveryCode, Membership, MembershipRole, Organization, OrganizationType, User)

client = TestClient(app)

@pytest.fixture
def mfa_key(monkeypatch):
    monkeypatch.setattr(settings, "mfa_encryption_key", Fernet.generate_key().decode("ascii"))

def _new_user():
    suffix = uuid4().hex[:12]
    email = f"mfa-{suffix}@example.com"
    with SessionLocal() as db:
        user = User(email=email, full_name="MFA Test", password_hash=hash_password("Strong-MFA-Test-Password!"))
        db.add(user)
        db.commit()
        return user.id, email

def _clear_login_limit():
    key = "sao:auth:login:" + hashlib.sha256(b"testclient").hexdigest()
    redis_client.delete(key)

def test_mfa_enrollment_confirms_and_returns_one_time_recovery_codes(mfa_key):
    user_id, _ = _new_user()
    token = create_access_token(user_id)
    response = client.post("/api/v1/auth/mfa/enroll", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 200
    enrollment = response.json()
    assert enrollment["secret"]
    assert enrollment["provisioning_uri"].startswith("otpauth://totp/")
    confirmed = client.post(
        "/api/v1/auth/mfa/confirm",
        headers={"Authorization": f"Bearer {token}"},
        json={"code": pyotp.TOTP(enrollment["secret"]).now()},
    )
    assert confirmed.status_code == 200
    result = confirmed.json()
    assert result["enabled"] is True
    assert len(result["recovery_codes"]) == 10
    with SessionLocal() as db:
        set_user_context(db, user_id)
        user = db.get(User, user_id)
        codes = db.query(MFARecoveryCode).filter_by(user_id=user_id).all()
        assert user.mfa_enabled is True
        assert user.mfa_secret_encrypted
        assert user.mfa_pending_secret_encrypted is None
        assert len(codes) == 10
        assert all(row.used_at is None for row in codes)

def test_mfa_login_requires_second_factor_and_challenge_is_one_time(mfa_key):
    _clear_login_limit()
    user_id, email = _new_user()
    secret = pyotp.random_base32()
    with SessionLocal() as db:
        user = db.get(User, user_id)
        user.mfa_enabled = True
        user.mfa_secret_encrypted = _encrypt_mfa_secret(secret)
        db.commit()
    password_login = client.post("/api/v1/auth/login", json={"email": email, "password": "Strong-MFA-Test-Password!"})
    assert password_login.status_code == 200
    challenge = password_login.json()
    assert challenge["mfa_required"] is True
    assert challenge["access_token"] is None
    assert challenge["refresh_token"] is None
    completed = client.post("/api/v1/auth/login/mfa", json={
        "challenge_token": challenge["mfa_challenge_token"],
        "code": pyotp.TOTP(secret).now(),
    })
    assert completed.status_code == 200
    assert completed.json()["access_token"]
    assert completed.json()["refresh_token"]
    replay = client.post("/api/v1/auth/login/mfa", json={
        "challenge_token": challenge["mfa_challenge_token"],
        "code": pyotp.TOTP(secret).now(),
    })
    assert replay.status_code == 401

def test_recovery_code_is_single_use_for_mfa_login(mfa_key):
    _clear_login_limit()
    user_id, email = _new_user()
    secret = pyotp.random_base32()
    recovery_code = "recovery-code-for-test-2026"
    with SessionLocal() as db:
        user = db.get(User, user_id)
        user.mfa_enabled = True
        user.mfa_secret_encrypted = _encrypt_mfa_secret(secret)
        set_user_context(db, user_id)
        db.add(MFARecoveryCode(user_id=user_id, code_hash=hash_password(recovery_code)))
        db.commit()
    login = client.post("/api/v1/auth/login", json={"email": email, "password": "Strong-MFA-Test-Password!"})
    challenge = login.json()["mfa_challenge_token"]
    verified = client.post("/api/v1/auth/login/mfa", json={"challenge_token": challenge, "recovery_code": recovery_code})
    assert verified.status_code == 200
    login_again = client.post("/api/v1/auth/login", json={"email": email, "password": "Strong-MFA-Test-Password!"})
    rejected = client.post("/api/v1/auth/login/mfa", json={
        "challenge_token": login_again.json()["mfa_challenge_token"],
        "recovery_code": recovery_code,
    })
    assert rejected.status_code == 401


def _new_privileged_user():
    suffix = uuid4().hex[:12]
    email = f"mfa-privileged-{suffix}@example.com"
    with SessionLocal() as db:
        user = User(email=email, full_name="Privileged MFA Test",
                    password_hash=hash_password("Strong-MFA-Test-Password!"))
        org = Organization(
            organization_type=OrganizationType.PARTNER,
            name=f"Privileged MFA {suffix}", code=f"PMFA-{suffix.upper()}",
        )
        db.add_all([user, org])
        db.flush()
        set_tenant_context(db, org.id)
        db.add(Membership(user_id=user.id, organization_id=org.id,
                          role=MembershipRole.PARTNER_ADMIN))
        db.commit()
        return user.id, email


def test_privileged_login_requires_enrollment_before_access_tokens(mfa_key):
    _clear_login_limit()
    user_id, email = _new_privileged_user()
    login = client.post("/api/v1/auth/login", json={
        "email": email, "password": "Strong-MFA-Test-Password!",
    })
    assert login.status_code == 200
    challenge = login.json()
    assert challenge["mfa_required"] is True
    assert challenge["access_token"] is None
    assert challenge["refresh_token"] is None
    challenge_token = challenge["mfa_challenge_token"]

    # A login challenge is not a normal access token and cannot reach protected APIs.
    protected = client.get("/api/v1/auth/me", headers={
        "Authorization": f"Bearer {challenge_token}",
    })
    assert protected.status_code == 401

    enrollment = client.post("/api/v1/auth/mfa/required/enroll", json={
        "challenge_token": challenge_token,
    })
    assert enrollment.status_code == 200
    secret = enrollment.json()["secret"]

    confirmed = client.post("/api/v1/auth/mfa/required/confirm", json={
        "challenge_token": challenge_token,
        "code": pyotp.TOTP(secret).now(),
    })
    assert confirmed.status_code == 200
    result = confirmed.json()
    assert result["access_token"]
    assert result["refresh_token"]
    assert len(result["recovery_codes"]) == 10

    me = client.get("/api/v1/auth/me", headers={
        "Authorization": f"Bearer {result['access_token']}",
    })
    assert me.status_code == 200
    assert me.json()["mfa_enabled"] is True

    replay = client.post("/api/v1/auth/mfa/required/confirm", json={
        "challenge_token": challenge_token,
        "code": pyotp.TOTP(secret).now(),
    })
    assert replay.status_code == 401


def test_privileged_existing_password_session_is_blocked_after_role_assignment(mfa_key):
    user_id, _ = _new_user()
    token = create_access_token(user_id)
    org_suffix = uuid4().hex[:12]
    with SessionLocal() as db:
        org = Organization(
            organization_type=OrganizationType.PARTNER,
            name=f"Role Upgrade {org_suffix}", code=f"RUP-{org_suffix.upper()}",
        )
        db.add(org)
        db.flush()
        set_tenant_context(db, org.id)
        db.add(Membership(user_id=user_id, organization_id=org.id,
                          role=MembershipRole.CASHIER))
        db.commit()

    blocked = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert blocked.status_code == 403
    assert blocked.json()["detail"]["code"] == "mfa_enrollment_required"
