"""Transactional email. SMTP (SMTP_HOST) is used when configured, otherwise Resend (RESEND_API_KEY)."""

from __future__ import annotations

import html
import logging
import smtplib
import ssl
from email.message import EmailMessage

import httpx

from app.core.config import get_settings

logger = logging.getLogger("careerlens.email")


def email_configured() -> bool:
    settings = get_settings()
    return bool(settings.smtp_host or settings.resend_api_key)


def _send_smtp(to: str, subject: str, text: str, body_html: str) -> bool:
    settings = get_settings()
    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = settings.email_from or settings.smtp_user
    message["To"] = to
    message.set_content(text)
    message.add_alternative(body_html, subtype="html")
    try:
        if settings.smtp_port == 465:
            with smtplib.SMTP_SSL(
                settings.smtp_host, settings.smtp_port, timeout=10, context=ssl.create_default_context()
            ) as server:
                if settings.smtp_user:
                    server.login(settings.smtp_user, settings.smtp_password)
                server.send_message(message)
        else:
            with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as server:
                server.starttls(context=ssl.create_default_context())
                if settings.smtp_user:
                    server.login(settings.smtp_user, settings.smtp_password)
                server.send_message(message)
        return True
    except (smtplib.SMTPException, OSError):
        logger.exception("SMTP send failed")
        return False


def _send_resend(to: str, subject: str, body_html: str) -> bool:
    settings = get_settings()
    try:
        response = httpx.post(
            "https://api.resend.com/emails",
            headers={"Authorization": f"Bearer {settings.resend_api_key}"},
            json={"from": settings.email_from, "to": [to], "subject": subject, "html": body_html},
            timeout=8.0,
        )
        response.raise_for_status()
        return True
    except httpx.HTTPError:
        logger.exception("Resend send failed")
        return False


def send_password_reset_otp(to: str, otp: str, valid_minutes: int) -> bool:
    """Email a one-time password-reset code. Returns True when a provider accepted the message."""
    settings = get_settings()
    subject = "Your CareerLens AI password reset code"
    text = (
        f"Your CareerLens AI password reset code is {otp}.\n"
        f"It expires in {valid_minutes} minutes. If you did not ask for this, ignore this email."
    )
    body_html = (
        "<p>We received a request to reset your CareerLens AI password.</p>"
        f'<p style="font-size:28px;letter-spacing:6px;font-weight:700;font-family:monospace">{html.escape(otp)}</p>'
        f"<p>This code expires in {valid_minutes} minutes and can be used once. "
        "Never share it with anyone.</p>"
        "<p>If you did not ask for this, you can ignore this email.</p>"
    )
    if not email_configured():
        if settings.is_production:
            logger.warning(
                "Password reset requested but no email provider is configured (SMTP_HOST or RESEND_API_KEY)."
            )
        else:
            logger.info("DEV ONLY - password reset code for %s: %s", to, otp)
        return False
    if settings.smtp_host:
        return _send_smtp(to, subject, text, body_html)
    return _send_resend(to, subject, body_html)
