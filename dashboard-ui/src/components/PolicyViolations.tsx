// Copyright (c) 2026 Project Aegis.
// SPDX-License-Identifier: Apache-2.0

/**
 * PolicyViolations — recent policy-violation audit events (block/mask actions).
 */
import { RecentViolation } from "../utils/api";

export function PolicyViolations({ violations }: { violations: RecentViolation[] }) {
  return (
    <div className="panel">
      <h2 className="mb-3 text-lg font-semibold">Recent Policy Violations</h2>
      {violations.length === 0 ? (
        <div className="py-6 text-center text-sm text-slate-500">
          No recent violations. Governed agents are compliant.
        </div>
      ) : (
        <ul className="space-y-2">
          {violations.map((v) => (
            <li
              key={v.audit_id}
              className="flex items-start gap-3 rounded-lg border border-aegis-border/60 bg-aegis-bg/40 p-2"
            >
              <span className={`pill ${v.action === "block" ? "pill-bad" : "pill-warn"}`}>
                {v.action}
              </span>
              <div className="min-w-0 flex-1 text-sm">
                <div className="flex flex-wrap items-center gap-x-2">
                  <span className="font-medium text-white">{v.tool_name ?? "unknown tool"}</span>
                  <span className="text-slate-400">on</span>
                  <span className="font-mono text-slate-200">{v.model_name ?? "?"}</span>
                  {v.policy_name ? (
                    <span className="text-xs text-slate-500">policy: {v.policy_name}</span>
                  ) : null}
                </div>
                {v.decision_reason ? (
                  <div className="truncate text-xs text-slate-500">{v.decision_reason}</div>
                ) : null}
                <div className="text-xs text-slate-500">
                  {v.agent_id ?? "unknown agent"} · {new Date(v.timestamp).toLocaleString()}
                </div>
              </div>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
