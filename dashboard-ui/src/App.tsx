// Copyright (c) 2026 Project Aegis.
// SPDX-License-Identifier: Apache-2.0

/**
 * Project Aegis — Governance Dashboard (Week 4).
 *
 * Tab-based layout: Overview (workloads, scores, violations, audit, policies),
 * Approvals (HITL), Reports (compliance export), and Settings (OPA sync).
 * Subscribes to the /ws/policy-sync WebSocket so policy changes refresh the
 * dashboard in real time.
 */
import { useCallback, useEffect, useState } from "react";
import { Api, DashboardSummary, DashboardWorkload, PolicySyncMessage } from "./utils/api";
import { usePolicySync } from "./hooks/useWebSocket";
import { GovernanceScore } from "./components/GovernanceScore";
import { WorkloadList } from "./components/WorkloadList";
import { PolicyViolations } from "./components/PolicyViolations";
import { AuditLog } from "./components/AuditLog";
import { PolicyEditor } from "./components/PolicyEditor";
import { Approvals } from "./components/Approvals";
import { Reports } from "./components/Reports";
import { Settings } from "./components/Settings";

type Tab = "overview" | "approvals" | "reports" | "settings";

export default function App() {
  const [tab, setTab] = useState<Tab>("overview");
  const [summary, setSummary] = useState<DashboardSummary | null>(null);
  const [workloads, setWorkloads] = useState<DashboardWorkload[]>([]);
  const [workloadFilter, setWorkloadFilter] = useState("all");
  const [loadingWorkloads, setLoadingWorkloads] = useState(true);
  const [refreshKey, setRefreshKey] = useState(0);
  const [backendUp, setBackendUp] = useState(true);

  const refreshAll = useCallback(() => {
    setRefreshKey((k) => k + 1);
  }, []);

  // Dashboard summary.
  useEffect(() => {
    let cancelled = false;
    Api.dashboard()
      .then((s) => {
        if (!cancelled) {
          setSummary(s);
          setBackendUp(true);
        }
      })
      .catch(() => !cancelled && setBackendUp(false));
    return () => {
      cancelled = true;
    };
  }, [refreshKey]);

  // Workloads (re-fetch on filter change or refresh).
  useEffect(() => {
    let cancelled = false;
    setLoadingWorkloads(true);
    Api.workloads(workloadFilter, 100, 0)
      .then((w) => !cancelled && setWorkloads(w.workloads))
      .catch(() => !cancelled && setWorkloads([]))
      .finally(() => !cancelled && setLoadingWorkloads(false));
    return () => {
      cancelled = true;
    };
  }, [workloadFilter, refreshKey]);

  // Real-time policy sync — refresh everything on a policy_update.
  const onPolicyUpdate = useCallback((_msg: PolicySyncMessage) => {
    refreshAll();
  }, [refreshAll]);

  const ws = usePolicySync("dashboard-ui", onPolicyUpdate);

  // Auto-refresh dashboard every 15s as a backstop to the WS.
  useEffect(() => {
    const t = window.setInterval(refreshAll, 15000);
    return () => window.clearInterval(t);
  }, [refreshAll]);

  const score = summary?.compliance_score ?? 0;
  const governed = summary?.governed_workloads ?? 0;
  const total = summary?.total_workloads ?? 0;

  const tabs: { id: Tab; label: string }[] = [
    { id: "overview", label: "Overview" },
    { id: "approvals", label: "Approvals" },
    { id: "reports", label: "Reports" },
    { id: "settings", label: "Settings" },
  ];

  return (
    <div className="min-h-screen bg-aegis-bg">
      <header className="border-b border-aegis-border bg-aegis-panel/60">
        <div className="mx-auto flex max-w-7xl items-center justify-between px-6 py-4">
          <div>
            <h1 className="text-xl font-bold">Project Aegis</h1>
            <p className="text-xs text-slate-400">AI Governance Platform — Dashboard</p>
          </div>
          <div className="flex items-center gap-4 text-xs">
            <span className={`pill ${backendUp ? "pill-ok" : "pill-bad"}`}>
              backend {backendUp ? "online" : "offline"}
            </span>
            <span className={`pill ${ws.status === "open" ? "pill-ok" : "pill-warn"}`}>
              ws: {ws.status}
            </span>
            <button className="btn-ghost" onClick={refreshAll}>
              refresh
            </button>
          </div>
        </div>
        {/* Tab navigation */}
        <nav className="mx-auto flex max-w-7xl gap-1 px-6">
          {tabs.map((t) => (
            <button
              key={t.id}
              onClick={() => setTab(t.id)}
              className={`border-b-2 px-4 py-2 text-sm font-medium transition-colors ${
                tab === t.id
                  ? "border-aegis-accent text-white"
                  : "border-transparent text-slate-400 hover:text-slate-200"
              }`}
            >
              {t.label}
            </button>
          ))}
        </nav>
      </header>

      <main className="mx-auto max-w-7xl space-y-4 px-6 py-6">
        {tab === "overview" && (
          <>
            <div className="grid grid-cols-1 gap-4 md:grid-cols-4">
              <Metric label="Total Workloads" value={total} />
              <Metric label="Governed" value={governed} accent="text-emerald-300" />
              <Metric
                label="Policy Violations"
                value={summary?.policy_violations ?? 0}
                accent="text-red-300"
              />
              <Metric label="Compliance Score" value={score} accent={scoreColor(score)} />
            </div>

            <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
              <div className="lg:col-span-2">
                <GovernanceScore
                  score={score}
                  governed={governed}
                  total={total}
                  trend={summary?.score_trend ?? []}
                />
              </div>
              <PolicyViolations violations={summary?.recent_violations ?? []} />
            </div>

            <WorkloadList
              workloads={workloads}
              loading={loadingWorkloads}
              filter={workloadFilter}
              onFilter={setWorkloadFilter}
            />

            <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
              <AuditLog refreshKey={refreshKey} />
              <PolicyEditor refreshKey={refreshKey} onChanged={refreshAll} />
            </div>
          </>
        )}

        {tab === "approvals" && (
          <div className="mx-auto max-w-3xl">
            <Approvals refreshKey={refreshKey} />
          </div>
        )}

        {tab === "reports" && (
          <div className="mx-auto max-w-3xl">
            <Reports />
          </div>
        )}

        {tab === "settings" && (
          <div className="mx-auto max-w-3xl">
            <Settings />
          </div>
        )}

        <footer className="pt-2 text-center text-xs text-slate-600">
          Project Aegis · Week 4 dashboard ·{" "}
          <a
            className="underline hover:text-slate-400"
            href="/docs"
            target="_blank"
            rel="noreferrer"
          >
            API docs
          </a>
          {" · "}
          <a
            className="underline hover:text-slate-400"
            href="/metrics"
            target="_blank"
            rel="noreferrer"
          >
            metrics
          </a>
        </footer>
      </main>
    </div>
  );
}

function Metric({
  label,
  value,
  accent,
}: {
  label: string;
  value: number;
  accent?: string;
}) {
  return (
    <div className="panel">
      <div className="text-xs uppercase tracking-wide text-slate-400">{label}</div>
      <div className={`mt-1 text-3xl font-bold ${accent ?? "text-white"}`}>{value}</div>
    </div>
  );
}

function scoreColor(score: number): string {
  if (score >= 80) return "text-emerald-300";
  if (score >= 50) return "text-amber-300";
  return "text-red-300";
}
