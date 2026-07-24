# Copyright (c) 2026 Project Aegis.
# SPDX-License-Identifier: Apache-2.0

"""WebSocket policy-sync (Week 3).

Exposes ``/ws/policy-sync?agent_id=<id>`` so governed agents receive real-time
notifications when the active policy set changes. Agents respond to a
``policy_update`` message by re-fetching ``GET /api/policies?only_active=true``
and re-initializing their local governance wrapper — the backend stays the
single source of truth.

The :class:`ConnectionManager` is a process-local singleton stored on
``app.state.policy_manager``. Broadcasts issued from *synchronous* endpoint
handlers (the policy CRUD routes run in a threadpool) are scheduled onto the
main event loop via :func:`ConnectionManager.broadcast_sync`, which uses
``asyncio.run_coroutine_threadsafe`` against the loop captured at startup.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from fastapi import WebSocket, WebSocketDisconnect

logger = logging.getLogger(__name__)


class ConnectionManager:
    """Tracks live agent WebSocket connections and broadcasts policy events.

    A single instance lives on ``app.state.policy_manager``. It is safe to
    call :meth:`broadcast_sync` from any thread (including sync FastAPI
    handlers running in the threadpool).
    """

    def __init__(self) -> None:
        # (agent_id, websocket) pairs; agent_id may be None/"".
        self._connections: list[tuple[str | None, WebSocket]] = []
        self._loop: asyncio.AbstractEventLoop | None = None

    # ------------------------------------------------------------------ #
    # Lifecycle
    # ------------------------------------------------------------------ #
    def bind_loop(self, loop: asyncio.AbstractEventLoop) -> None:
        """Capture the running event loop so sync callers can schedule work."""
        self._loop = loop

    @property
    def connection_count(self) -> int:
        return len(self._connections)

    # ------------------------------------------------------------------ #
    # Connect / disconnect
    # ------------------------------------------------------------------ #
    async def connect(self, agent_id: str | None, websocket: WebSocket) -> None:
        await websocket.accept()
        self._connections.append((agent_id, websocket))
        logger.info(
            "Policy-sync WS connected: agent_id=%s (total=%d)",
            agent_id or "?",
            len(self._connections),
        )
        await self._send(
            websocket,
            {
                "type": "hello",
                "agent_id": agent_id,
                "message": "connected to policy-sync",
            },
        )

    def disconnect(self, agent_id: str | None, websocket: WebSocket) -> None:
        self._connections = [(aid, ws) for (aid, ws) in self._connections if ws is not websocket]
        logger.info(
            "Policy-sync WS disconnected: agent_id=%s (total=%d)",
            agent_id or "?",
            len(self._connections),
        )

    # ------------------------------------------------------------------ #
    # Broadcast
    # ------------------------------------------------------------------ #
    async def _send(self, websocket: WebSocket, message: dict[str, Any]) -> None:
        try:
            await websocket.send_json(message)
        except Exception:  # pragma: no cover - defensive
            logger.debug("Failed to send WS message to a client", exc_info=True)

    async def broadcast(self, message: dict[str, Any]) -> int:
        """Async broadcast to all connected agents. Returns the count reached."""
        if not self._connections:
            return 0
        # Snapshot to avoid mutation-during-iteration.
        targets = list(self._connections)
        delivered = 0
        for _agent_id, ws in targets:
            await self._send(ws, message)
            delivered += 1
        return delivered

    def broadcast_sync(self, message: dict[str, Any]) -> None:
        """Fire-and-forget broadcast callable from sync (threadpool) handlers.

        Schedules :meth:`broadcast` on the bound event loop and returns
        immediately. No-op when there are no connections or no loop is bound
        (e.g. during tests that don't run the server).
        """
        if not self._connections or self._loop is None:
            return
        try:
            asyncio.run_coroutine_threadsafe(self.broadcast(message), self._loop)
        except Exception:  # pragma: no cover - defensive
            logger.exception("Failed to schedule policy-sync broadcast")


# --------------------------------------------------------------------------- #
# Endpoint
# --------------------------------------------------------------------------- #
async def policy_sync_endpoint(websocket: WebSocket, agent_id: str | None = None) -> None:
    """``/ws/policy-sync?agent_id=<id>`` — agent-facing policy update stream.

    Lifecycle:
      * On connect: ``hello`` is sent and the connection is registered.
      * On policy create/update/delete: a ``policy_update`` message is
        broadcast (see :func:`src.api.policies`).
      * The server periodically sends ``heartbeat`` messages so proxies do not
        idle-close the socket.
    """
    manager: ConnectionManager = websocket.app.state.policy_manager
    await manager.connect(agent_id, websocket)
    try:
        while True:
            # Agents may send ``ping`` text frames; we don't expect content but
            # must drain the socket to detect disconnects.
            try:
                data = await asyncio.wait_for(websocket.receive_text(), timeout=30.0)
            except TimeoutError:
                await manager._send(websocket, {"type": "heartbeat"})
                continue
            # Echo pings for liveness; ignore everything else.
            if isinstance(data, str) and data.strip().lower() == "ping":
                await manager._send(websocket, {"type": "heartbeat"})
    except WebSocketDisconnect:
        pass
    finally:
        manager.disconnect(agent_id, websocket)
