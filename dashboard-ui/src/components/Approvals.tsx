// Copyright (c) 2026 Project Aegis.
// SPDX-License-Identifier: Apache-2.0

/**
 * Approvals — HITL approval workflow (request / approve / reject).
 *
 * Lists pending approval requests and lets an admin approve or reject them.
 * Auth is handled by the backend (X-AEGIS-API-Key header); when auth is
 * disabled (dev), approve/reject work without a key.
 */
import { useCallback, useEffect, useState } from "react";
import { Api, ApprovalRequest, ApprovalRequestType } from "../utils/api";

const TYPE_LABELS: Record<ApprovalRequestType, string> = {
  model_delete: "Model Deletion",
  prod_deploy: "Production Deployment",
  policy_change: "Policy Change",
  data_export: "Data Export",
};

export function Approvals({ refreshKey }: { refreshKey: number }) {
  const [pending, setPending] = useState<ApprovalRequest[]>([]);
  const [loading, setLoading] = useState(true);
  const [showForm, setShowForm] = useState(false);
  const [busy, setBusy] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);

  // New-request form state.
  const [form, setForm] = useState({
    request_type: "prod_deploy" as ApprovalRequestType,
    resource_id: "",
    reason: "",
  });

  const load = useCallback(async () => {
    setLoading(true);
    try {
      setPending(await Api.approvals.pending());
    } catch {
      setPending([]);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load, refreshKey]);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    try {
      await Api.approvals.request({
        request_type: form.request_type,
        resource_id: form.resource_id || undefined,
        reason: form.reason || undefined,
      });
      setForm({ request_type: "prod_deploy", resource_id: "", reason: "" });
      setShowForm(false);
      load();
    } catch (err: any) {
      setError(err?.response?.data?.detail ?? String(err));
    }
  };

  const decide = async (id: number, approve: boolean) => {
    setBusy(id);
    setError(null);
    try {
      if (approve) await Api.approvals.approve(id);
      else await Api.approvals.reject(id);
      load();
    } catch (err: any) {
      setError(err?.response?.data?.detail ?? String(err));
    } finally {
      setBusy(null);
    }
  };

  return (
    <div className="panel">
      <div className="mb-3 flex items-center justify-between">
        <h2 className="text-lg font-semibold">Approvals (HITL)</h2>
        <button className="btn-ghost text-xs" onClick={() => setShowForm((s) => !s)}>
          {showForm ? "cancel" : "+ new request"}
        </button>
      </div>

      {showForm && (
        <form onSubmit={submit} className="mb-4 space-y-2 rounded-lg border border-aegis-border bg-aegis-bg/40 p-3">
          <div className="grid grid-cols-2 gap-2">
            <select
              className="input"
              value={form.request_type}
              onChange={(e) => setForm({ ...form, request_type: e.target.value as ApprovalRequestType })}
            >
              <option value="prod_deploy">Production Deployment</option>
              <option value="model_delete">Model Deletion</option>
              <option value="policy_change">Policy Change</option>
              <option value="data_export">Data Export</option>
            </select>
            <input
              className="input"
              placeholder="Resource ID (e.g. MLBOM #3)"
              value={form.resource_id}
              onChange={(e) => setForm({ ...form, resource_id: e.target.value })}
            />
          </div>
          <input
            className="input"
            placeholder="Reason / justification"
            value={form.reason}
            onChange={(e) => setForm({ ...form, reason: e.target.value })}
          />
          <button type="submit" className="btn">Submit Request</button>
        </form>
      )}

      {error && <div className="mb-3 rounded bg-red-500/10 p-2 text-xs text-red-300">{error}</div>}

      {loading ? (
        <div className="py-6 text-center text-sm text-slate-500">Loading…</div>
      ) : pending.length === 0 ? (
        <div className="py-6 text-center text-sm text-slate-500">No pending approval requests.</div>
      ) : (
        <ul className="space-y-2">
          {pending.map((a) => (
            <li key={a.id} className="rounded-lg border border-aegis-border/60 bg-aegis-bg/40 p-3">
              <div className="flex items-start justify-between gap-3">
                <div className="min-w-0">
                  <div className="flex items-center gap-2">
                    <span className="pill pill-warn">{TYPE_LABELS[a.request_type] ?? a.request_type}</span>
                    <span className="text-xs text-slate-500">#{a.id}</span>
                    <span className="text-xs text-slate-500">by {a.requested_by ?? "unknown"}</span>
                  </div>
                  {a.resource_id && <div className="mt-1 text-sm">Resource: <code>{a.resource_id}</code></div>}
                  {a.reason && <div className="text-xs text-slate-400">{a.reason}</div>}
                  <div className="text-xs text-slate-500">{new Date(a.created_at).toLocaleString()}</div>
                </div>
                <div className="flex flex-shrink-0 gap-1">
                  <button
                    className="btn px-2 py-1 text-xs"
                    onClick={() => decide(a.id, true)}
                    disabled={busy === a.id}
                  >
                    approve
                  </button>
                  <button
                    className="btn-ghost px-2 py-1 text-xs text-red-300"
                    onClick={() => decide(a.id, false)}
                    disabled={busy === a.id}
                  >
                    reject
                  </button>
                </div>
              </div>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
