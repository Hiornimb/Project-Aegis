// Copyright (c) 2026 Project Aegis.
// SPDX-License-Identifier: Apache-2.0

/**
 * PolicyEditor — create / edit / delete governance policies.
 */
import { useEffect, useState } from "react";
import { Api, Policy, PolicyAction } from "../utils/api";

const EMPTY = {
  name: "",
  description: "",
  action: "block" as PolicyAction,
  model_names: "",
  is_active: true,
};

export function PolicyEditor({ refreshKey, onChanged }: { refreshKey: number; onChanged: () => void }) {
  const [policies, setPolicies] = useState<Policy[]>([]);
  const [form, setForm] = useState({ ...EMPTY });
  const [editingId, setEditingId] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    Api.policies(false)
      .then(setPolicies)
      .catch(() => setPolicies([]));
  }, [refreshKey]);

  const reset = () => {
    setForm({ ...EMPTY });
    setEditingId(null);
    setError(null);
  };

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setBusy(true);
    const model_names = form.model_names
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean);
    try {
      if (editingId === null) {
        await Api.createPolicy({
          name: form.name,
          description: form.description || undefined,
          action: form.action,
          model_names,
          is_active: form.is_active,
        });
      } else {
        await Api.updatePolicy(editingId, {
          description: form.description || undefined,
          action: form.action,
          model_names,
          is_active: form.is_active,
        });
      }
      reset();
      onChanged();
    } catch (err: any) {
      setError(err?.response?.data?.detail ?? String(err));
    } finally {
      setBusy(false);
    }
  };

  const edit = (p: Policy) => {
    setEditingId(p.id);
    setForm({
      name: p.name,
      description: p.description ?? "",
      action: p.action,
      model_names: p.model_names.join(", "),
      is_active: p.is_active,
    });
    setError(null);
  };

  const remove = async (id: number) => {
    if (!confirm("Delete this policy?")) return;
    setBusy(true);
    try {
      await Api.deletePolicy(id);
      if (editingId === id) reset();
      onChanged();
    } catch (err: any) {
      setError(err?.response?.data?.detail ?? String(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="panel">
      <h2 className="mb-3 text-lg font-semibold">
        {editingId === null ? "Create Policy" : `Edit Policy #${editingId}`}
      </h2>
      <form onSubmit={submit} className="space-y-3">
        <div>
          <label className="mb-1 block text-xs text-slate-400">Name</label>
          <input
            className="input"
            value={form.name}
            disabled={editingId !== null}
            onChange={(e) => setForm({ ...form, name: e.target.value })}
            placeholder="block-unauthorized-models"
            required
          />
        </div>
        <div>
          <label className="mb-1 block text-xs text-slate-400">Description</label>
          <input
            className="input"
            value={form.description}
            onChange={(e) => setForm({ ...form, description: e.target.value })}
            placeholder="What this policy enforces"
          />
        </div>
        <div className="grid grid-cols-2 gap-3">
          <div>
            <label className="mb-1 block text-xs text-slate-400">Action</label>
            <select
              className="input"
              value={form.action}
              onChange={(e) => setForm({ ...form, action: e.target.value as PolicyAction })}
            >
              <option value="block">block</option>
              <option value="allow">allow</option>
              <option value="mask">mask</option>
            </select>
          </div>
          <div>
            <label className="mb-1 block text-xs text-slate-400">Active</label>
            <select
              className="input"
              value={form.is_active ? "true" : "false"}
              onChange={(e) => setForm({ ...form, is_active: e.target.value === "true" })}
            >
              <option value="true">active</option>
              <option value="false">inactive</option>
            </select>
          </div>
        </div>
        <div>
          <label className="mb-1 block text-xs text-slate-400">
            Model names (comma-separated, `*` = wildcard)
          </label>
          <input
            className="input"
            value={form.model_names}
            onChange={(e) => setForm({ ...form, model_names: e.target.value })}
            placeholder="vLLM, Triton"
          />
        </div>
        {error && <div className="rounded bg-red-500/10 p-2 text-xs text-red-300">{error}</div>}
        <div className="flex gap-2">
          <button type="submit" className="btn" disabled={busy}>
            {editingId === null ? "Create" : "Update"}
          </button>
          {editingId !== null && (
            <button type="button" className="btn-ghost" onClick={reset} disabled={busy}>
              Cancel
            </button>
          )}
        </div>
      </form>

      <div className="mt-5">
        <h3 className="mb-2 text-sm font-semibold text-slate-300">Existing Policies</h3>
        <ul className="space-y-1">
          {policies.map((p) => (
            <li
              key={p.id}
              className="flex items-center justify-between rounded border border-aegis-border/50 bg-aegis-bg/30 px-2 py-1.5 text-sm"
            >
              <div className="min-w-0">
                <span className="font-medium">{p.name}</span>{" "}
                <span
                  className={
                    p.action === "block"
                      ? "text-red-300"
                      : p.action === "mask"
                      ? "text-amber-300"
                      : "text-emerald-300"
                  }
                >
                  {p.action}
                </span>{" "}
                <span className="font-mono text-xs text-slate-400">
                  [{p.model_names.join(", ") || "*"}]
                </span>{" "}
                {!p.is_active && <span className="text-xs text-slate-500">(inactive)</span>}
              </div>
              <div className="flex gap-1">
                <button className="btn-ghost px-2 py-1 text-xs" onClick={() => edit(p)}>
                  edit
                </button>
                <button
                  className="btn-ghost px-2 py-1 text-xs text-red-300"
                  onClick={() => remove(p.id)}
                  disabled={busy}
                >
                  delete
                </button>
              </div>
            </li>
          ))}
          {policies.length === 0 && (
            <li className="py-2 text-center text-xs text-slate-500">No policies yet.</li>
          )}
        </ul>
      </div>
    </div>
  );
}
