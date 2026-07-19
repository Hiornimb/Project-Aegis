/**
 * useWebSocket — subscribes to the backend policy-sync WebSocket.
 *
 * On `policy_update` messages it calls `onPolicyUpdate` so the dashboard can
 * refetch policies/scans. It auto-reconnects with a backoff and exposes the
 * connection status for the UI.
 */
import { useEffect, useRef, useState } from "react";
import { PolicySyncMessage, wsPolicySyncUrl } from "../utils/api";

export type WsStatus = "connecting" | "open" | "closed";

export function usePolicySync(
  agentId: string,
  onPolicyUpdate: (msg: PolicySyncMessage) => void
) {
  const [status, setStatus] = useState<WsStatus>("connecting");
  const [lastMessage, setLastMessage] = useState<PolicySyncMessage | null>(null);
  const wsRef = useRef<WebSocket | null>(null);
  const reconnectRef = useRef<number | null>(null);
  const cbRef = useRef(onPolicyUpdate);
  cbRef.current = onPolicyUpdate;

  useEffect(() => {
    let disposed = false;
    let pingTimer: number | null = null;

    const connect = () => {
      if (disposed) return;
      setStatus("connecting");
      const ws = new WebSocket(wsPolicySyncUrl(agentId));
      wsRef.current = ws;

      ws.onopen = () => {
        if (disposed) return;
        setStatus("open");
        pingTimer = window.setInterval(() => {
          if (ws.readyState === WebSocket.OPEN) {
            try {
              ws.send("ping");
            } catch {
              /* ignore */
            }
          }
        }, 25000);
      };

      ws.onmessage = (event: MessageEvent) => {
        let msg: PolicySyncMessage;
        try {
          msg = JSON.parse(typeof event.data === "string" ? event.data : event.data.toString());
        } catch {
          return;
        }
        setLastMessage(msg);
        if (msg.type === "policy_update") {
          cbRef.current(msg);
        }
      };

      ws.onclose = () => {
        if (disposed) return;
        setStatus("closed");
        if (pingTimer) window.clearInterval(pingTimer);
        // Reconnect after 5s.
        reconnectRef.current = window.setTimeout(connect, 5000);
      };

      ws.onerror = () => {
        // Let onclose handle reconnect.
        try {
          ws.close();
        } catch {
          /* ignore */
        }
      };
    };

    connect();

    return () => {
      disposed = true;
      if (pingTimer) window.clearInterval(pingTimer);
      if (reconnectRef.current) window.clearTimeout(reconnectRef.current);
      try {
        wsRef.current?.close();
      } catch {
        /* ignore */
      }
    };
  }, [agentId]);

  return { status, lastMessage };
}
