// Copyright (c) 2026 Project Aegis.
// SPDX-License-Identifier: Apache-2.0

/**
 * Reports — download compliance reports (PDF / HTML) for EU AI Act + NIST AI RMF.
 */
import { useState } from "react";
import { Api } from "../utils/api";

export function Reports() {
  const [busy, setBusy] = useState<"pdf" | "html" | null>(null);
  const [error, setError] = useState<string | null>(null);

  const download = async (format: "pdf" | "html") => {
    setBusy(format);
    setError(null);
    try {
      // Fetch as a blob so we can trigger a browser download with the right
      // filename and content-type.
      const resp = await fetch(Api.reports.url(format), { headers: { Accept: "*/*" } });
      if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
      const blob = await resp.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `aegis-compliance-report.${format}`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
    } catch (err) {
      setError(String(err));
    } finally {
      setBusy(null);
    }
  };

  return (
    <div className="panel">
      <h2 className="mb-2 text-lg font-semibold">Compliance Reports</h2>
      <p className="mb-4 text-sm text-slate-400">
        Generate downloadable reports mapping the current governance posture to
        the EU AI Act checklist and the NIST AI RMF (Govern / Map / Measure / Manage).
      </p>
      <div className="flex gap-3">
        <button className="btn" onClick={() => download("pdf")} disabled={busy !== null}>
          {busy === "pdf" ? "Generating…" : "Download PDF"}
        </button>
        <button className="btn-ghost" onClick={() => download("html")} disabled={busy !== null}>
          {busy === "html" ? "Generating…" : "Download HTML"}
        </button>
      </div>
      {error && <div className="mt-3 rounded bg-red-500/10 p-2 text-xs text-red-300">{error}</div>}
      <div className="mt-4 space-y-1 text-xs text-slate-500">
        <div>• Executive summary (workloads, governed, score, violations)</div>
        <div>• EU AI Act articles 9, 10, 12, 14, 15, 52 (status: pass/partial/fail)</div>
        <div>• NIST AI RMF function map (GOVERN, MAP, MEASURE, MANAGE)</div>
        <div>• Discovered workloads + recent policy violations</div>
      </div>
    </div>
  );
}
