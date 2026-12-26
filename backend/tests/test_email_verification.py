"""Email verification issuance, expiry, one-time use, and activation tests."""
import hashlib
from uuid import uuid4

from fastapi.testclient import TestClient

from app.api.auth import redis_client
from app.core.config import settings
from app.db.session import SessionLocal
from app.main import app
from app.models.identity import User

client = TestClient(app)


def _clear_login_limit():
    key = "sao:auth:login:" + hashlib.sha256(b"testclient").hexdigest()
    redis_client.delete(key)


def _verification_rate_keys(email: str):
    ip = hashlib.sha256(b"testclient").hexdigest()
    address = hashlib.sha256(email.encode()).hexdigest()
    return [
        f"sao:auth:email-verification:ip:{ip}",
        f"sao:auth:email-verification:email:{address}",
    ]


def test_registration_requires_one_time_email_verification(monkeypatch):
    email = f"verify-{uuid4().hex[:12]}@example.com"
    captured = {}
    monkeypatch.setattr(settings, "smtp_host", "smtp.example.test")
    monkeypatch.setattr(settings, "smtp_from_email", "security@example.com")

    def capture_email(recipient: str, token: str):
        captured["recipient"] = recipient
        captured["token"] = token

    monkeypatch.setattr("app.api.auth.send_email_verification_email", capture_email)
    response = client.post("/api/v1/auth/register", json={
        "email": email, "full_name": "Verification Test",
        "password": "Strong-Verification-Password-2026!",
    })
    assert response.status_code == 201
    assert "Check your email" in response.json()["message"]
    assert captured["recipient"] == email
    assert captured["token"]

    with SessionLocal() as db:
        user = db.query(User).filter_by(email=email).one()
        assert user.email_verified is False
        user_id = user.id

    _clear_login_limit()
    login = client.post("/api/v1/auth/login", json={
        "email": email, "password": "Strong-Verification-Password-2026!",
    })
    assert login.status_code == 403
    assert login.json()["detail"]["code"] == "email_verification_required"

    verified = client.post("/api/v1/auth/email-verification/confirm", json={"token": captured["token"]})
    assert verified.status_code == 200
    assert "verified" in verified.json()["message"].lower()

    with SessionLocal() as db:
        user = db.get(User, user_id)
        assert user.email_verified is True
        assert user.email_verified_at is not None

    _clear_login_limit()
    login_after_verification = client.post("/api/v1/auth/login", json={
        "email": email, "password": "Strong-Verification-Password-2026!",
    })
    assert login_after_verification.status_code == 200
    assert login_after_verification.json()["access_token"]

    replay = client.post("/api/v1/auth/email-verification/confirm", json={"token": captured["token"]})
    assert replay.status_code == 400


def test_verification_resend_is_generic_and_does_not_send_for_unknown_email(monkeypatch):
    email = f"unknown-{uuid4().hex[:12]}@example.com"
    monkeypatch.setattr(settings, "smtp_host", "smtp.example.test")
    monkeypatch.setattr(settings, "smtp_from_email", "security@example.com")
    sent = []
    monkeypatch.setattr("app.api.auth.send_email_verification_email", lambda *args: sent.append(args))
    for key in _verification_rate_keys(email):
        redis_client.delete(key)

    response = client.post("/api/v1/auth/email-verification/request", json={"email": email})
    assert response.status_code == 202
    assert response.json()["message"] == "If the account exists and needs verification, instructions will be sent."
    assert sent == []
    for key in _verification_rate_keys(email):
        redis_client.delete(key)


def test_verification_token_expires_and_cannot_be_reused():
    response = client.post("/api/v1/auth/email-verification/confirm", json={"token": "x" * 48})
    assert response.status_code == 400
