# Copyright (c) 2026 Project Aegis.
# SPDX-License-Identifier: Apache-2.0

"""Email alert channel via SMTP.

Uses the standard-library ``smtplib`` (with optional STARTTLS) so no extra
dependency is required. Connection/auth errors are caught and logged — alerting
is best-effort and must never break the request path that triggered the alert.
"""

from __future__ import annotations

import logging
import smtplib
from email.message import EmailMessage
from typing import Any

from src.config import settings

logger = logging.getLogger(__name__)


def is_configured() -> bool:
    return bool(settings.smtp_host and settings.email_alert_to and settings.smtp_from)


def send(
    message: str,
    *,
    subject: str = "Project Aegis Alert",
    fields: dict[str, Any] | None = None,
) -> bool:
    """Send an email alert. Returns True on success, False otherwise."""
    if not is_configured():
        logger.debug("Email alert skipped (SMTP not fully configured).")
        return False

    body = message
    if fields:
        body += "\n\nDetails:\n" + "\n".join(f"  - {k}: {v}" for k, v in fields.items())

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = settings.smtp_from or ""
    msg["To"] = settings.email_alert_to or ""
    msg.set_content(body)

    try:
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=15) as server:
            if settings.smtp_use_tls:
                server.starttls()
            if settings.smtp_user and settings.smtp_password:
                server.login(settings.smtp_user, settings.smtp_password)
            server.send_message(msg)
        logger.info("Email alert sent to %s: %s", settings.email_alert_to, subject)
        return True
    except smtplib.SMTPException as exc:
        logger.warning("Email alert SMTP error: %s", exc)
        return False
    except Exception:  # pragma: no cover - defensive
        logger.exception("Email alert raised unexpectedly")
        return False
