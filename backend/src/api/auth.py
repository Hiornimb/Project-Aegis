# Copyright (c) 2026 Project Aegis.
# SPDX-License-Identifier: Apache-2.0

"""Simple API-key authentication + RBAC for Project Aegis (Week 4).

Implements a minimal, header-based scheme suitable for the HITL approval
workflow and admin-gated endpoints. The scheme is intentionally simple:

* Clients send ``X-AEGIS-API-Key: <key>``.
* Two roles: ``admin`` (approver — can approve/reject, manage policies) and
  ``user`` (can read + request approvals).
* When ``AEGIS_AUTH_ENABLED=false`` (default, dev/test), auth is bypassed and
  every request is treated as ``admin`` so the existing Week 1-3 tests pass
  unchanged.

This is a placeholder for a real identity provider (OIDC/SAML); the dependency
contract (``current_principal``) is stable so the swap is localized here.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

from fastapi import Depends, Header, HTTPException, status

from src.config import settings

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Principal:
    """The authenticated caller."""

    role: str  # "admin" | "user" | "anonymous"
    identity: str  # the API key (or "anonymous" when auth is disabled)


def _authenticate(api_key: str | None) -> Principal:
    if not settings.auth_enabled:
        return Principal(role="admin", identity="anonymous")

    if api_key is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing X-AEGIS-API-Key header.",
        )
    if api_key == settings.admin_api_key:
        return Principal(role="admin", identity="admin")
    if settings.user_api_key and api_key == settings.user_api_key:
        return Principal(role="user", identity="user")
    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid API key.",
    )


def current_principal(
    x_aegis_api_key: str | None = Header(default=None, alias="X-AEGIS-API-Key"),
) -> Principal:
    """FastAPI dependency: resolve the authenticated principal."""
    return _authenticate(x_aegis_api_key)


def require_admin(principal: Principal = Depends(current_principal)) -> Principal:
    """FastAPI dependency: require the ``admin`` role."""
    if principal.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin privileges required for this action.",
        )
    return principal
