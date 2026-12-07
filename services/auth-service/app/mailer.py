"""Outbound email for verification and password reset.

The `log` transport prints the message to the service log, which is useful for
local development and tests. Production uses SMTP and the settings validator
refuses to start when verification is enabled without SMTP credentials.
"""
from __future__ import annotations

import smtplib
from email.message import EmailMessage

from brief_common.logging import get_logger

from .config import Settings

logger = get_logger("brief.auth.mailer")


def send_email(settings: Settings, to: str, subject: str, text: str) -> None:
    if settings.email_transport == "log":
        logger.info(
            "email_outbound_log_transport to=%s subject=%s\n%s",
            to,
            subject,
            text,
        )
        return

    if not settings.smtp_host:
        raise RuntimeError("SMTP_HOST is not configured")

    message = EmailMessage()
    message["From"] = settings.email_from
    message["To"] = to
    message["Subject"] = subject
    message.set_content(text)

    try:
        with smtplib.SMTP(
            settings.smtp_host,
            settings.smtp_port,
            timeout=settings.smtp_timeout_seconds,
        ) as smtp:
            smtp.ehlo()
            if settings.smtp_starttls:
                smtp.starttls()
                smtp.ehlo()
            if settings.smtp_username and settings.smtp_password:
                smtp.login(settings.smtp_username, settings.smtp_password)
            smtp.send_message(message)
    except (OSError, smtplib.SMTPException) as exc:
        # Never fail registration because the mail provider hiccuped; the user
        # can request another link, and the failure is visible in the logs.
        logger.error(
            "email_delivery_failed",
            extra={"to": to, "subject": subject},
            exc_info=exc,
        )
        raise
