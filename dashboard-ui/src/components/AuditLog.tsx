// Copyright (c) 2026 Project Aegis.
// SPDX-License-Identifier: Apache-2.0

/**
 * AuditLog — tamper-evident audit log viewer.
 *
 * Fetches /api/audit/logs?chain_verify=true so each row shows a per-row
 * chain-verification badge (green = valid, red = tampered/broken). The global
 * chain status is shown in the header.
 */
import { useEffect, useState } from "react";
import { Api, AuditLogRow, AuditLogsResponse } from "../utils/api";

export function AuditLog({ refreshKey }: { refreshKey: number }) {
  const [data, setData] = useState<AuditLogsResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [filter, setFilter] = useState<string>("");

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    Api.auditLogs({ chain_verify: true, filter: filter || undefined, limit: 100 })
      .then((res) => {
        if (!cancelled) setData(res);
      })
      .catch(() => {
        if (!cancelled) setData(null);
      })
      .finally(() => !cancelled && setLoading(false));
    return () => {
      cancelled = true;
    };
  }, [refreshKey, filter]);

  const chain = data?.chain;
  const logs: AuditLogRow[] = data?.logs ?? [];

  return (
    <div className="panel">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-lg font-semibold">Audit Log (tamper-evident)</h2>
        {chain && (
          <span className={`pill ${chain.valid ? "pill-ok" : "pill-bad"}`}>
            {chain.valid
              ? `chain valid · ${chain.total} entries`
              : `chain BROKEN at id=${chain.broken_at}`}
          </span>
        )}
      </div>

      <div className="mb-2 flex gap-1">
        {["", "violation"].map((f) => (
          <button
            key={f || "all"}
            onClick={() => setFilter(f)}
            className={`btn-ghost ${filter === f ? "border-aegis-accent text-white" : ""}`}
          >
            {f === "violation" ? "violations only" : "all"}
          </button>
        ))}
      </div>

      <div className="max-h-96 overflow-y-auto">
        <table className="w-full text-xs">
          <thead className="sticky top-0 bg-aegis-panel text-left text-slate-400">
            <tr>
              <th className="py-2 pr-2">ID</th>
              <th className="py-2 pr-2">Action</th>
              <th className="py-2 pr-2">Tool</th>
              <th className="py-2 pr-2">Model</th>
              <th className="py-2 pr-2">Agent</th>
              <th className="py-2 pr-2">Time</th>
              <th className="py-2 pr-2">HMAC</th>
              <th className="py-2 pr-2">Chain</th>
            </tr>
          </thead>
          <tbody>
            {loading && (
              <tr>
                <td colSpan={8} className="py-6 text-center text-slate-500">
                  Loading…
                </td>
              </tr>
            )}
            {!loading && logs.length === 0 && (
              <tr>
                <td colSpan={8} className="py-6 text-center text-slate-500">
                  No audit events yet.
                </td>
              </tr>
            )}
            {logs.map((row) => {
              const valid = row.chain_valid;
              return (
                <tr key={row.id} className="border-t border-aegis-border/40">
                  <td className="py-1.5 pr-2 text-slate-400">{row.id}</td>
                  <td className={`py-1.5 pr-2 ${actionColor(row.action)}`}>{row.action}</td>
                  <td className="py-1.5 pr-2">{row.tool_name ?? "—"}</td>
                  <td className="py-1.5 pr-2 font-mono">{row.model_name ?? "—"}</td>
                  <td className="py-1.5 pr-2 text-slate-400">{row.agent_id ?? "—"}</td>
                  <td className="py-1.5 pr-2 text-slate-500">
                    {new Date(row.timestamp).toLocaleTimeString()}
                  </td>
                  <td className="py-1.5 pr-2 font-mono text-slate-500">
                    {(row.hmac_hash ?? "").slice(0, 10) || "—"}
                  </td>
                  <td className="py-1.5 pr-2">
                    {valid === null || valid === undefined ? (
                      <span className="text-slate-600">—</span>
                    ) : valid ? (
                      <span className="pill pill-ok">ok</span>
                    ) : (
                      <span className="pill pill-bad">broken</span>
                    )}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
}

function actionColor(action: string): string {
  if (action === "block") return "text-red-300";
  if (action === "mask") return "text-amber-300";
  return "text-emerald-300";
}
