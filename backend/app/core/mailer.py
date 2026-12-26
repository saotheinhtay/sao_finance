"""SMTP delivery for security-sensitive account recovery messages."""
import smtplib
from email.message import EmailMessage
from urllib.parse import urlencode

from app.core.config import settings


def send_email_verification_email(recipient: str, token: str) -> None:
    """Send a 24-hour one-time verification link without logging its token."""
    if not settings.smtp_host or not settings.smtp_from_email:
        raise RuntimeError("Email verification delivery is not configured")
    query = urlencode({"verify_email_token": token})
    verification_url = f"{settings.frontend_base_url.rstrip('/')}/?{query}"
    message = EmailMessage()
    message["Subject"] = "Verify your SAO Finance email address"
    message["From"] = settings.smtp_from_email
    message["To"] = recipient
    message.set_content(
        "Welcome to SAO Finance. Verify your email address using this one-time link "
        f"within 24 hours: {verification_url}\n\n"
        "If you did not create this account, you can ignore this message."
    )
    message.add_alternative(
        "<p>Welcome to SAO Finance. Verify your email address to activate your account.</p>"
        f'<p><a href="{verification_url}">Verify email address</a></p>'
        "<p>This one-time link expires in 24 hours. If you did not create this account, "
        "you can ignore this message.</p>",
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


def send_security_alert_email(recipient: str, subject: str, details: str) -> None:
    """Send a security notification without including secrets or authentication tokens."""
    from html import escape

    if not settings.smtp_host or not settings.smtp_from_email:
        raise RuntimeError("Security alert email delivery is not configured")
    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = settings.smtp_from_email
    message["To"] = recipient
    message.set_content(
        "A security-related change was detected on your SAO Finance account.\\n\\n"
        f"{details}\\n\\n"
        "If you do not recognize this activity, sign in, review Account security, "
        "revoke unfamiliar sessions, and change your password."
    )
    message.add_alternative(
        "<p>A security-related change was detected on your SAO Finance account.</p>"
        f"<p>{escape(details)}</p>"
        "<p>If you do not recognize this activity, sign in, review Account security, "
        "revoke unfamiliar sessions, and change your password.</p>",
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
