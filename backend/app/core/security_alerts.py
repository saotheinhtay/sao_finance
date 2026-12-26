"""Best-effort, deduplicated account security email notifications."""
import hashlib
import logging

from redis import Redis
from redis.exceptions import RedisError

from app.core.config import settings
from app.core.mailer import send_security_alert_email

logger = logging.getLogger(__name__)
redis_client = Redis.from_url(
    settings.redis_url, decode_responses=True,
    socket_timeout=2, socket_connect_timeout=2,
)

_ALERTS = {
    "new_device_login": "New device sign-in",
    "password_reset": "Password reset completed",
    "mfa_enabled": "Multi-factor authentication enabled",
    "mfa_disabled": "Multi-factor authentication disabled",
    "mfa_recovery_codes_rotated": "MFA recovery codes changed",
    "email_verified": "Email address verified",
    "repeated_failed_login": "Repeated failed sign-in attempts",
}


def notify_security_event(user, event: str, details: str) -> None:
    """Send an email once per event window. Failures never interrupt account operations."""
    subject = _ALERTS.get(event)
    if not subject:
        logger.warning("Unknown security notification event: %s", event)
        return
    key_material = f"{user.id}:{event}"
    key = "sao:security-alert:" + hashlib.sha256(key_material.encode("utf-8")).hexdigest()
    try:
        claimed = redis_client.set(key, "1", nx=True, ex=300)
        if not claimed:
            return
    except RedisError:
        logger.exception("Security alert deduplication unavailable")
        return
    try:
        send_security_alert_email(user.email, f"SAO Finance security alert: {subject}", details)
    except Exception:
        logger.exception("Security alert email delivery failed for user %s", user.id)
