// Copyright (c) 2026 Project Aegis.
// SPDX-License-Identifier: Apache-2.0

/**
 * Settings — OPA/Rego policy sync status + manual re-sync + ad-hoc evaluation.
 */
import { useCallback, useEffect, useState } from "react";
import { Api, OpaStatus } from "../utils/api";

export function Settings() {
  const [status, setStatus] = useState<OpaStatus | null>(null);
  const [loading, setLoading] = useState(true);
  const [syncing, setSyncing] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Ad-hoc evaluation form.
  const [model, setModel] = useState("vLLM");
  const [evalResult, setEvalResult] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      setStatus(await Api.opa.status());
    } catch {
      setStatus(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const sync = async () => {
    setSyncing(true);
    setError(null);
    try {
      setStatus(await Api.opa.sync());
    } catch (err: any) {
      setError(err?.message ?? String(err));
    } finally {
      setSyncing(false);
    }
  };

  const evaluate = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setEvalResult(null);
    try {
      const r = await Api.opa.evaluate({
        model_name: model,
        has_governance_policy: false,
      });
      setEvalResult(`${r.action.toUpperCase()} — ${r.reason} (backend: ${r.backend})`);
    } catch (err: any) {
      setError(err?.message ?? String(err));
    }
  };

  return (
    <div className="panel">
      <h2 className="mb-3 text-lg font-semibold">Settings — OPA Policy Sync</h2>

      {loading ? (
        <div className="py-4 text-center text-sm text-slate-500">Loading…</div>
      ) : status ? (
        <div className="space-y-3">
          <div className="grid grid-cols-2 gap-3 text-sm">
            <Field label="Status" value={status.enabled ? "enabled" : "disabled"} />
            <Field label="Backend" value={status.backend} />
            <Field label="Policy path" value={status.policy_path} mono />
            <Field label="Version" value={status.policy_version} mono />
            <Field label="Rules loaded" value={String(status.rules_loaded)} />
            <Field label="Last sync" value={status.last_sync ? new Date(status.last_sync).toLocaleString() : "never"} />
          </div>
          {status.last_error && (
            <div className="rounded bg-red-500/10 p-2 text-xs text-red-300">{status.last_error}</div>
          )}
          <button className="btn" onClick={sync} disabled={syncing}>
            {syncing ? "Syncing…" : "Re-sync from Git"}
          </button>
        </div>
      ) : (
        <div className="py-4 text-center text-sm text-slate-500">OPA status unavailable.</div>
      )}

      <hr className="my-4 border-aegis-border" />

      <h3 className="mb-2 text-sm font-semibold text-slate-300">Ad-hoc OPA Evaluation</h3>
      <form onSubmit={evaluate} className="flex gap-2">
        <input
          className="input"
          value={model}
          onChange={(e) => setModel(e.target.value)}
          placeholder="Model name (e.g. vLLM)"
        />
        <button type="submit" className="btn">Evaluate</button>
      </form>
      {evalResult && (
        <div className="mt-2 rounded bg-aegis-bg/60 p-2 text-sm text-slate-300">{evalResult}</div>
      )}
      {error && <div className="mt-2 rounded bg-red-500/10 p-2 text-xs text-red-300">{error}</div>}
    </div>
  );
}

function Field({ label, value, mono }: { label: string; value: string; mono?: boolean }) {
  return (
    <div>
      <div className="text-xs text-slate-500">{label}</div>
      <div className={mono ? "font-mono text-slate-200" : "text-slate-200"}>{value}</div>
    </div>
  );
}
