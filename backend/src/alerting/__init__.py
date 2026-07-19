"""Alerting subpackage: Slack + Email channels + the alert manager."""
from src.alerting import email_alert, slack_alert
from src.alerting.alert_manager import (
    EVENT_LOW_SCORE,
    EVENT_POLICY_VIOLATION,
    EVENT_SHADOW_AI,
    alert_low_score,
    alert_policy_violation,
    alert_shadow_ai,
    dispatch_alert,
)

__all__ = [
    "email_alert",
    "slack_alert",
    "dispatch_alert",
    "alert_policy_violation",
    "alert_shadow_ai",
    "alert_low_score",
    "EVENT_POLICY_VIOLATION",
    "EVENT_SHADOW_AI",
    "EVENT_LOW_SCORE",
]
