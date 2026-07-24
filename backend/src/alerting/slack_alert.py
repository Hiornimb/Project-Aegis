# Copyright (c) 2026 Project Aegis.
# SPDX-License-Identifier: Apache-2.0

"""Slack alert channel.

Posts a JSON payload to a Slack incoming-webhook URL. Uses only the standard
library (``urllib.request``) so no extra dependency is required. All network
errors are caught and logged — alerting is best-effort and must never break
the request path that triggered the alert.
"""

from __future__ import annotations

import json
import logging
from typing import Any
from urllib import error, request

from src.config import settings

logger = logging.getLogger(__name__)


def is_configured() -> bool:
    return bool(settings.slack_webhook_url)


def send(
    message: str,
    *,
    title: str = "Project Aegis Alert",
    color: str = "danger",
    fields: dict[str, Any] | None = None,
) -> bool:
    """Send a Slack alert. Returns True on success, False otherwise.

    Args:
        message: Main alert text.
        title: Attachment title.
        color: Slack attachment side-stripe color (``danger``, ``warning``, ``good``).
        fields: Optional extra fields rendered in the attachment.
    """
    url = settings.slack_webhook_url
    if not url:
        logger.debug("Slack alert skipped (no SLACK_WEBHOOK_URL configured).")
        return False

    attachment: dict[str, Any] = {
        "title": title,
        "text": message,
        "color": color,
        "fallback": f"{title}: {message}",
    }
    if fields:
        attachment["fields"] = [
            {"title": k, "value": str(v), "short": len(str(v)) < 80} for k, v in fields.items()
        ]

    payload = json.dumps({"attachments": [attachment]}).encode("utf-8")
    req = request.Request(
        url, data=payload, headers={"Content-Type": "application/json"}, method="POST"
    )
    try:
        with request.urlopen(req, timeout=10) as resp:
            if 200 <= resp.status < 300:
                logger.info("Slack alert sent: %s", title)
                return True
            logger.warning("Slack alert returned HTTP %s", resp.status)
            return False
    except error.URLError as exc:
        logger.warning("Slack alert failed: %s", exc)
        return False
    except Exception:  # pragma: no cover - defensive
        logger.exception("Slack alert raised unexpectedly")
        return False
