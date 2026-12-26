"""Password reset token, enumeration, expiry, and session revocation tests."""
import hashlib
from uuid import uuid4

from fastapi.testclient import TestClient

from app.api.auth import redis_client
from app.core.config import settings
from app.core.security import create_access_token, hash_password, verify_password
from app.core.tenant import set_user_context
from app.db.session import SessionLocal
from app.main import app
from app.models.identity import RefreshSession, User
from datetime import datetime, timedelta, timezone

client = TestClient(app)


def _reset_limit_keys(email: str):
    ip = hashlib.sha256(b"testclient").hexdigest()
    address = hashlib.sha256(email.encode()).hexdigest()
    return [
        f"sao:auth:password-reset:ip:{ip}",
        f"sao:auth:password-reset:email:{address}",
        f"sao:auth:password-reset:confirm:{ip}",
    ]


def test_password_reset_is_one_time_and_revokes_existing_sessions(monkeypatch):
    email = f"reset-{uuid4().hex[:12]}@example.test"
    original_password = "Original-Password-2026!"
    captured = {}
    monkeypatch.setattr(settings, "smtp_host", "smtp.example.test")
    monkeypatch.setattr(settings, "smtp_from_email", "security@example.test")

    def capture_email(recipient: str, token: str):
        captured["recipient"] = recipient
        captured["token"] = token

    monkeypatch.setattr("app.api.auth.send_password_reset_email", capture_email)
    for key in _reset_limit_keys(email):
        redis_client.delete(key)

    with SessionLocal() as db:
        user = User(email=email, full_name="Password Reset Test",
                    password_hash=hash_password(original_password))
        db.add(user)
        db.flush()
        user_id = user.id
        set_user_context(db, user_id)
        session = RefreshSession(
            user_id=user_id, token_hash=hashlib.sha256(b"existing-refresh").hexdigest(),
            expires_at=datetime.now(timezone.utc) + timedelta(days=5),
        )
        db.add(session)
        db.commit()
        session_id = session.id
    pre_reset_access_token = create_access_token(user_id)

    requested = client.post("/api/v1/auth/password-reset/request", json={"email": email})
    assert requested.status_code == 202
    assert requested.json()["message"].startswith("If the account exists")
    assert captured["recipient"] == email
    assert captured["token"]

    new_password = "New-Strong-Password-2026!"
    completed = client.post("/api/v1/auth/password-reset/confirm", json={
        "token": captured["token"], "new_password": new_password,
    })
    assert completed.status_code == 200
    assert "successfully" in completed.json()["message"]

    with SessionLocal() as db:
        user = db.get(User, user_id)
        assert verify_password(new_password, user.password_hash)
        assert not verify_password(original_password, user.password_hash)
        assert user.password_changed_at is not None
        set_user_context(db, user_id)
        session = db.get(RefreshSession, session_id)
        assert session.revoked_at is not None

    revoked_access = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {pre_reset_access_token}"})
    assert revoked_access.status_code == 401

    replay = client.post("/api/v1/auth/password-reset/confirm", json={
        "token": captured["token"], "new_password": "Another-Strong-Password-2026!",
    })
    assert replay.status_code == 400
    for key in _reset_limit_keys(email):
        redis_client.delete(key)


def test_password_reset_request_does_not_disclose_unknown_email(monkeypatch):
    email = f"unknown-{uuid4().hex[:12]}@example.test"
    monkeypatch.setattr(settings, "smtp_host", "smtp.example.test")
    monkeypatch.setattr(settings, "smtp_from_email", "security@example.test")
    sent = []
    monkeypatch.setattr("app.api.auth.send_password_reset_email", lambda *args: sent.append(args))
    for key in _reset_limit_keys(email):
        redis_client.delete(key)

    response = client.post("/api/v1/auth/password-reset/request", json={"email": email})
    assert response.status_code == 202
    assert response.json()["message"] == "If the account exists, password reset instructions will be sent."
    assert sent == []
    for key in _reset_limit_keys(email):
        redis_client.delete(key)


def test_password_reset_rejects_short_password():
    response = client.post("/api/v1/auth/password-reset/confirm", json={
        "token": "x" * 48, "new_password": "short",
    })
    assert response.status_code == 422
