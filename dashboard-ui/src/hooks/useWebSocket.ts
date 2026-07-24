// Copyright (c) 2026 Project Aegis.
// SPDX-License-Identifier: Apache-2.0

/**
 * usePolicySync — subscribe to the backend /ws/policy-sync WebSocket.
 *
 * Builds the WS URL from the current page origin (wss:// on https, ws:// on
 * http) so it works in dev (Vite proxy), in docker-compose (nginx), and in the
 * single-container Render deploy (FastAPI serves the API + bundle on one
 * origin). Auto-reconnects with exponential backoff.
 */
import { useCallback, useEffect, useRef, useState } from "react";
import type { PolicySyncMessage } from "../utils/api";

export type WsStatus = "connecting" | "open" | "closed";

function buildWsUrl(agentId: string): string {
  const proto = window.location.protocol === "https:" ? "wss:" : "ws:";
  const host = window.location.host; // host + port
  return `${proto}//${host}/ws/policy-sync?agent_id=${encodeURIComponent(agentId)}`;
}

export function usePolicySync(
  agentId: string,
  onMessage: (msg: PolicySyncMessage) => void,
): { status: WsStatus } {
  const [status, setStatus] = useState<WsStatus>("connecting");
  const onMessageRef = useRef(onMessage);
  // Keep the latest callback without re-opening the socket on every render.
  useEffect(() => {
    onMessageRef.current = onMessage;
  }, [onMessage]);

  // Stable reconnect-backoff timer + socket handles.
  const socketRef = useRef<WebSocket | null>(null);
  const reconnectRef = useRef<number | null>(null);
  const attemptRef = useRef(0);
  const closedByUsRef = useRef(false);

  const clearReconnect = useCallback(() => {
    if (reconnectRef.current !== null) {
      window.clearTimeout(reconnectRef.current);
      reconnectRef.current = null;
    }
  }, []);

  const connect = useCallback(() => {
    clearReconnect();
    if (socketRef.current) {
      socketRef.current.close();
      socketRef.current = null;
    }

    setStatus("connecting");
    let socket: WebSocket;
    try {
      socket = new WebSocket(buildWsUrl(agentId));
    } catch {
      scheduleReconnect();
      return;
    }
    socketRef.current = socket;

    socket.onopen = () => {
      attemptRef.current = 0;
      setStatus("open");
    };

    socket.onmessage = (event: MessageEvent<string>) => {
      try {
        const msg = JSON.parse(event.data) as PolicySyncMessage;
        onMessageRef.current(msg);
      } catch {
        // Ignore malformed frames; the server always sends valid JSON.
      }
    };

    socket.onerror = () => {
      // Let onclose handle reconnect to avoid double-scheduling.
      setStatus("closed");
    };

    socket.onclose = () => {
      setStatus("closed");
      socketRef.current = null;
      if (!closedByUsRef.current) {
        scheduleReconnect();
      }
    };

    function scheduleReconnect() {
      clearReconnect();
      attemptRef.current += 1;
      const delay = Math.min(1000 * 2 ** attemptRef.current, 15_000);
      reconnectRef.current = window.setTimeout(connect, delay);
    }
  }, [agentId, clearReconnect]);

  useEffect(() => {
    closedByUsRef.current = false;
    connect();
    return () => {
      closedByUsRef.current = true;
      clearReconnect();
      if (socketRef.current) {
        socketRef.current.close();
        socketRef.current = null;
      }
    };
  }, [connect, clearReconnect]);

  return { status };
}
