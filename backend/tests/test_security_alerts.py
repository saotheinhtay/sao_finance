"""Security notification delivery and account-scoped activity tests."""
from uuid import uuid4

from fastapi.testclient import TestClient

from app.core.security import create_access_token, hash_password
from app.core.tenant import set_user_context
from app.db.session import SessionLocal
from app.main import app
from app.models.identity import AuditEvent, User

client = TestClient(app)


class FakeRedis:
    def __init__(self):
        self.keys = set()

    def set(self, key, value, nx=False, ex=None):
        if nx and key in self.keys:
            return None
        self.keys.add(key)
        return True


def test_security_alert_is_deduplicated(monkeypatch):
    from app.core import security_alerts

    fake = FakeRedis()
    sent = []
    monkeypatch.setattr(security_alerts, "redis_client", fake)
    monkeypatch.setattr(security_alerts, "send_security_alert_email", lambda *args: sent.append(args))
    user = type("UserStub", (), {"id": uuid4(), "email": "alerts@example.test"})()

    security_alerts.notify_security_event(user, "new_device_login", "New browser sign-in.")
    security_alerts.notify_security_event(user, "new_device_login", "New browser sign-in.")

    assert len(sent) == 1
    assert sent[0][0] == "alerts@example.test"
    assert "New device sign-in" in sent[0][1]


def test_security_alert_delivery_failure_does_not_raise(monkeypatch):
    from app.core import security_alerts

    monkeypatch.setattr(security_alerts, "redis_client", FakeRedis())

    def fail_delivery(*args):
        raise RuntimeError("SMTP unavailable")

    monkeypatch.setattr(security_alerts, "send_security_alert_email", fail_delivery)
    user = type("UserStub", (), {"id": uuid4(), "email": "alerts@example.test"})()

    # The caller must be able to finish login/recovery even when SMTP is down.
    security_alerts.notify_security_event(user, "password_reset", "Password reset completed.")


def test_security_activity_is_limited_to_authenticated_user():
    suffix = uuid4().hex[:12]
    with SessionLocal() as db:
        first = User(
            email=f"activity-a-{suffix}@example.test",
            full_name="Activity A",
            password_hash=hash_password("Activity-Test-Password-2026!"),
        )
        second = User(
            email=f"activity-b-{suffix}@example.test",
            full_name="Activity B",
            password_hash=hash_password("Activity-Test-Password-2026!"),
        )
        db.add_all([first, second])
        db.flush()
        first_id, second_id = first.id, second.id
        set_user_context(db, first_id)
        db.add(AuditEvent(
            actor_user_id=first_id, action="auth.login",
            resource_type="user", resource_id=str(first_id),
        ))
        db.commit()
        set_user_context(db, second_id)
        db.add(AuditEvent(
            actor_user_id=second_id, action="auth.password.reset",
            resource_type="user", resource_id=str(second_id),
        ))
        db.commit()

    response = client.get(
        "/api/v1/auth/security/activity",
        headers={"Authorization": f"Bearer {create_access_token(first_id)}"},
    )
    assert response.status_code == 200
    actions = [item["action"] for item in response.json()]
    assert "auth.login" in actions
    assert "auth.password.reset" not in actions
