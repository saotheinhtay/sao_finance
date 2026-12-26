"""Authentication lockout and Redis rate-limit integration tests."""
from datetime import datetime, timedelta, timezone
from uuid import uuid4
import hashlib
from fastapi.testclient import TestClient
from app.main import app
from app.db.session import SessionLocal
from app.core.security import hash_password
from app.models.identity import User
from app.api.auth import redis_client

client = TestClient(app)


def test_login_lockout_and_recovery():
    suffix = uuid4().hex[:10]
    email = f"lockout-{suffix}@example.test"
    password = "Strong-Test-Password-2026!"
    ip_key = "sao:auth:login:" + hashlib.sha256(b"testclient").hexdigest()
    redis_client.delete(ip_key)
    with SessionLocal() as db:
        user = User(email=email, full_name="Lockout Test",
                    password_hash=hash_password(password))
        db.add(user)
        db.commit()
        user_id = user.id

    for _ in range(5):
        response = client.post("/api/v1/auth/login", json={
            "email": email, "password": "incorrect-password",
        })
        assert response.status_code == 401

    blocked = client.post("/api/v1/auth/login", json={
        "email": email, "password": password,
    })
    assert blocked.status_code == 401

    with SessionLocal() as db:
        user = db.get(User, user_id)
        assert user.locked_until is not None
        assert user.failed_login_attempts == 0
        user.locked_until = datetime.now(timezone.utc) - timedelta(seconds=1)
        db.commit()

    success = client.post("/api/v1/auth/login", json={
        "email": email, "password": password,
    })
    assert success.status_code == 200
    assert "access_token" in success.json()

    with SessionLocal() as db:
        user = db.get(User, user_id)
        assert user.locked_until is None
        assert user.failed_login_attempts == 0
        assert user.last_login_at is not None
    redis_client.delete(ip_key)
