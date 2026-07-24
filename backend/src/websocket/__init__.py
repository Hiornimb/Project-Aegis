# Copyright (c) 2026 Project Aegis.
# SPDX-License-Identifier: Apache-2.0

"""WebSocket subpackage for Project Aegis (real-time policy sync)."""

from src.websocket.policy_sync import ConnectionManager, policy_sync_endpoint

__all__ = ["ConnectionManager", "policy_sync_endpoint"]
