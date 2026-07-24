# Copyright (c) 2026 Project Aegis.
# SPDX-License-Identifier: Apache-2.0

"""Central runtime configuration for Project Aegis.

All Week 3 settings (HMAC secret, alerting channels, score threshold) are read
from environment variables here so the rest of the codebase imports a single
``settings`` object instead of calling ``os.getenv`` ad hoc.

Secrets
-------
``AEGIS_AUDIT_HMAC_SECRET`` is the key used to build the tamper-evident audit
hash-chain. In production it MUST be set to a high-entropy value and kept
constant — changing it invalidates every previously stored ``hmac_hash``.
When unset, a deterministic dev-only value is used so local/test runs work;
this is logged loudly at startup.
"""

from __future__ import annotations

import logging
import os

logger = logging.getLogger("aegis.config")

# Dev-only fallback secret. Never use in production; startup logs a warning.
_DEV_HMAC_SECRET = "aegis-dev-hmac-secret-DO-NOT-USE-IN-PROD"


def _get(key: str, default: str | None = None) -> str | None:
    value = os.getenv(key)
    return value if value not in (None, "") else default


class Settings:
    """Lazy, env-driven settings. Reads happen at attribute access time so
    tests that monkeypatch ``os.environ`` (or the attributes directly) are
    picked up without re-importing."""

    @property
    def hmac_secret(self) -> str:
        secret = _get("AEGIS_AUDIT_HMAC_SECRET")
        if not secret:
            logger.warning(
                "AEGIS_AUDIT_HMAC_SECRET is not set — using insecure dev fallback. "
                "Set it to a high-entropy value in production."
            )
            return _DEV_HMAC_SECRET
        return secret

    # --- Alerting: Slack -------------------------------------------------- #
    @property
    def slack_webhook_url(self) -> str | None:
        return _get("SLACK_WEBHOOK_URL")

    # --- Alerting: Email/SMTP -------------------------------------------- #
    @property
    def smtp_host(self) -> str | None:
        return _get("EMAIL_SMTP_HOST")

    @property
    def smtp_port(self) -> int:
        return int(_get("EMAIL_SMTP_PORT", "587") or "587")

    @property
    def smtp_user(self) -> str | None:
        return _get("EMAIL_SMTP_USER")

    @property
    def smtp_password(self) -> str | None:
        return _get("EMAIL_SMTP_PASSWORD")

    @property
    def smtp_from(self) -> str | None:
        return _get("EMAIL_SMTP_FROM")

    @property
    def email_alert_to(self) -> str | None:
        return _get("EMAIL_ALERT_TO")

    @property
    def smtp_use_tls(self) -> bool:
        return (_get("EMAIL_SMTP_USE_TLS", "true") or "true").lower() in {
            "1",
            "true",
            "yes",
        }

    # --- Alerting thresholds --------------------------------------------- #
    @property
    def score_alert_threshold(self) -> int:
        """Governance score below which a low-score alert fires."""
        return int(_get("GOVERNANCE_SCORE_ALERT_THRESHOLD", "50") or "50")

    @property
    def alerting_enabled(self) -> bool:
        """True when at least one alert channel is configured."""
        return bool(self.slack_webhook_url or (self.smtp_host and self.email_alert_to))

    # --- Week 4: OPA / GitOps policy engine ------------------------------- #
    @property
    def opa_policy_path(self) -> str:
        """Path to the Rego policy bundle/file (GitOps). May be a local file
        or a git URL (prefixed with ``git+``)."""
        return _get("OPA_POLICY_PATH", "policies/policies.rego") or "policies/policies.rego"

    @property
    def opa_binary_path(self) -> str:
        """Path to the ``opa`` binary. When absent, evaluation falls back to
        the built-in Python Rego-subset interpreter."""
        return _get("OPA_PATH", "opa") or "opa"

    @property
    def opa_sync_interval(self) -> int:
        """Seconds between periodic Rego policy re-loads from Git."""
        return int(_get("OPA_SYNC_INTERVAL", "300") or "300")

    # --- Week 4: auth / RBAC (simple API-key scheme) ---------------------- #
    @property
    def admin_api_key(self) -> str:
        """API key granting admin (approver) privileges. Required for HITL
        approve/reject. Defaults to an insecure dev value."""
        return _get("AEGIS_ADMIN_API_KEY", "aegis-admin-dev-key") or "aegis-admin-dev-key"

    @property
    def user_api_key(self) -> str | None:
        """Optional API key for ordinary (read + request) users."""
        return _get("AEGIS_USER_API_KEY")

    @property
    def auth_enabled(self) -> bool:
        """When False, auth is bypassed (dev/test only)."""
        return (_get("AEGIS_AUTH_ENABLED", "false") or "false").lower() in {
            "1",
            "true",
            "yes",
        }

    # --- Week 4: rate limiting -------------------------------------------- #
    @property
    def rate_limit_enabled(self) -> bool:
        return (_get("AEGIS_RATE_LIMIT_ENABLED", "false") or "false").lower() in {
            "1",
            "true",
            "yes",
        }

    @property
    def rate_limit_default(self) -> str:
        """Default slowapi limit string, e.g. '60/minute'."""
        return _get("AEGIS_RATE_LIMIT_DEFAULT", "120/minute") or "120/minute"


settings = Settings()
