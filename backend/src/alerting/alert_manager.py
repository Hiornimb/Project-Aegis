# Copyright (c) 2026 Project Aegis.
# SPDX-License-Identifier: Apache-2.0

"""Alert manager — evaluates events and dispatches to configured channels.

Trigger policy (Week 3):

    1. ``policy_violation``  — an agent action was blocked. Severity: ``high``.
       Fires when an ``AuditLog`` row with ``action == "block"`` is created.
    2. ``shadow_ai``         — a discovered workload has no governing policy
       (no active policy matches its model). Severity: ``high``.
    3. ``low_score``         — a governance scan produced a score below
       ``GOVERNANCE_SCORE_ALERT_THRESHOLD`` (default 50). Severity: ``warning``.

Dispatch is best-effort and synchronous; callers that want to avoid blocking
the request path should invoke :func:`dispatch_alert` inside a FastAPI
``BackgroundTasks`` (the webhook + audit endpoints already do this).
"""

from __future__ import annotations

import logging
from typing import Any

from src.alerting import email_alert, slack_alert
from src.config import settings

logger = logging.getLogger(__name__)

# Event types recognized by the manager.
EVENT_POLICY_VIOLATION = "policy_violation"
EVENT_SHADOW_AI = "shadow_ai"
EVENT_LOW_SCORE = "low_score"

_SEVERITY_COLOR = {
    "high": "danger",
    "warning": "warning",
    "info": "good",
}


def dispatch_alert(
    event_type: str,
    *,
    title: str | None = None,
    message: str,
    fields: dict[str, Any] | None = None,
    severity: str = "high",
) -> bool:
    """Dispatch one alert to every configured channel.

    Returns True if at least one channel accepted the alert. When no channel is
    configured, the alert is only logged (so the pipeline still "works" in dev).
    """
    if not settings.alerting_enabled:
        logger.info("Alert (no channels configured) [%s]: %s", event_type, message)
        return False

    safe_title = title or f"Aegis Alert: {event_type}"
    color = _SEVERITY_COLOR.get(severity, "warning")
    delivered = False

    if slack_alert.is_configured():
        ok = slack_alert.send(message, title=safe_title, color=color, fields=fields)
        delivered = delivered or ok
    if email_alert.is_configured():
        ok = email_alert.send(message, subject=safe_title, fields=fields)
        delivered = delivered or ok

    if not delivered:
        logger.warning("Alert dispatch failed for all channels [%s]: %s", event_type, message)
    return delivered


# --------------------------------------------------------------------------- #
# Typed convenience helpers
# --------------------------------------------------------------------------- #
def alert_policy_violation(
    *,
    agent_id: str | None,
    model_name: str | None,
    tool_name: str | None,
    policy_name: str | None,
    reason: str | None,
) -> None:
    """Fire on a blocked agent action."""
    dispatch_alert(
        EVENT_POLICY_VIOLATION,
        title="Policy Violation — agent action blocked",
        message=(
            f"A governed agent was blocked from executing tool "
            f"{tool_name!r} on model {model_name!r}."
        ),
        fields={
            "agent_id": agent_id or "unknown",
            "model": model_name or "unknown",
            "tool": tool_name or "unknown",
            "policy": policy_name or "none",
            "reason": reason or "",
        },
        severity="high",
    )


def alert_shadow_ai(
    *, workload_name: str, model_name: str | None, cluster_name: str | None
) -> None:
    """Fire on a discovered workload that has no governing policy."""
    dispatch_alert(
        EVENT_SHADOW_AI,
        title="Shadow AI detected — ungoverned workload",
        message=(
            f"Workload {workload_name!r} (model={model_name!r}) has no active "
            f"governance policy and is running uncontrolled."
        ),
        fields={
            "workload": workload_name,
            "model": model_name or "unknown",
            "cluster": cluster_name or "unknown",
        },
        severity="high",
    )


def alert_low_score(
    *, mlbom_id: int, workload_name: str, score: float, threshold: int | None = None
) -> None:
    """Fire when a scan's governance score drops below the threshold."""
    thr = threshold if threshold is not None else settings.score_alert_threshold
    dispatch_alert(
        EVENT_LOW_SCORE,
        title="Low governance score",
        message=(
            f"Workload {workload_name!r} (MLBOM id={mlbom_id}) scored "
            f"{score:.1f}, below the alert threshold of {thr}."
        ),
        fields={
            "mlbom_id": mlbom_id,
            "workload": workload_name,
            "score": round(score, 1),
            "threshold": thr,
        },
        severity="warning",
    )
