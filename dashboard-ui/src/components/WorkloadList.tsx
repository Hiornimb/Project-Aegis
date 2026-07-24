// Copyright (c) 2026 Project Aegis.
// SPDX-License-Identifier: Apache-2.0

/**
 * WorkloadList — table of discovered AI workloads (from k8s-aibom ML-BOMs)
 * with governance status (governed / pending / violation).
 */
import { DashboardWorkload } from "../utils/api";

const STATUS_PILL: Record<DashboardWorkload["status"], string> = {
  governed: "pill pill-ok",
  pending: "pill pill-warn",
  violation: "pill pill-bad",
};

const ACTION_COLOR: Record<string, string> = {
  allow: "text-emerald-300",
  block: "text-red-300",
  mask: "text-amber-300",
};

export function WorkloadList({
  workloads,
  loading,
  filter,
  onFilter,
}: {
  workloads: DashboardWorkload[];
  loading: boolean;
  filter: string;
  onFilter: (f: string) => void;
}) {
  const filters = ["all", "governed", "pending", "violation"];
  return (
    <div className="panel">
      <div className="mb-3 flex items-center justify-between">
        <h2 className="text-lg font-semibold">Discovered Workloads</h2>
        <div className="flex gap-1">
          {filters.map((f) => (
            <button
              key={f}
              onClick={() => onFilter(f)}
              className={`btn-ghost ${filter === f ? "border-aegis-accent text-white" : ""}`}
            >
              {f}
            </button>
          ))}
        </div>
      </div>
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="text-left text-slate-400">
            <tr>
              <th className="py-2 pr-3">Workload</th>
              <th className="py-2 pr-3">Model</th>
              <th className="py-2 pr-3">Score</th>
              <th className="py-2 pr-3">Policy</th>
              <th className="py-2 pr-3">Violations</th>
              <th className="py-2 pr-3">Status</th>
              <th className="py-2 pr-3">Last Scan</th>
            </tr>
          </thead>
          <tbody>
            {loading && (
              <tr>
                <td colSpan={7} className="py-6 text-center text-slate-500">
                  Loading…
                </td>
              </tr>
            )}
            {!loading && workloads.length === 0 && (
              <tr>
                <td colSpan={7} className="py-6 text-center text-slate-500">
                  No workloads discovered yet. POST an ML-BOM to /webhook/mlbom.
                </td>
              </tr>
            )}
            {workloads.map((w) => (
              <tr key={w.id} className="border-t border-aegis-border/60">
                <td className="py-2 pr-3">
                  <div className="font-medium">{w.workload_name}</div>
                  <div className="text-xs text-slate-500">{w.cluster_name}</div>
                </td>
                <td className="py-2 pr-3">
                  {w.model_name ?? <span className="text-slate-500">—</span>}
                  {w.framework ? (
                    <span className="ml-1 text-xs text-slate-500">({w.framework})</span>
                  ) : null}
                </td>
                <td className="py-2 pr-3">
                  {w.latest_score === null ? (
                    <span className="text-slate-500">—</span>
                  ) : (
                    <span className={scoreColor(w.latest_score)}>{w.latest_score.toFixed(0)}</span>
                  )}
                </td>
                <td className={`py-2 pr-3 ${ACTION_COLOR[w.policy_action] ?? ""}`}>
                  {w.policy_action}
                </td>
                <td className="py-2 pr-3">{w.violation_count}</td>
                <td className="py-2 pr-3">
                  <span className={STATUS_PILL[w.status]}>{w.status}</span>
                </td>
                <td className="py-2 pr-3 text-xs text-slate-400">
                  {w.latest_scan_at ? new Date(w.latest_scan_at).toLocaleString() : "never"}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

function scoreColor(score: number): string {
  if (score >= 80) return "text-emerald-300";
  if (score >= 50) return "text-amber-300";
  return "text-red-300";
}
