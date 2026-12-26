"""Device session inventory and immediate remote revocation tests."""
import hashlib
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from fastapi.testclient import TestClient

from app.core.security import create_access_token, hash_password, hash_refresh_token
from app.core.tenant import set_user_context
from app.db.session import SessionLocal
from app.main import app
from app.models.identity import RefreshSession, User

client = TestClient(app)


def _make_user_with_sessions():
    with SessionLocal() as db:
        user = User(
            email=f"sessions-{uuid4().hex[:12]}@example.com",
            full_name="Session Test",
            password_hash=hash_password("Session-Test-Password-2026!"),
        )
        db.add(user)
        db.flush()
        set_user_context(db, user.id)
        now = datetime.now(timezone.utc)
        current = RefreshSession(
            user_id=user.id, token_hash=hash_refresh_token(uuid4().hex),
            expires_at=now + timedelta(days=7), user_agent="Chrome on Linux",
            ip_address="192.0.2.10", last_used_at=now,
        )
        other = RefreshSession(
            user_id=user.id, token_hash=hash_refresh_token(uuid4().hex),
            expires_at=now + timedelta(days=7), user_agent="Firefox on Android",
            ip_address="192.0.2.20", last_used_at=now,
        )
        db.add_all([current, other])
        db.commit()
        return user.id, current.id, other.id


def test_user_can_list_and_revoke_a_device_session_immediately():
    user_id, current_id, other_id = _make_user_with_sessions()
    token = create_access_token(user_id, session_id=current_id)
    headers = {"Authorization": f"Bearer {token}"}

    listed = client.get("/api/v1/auth/sessions", headers=headers)
    assert listed.status_code == 200
    sessions = listed.json()
    assert len(sessions) == 2
    assert next(item for item in sessions if item["id"] == str(current_id))["current"] is True
    assert next(item for item in sessions if item["id"] == str(other_id))["user_agent"] == "Firefox on Android"

    revoked = client.delete(f"/api/v1/auth/sessions/{other_id}", headers=headers)
    assert revoked.status_code == 204

    other_token = create_access_token(user_id, session_id=other_id)
    denied = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {other_token}"})
    assert denied.status_code == 401

    current_still_valid = client.get("/api/v1/auth/me", headers=headers)
    assert current_still_valid.status_code == 200


def test_revoke_other_sessions_keeps_current_session_active():
    user_id, current_id, other_id = _make_user_with_sessions()
    token = create_access_token(user_id, session_id=current_id)
    headers = {"Authorization": f"Bearer {token}"}

    response = client.delete("/api/v1/auth/sessions/revoke-others", headers=headers)
    assert response.status_code == 200
    assert response.json()["revoked_count"] == 1

    assert client.get("/api/v1/auth/me", headers=headers).status_code == 200
    other_token = create_access_token(user_id, session_id=other_id)
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {other_token}"}).status_code == 401
