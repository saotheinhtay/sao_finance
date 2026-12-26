"""SMTP delivery for security-sensitive account recovery messages."""
import smtplib
from email.message import EmailMessage
from urllib.parse import urlencode

from app.core.config import settings


def send_password_reset_email(recipient: str, token: str) -> None:
    """Send a one-time reset link. Never log or persist the raw token."""
    if not settings.smtp_host or not settings.smtp_from_email:
        raise RuntimeError("Password reset email delivery is not configured")

    query = urlencode({"reset_token": token})
    reset_url = f"{settings.frontend_base_url.rstrip('/')}/?{query}"
    message = EmailMessage()
    message["Subject"] = "Reset your SAO Finance password"
    message["From"] = settings.smtp_from_email
    message["To"] = recipient
    message.set_content(
        "A password reset was requested for your SAO Finance account.\n\n"
        f"Use this one-time link within 15 minutes: {reset_url}\n\n"
        "If you did not request this, ignore this message. Your current password remains unchanged."
    )
    message.add_alternative(
        "<p>A password reset was requested for your SAO Finance account.</p>"
        f'<p><a href="{reset_url}">Reset your password</a></p>'
        "<p>This one-time link expires in 15 minutes. If you did not request it, "
        "ignore this message; your current password remains unchanged.</p>",
        subtype="html",
    )

    if settings.smtp_use_ssl:
        with smtplib.SMTP_SSL(settings.smtp_host, settings.smtp_port, timeout=10) as server:
            if settings.smtp_username:
                server.login(settings.smtp_username, settings.smtp_password or "")
            server.send_message(message)
    else:
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as server:
            server.ehlo()
            server.starttls()
            server.ehlo()
            if settings.smtp_username:
                server.login(settings.smtp_username, settings.smtp_password or "")
            server.send_message(message)
