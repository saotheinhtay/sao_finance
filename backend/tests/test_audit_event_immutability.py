"""Database enforcement tests for immutable audit history."""
from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.core.tenant import set_user_context
from app.db.session import SessionLocal
from app.models.identity import AuditEvent, User


def test_audit_events_reject_update_and_delete():
    suffix = uuid4().hex
    with SessionLocal() as db:
        user = User(
            email=f"audit-immutable-{suffix}@example.test",
            full_name="Audit Immutability Test",
            password_hash="unused",
        )
        db.add(user)
        db.flush()
        set_user_context(db, user.id)
        event = AuditEvent(
            actor_user_id=user.id,
            action="test.append_only",
            resource_type="test",
            resource_id=suffix,
        )
        db.add(event)
        db.commit()
        event_id = event.id

        with pytest.raises(DBAPIError, match="append-only"):
            db.execute(
                text("UPDATE audit_events SET action = 'tampered' WHERE id = :id"),
                {"id": event_id},
            )
        db.rollback()

        with pytest.raises(DBAPIError, match="append-only"):
            db.execute(
                text("DELETE FROM audit_events WHERE id = :id"),
                {"id": event_id},
            )
        db.rollback()

        persisted = db.get(AuditEvent, event_id)
        assert persisted is not None
        assert persisted.action == "test.append_only"

        # Deleting a referenced actor must not SET NULL on immutable history.
        with pytest.raises(DBAPIError):
            db.delete(user)
            db.flush()
        db.rollback()
        persisted = db.get(AuditEvent, event_id)
        assert persisted is not None
        assert persisted.actor_user_id == user.id
