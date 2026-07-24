// Copyright (c) 2026 Project Aegis.
// SPDX-License-Identifier: Apache-2.0

/**
 * GovernanceScore — overall compliance score card + trend chart (Recharts).
 */
import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { ScoreTrendPoint } from "../utils/api";

export function GovernanceScore({
  score,
  governed,
  total,
  trend,
}: {
  score: number;
  governed: number;
  total: number;
  trend: ScoreTrendPoint[];
}) {
  const color = score >= 80 ? "text-emerald-300" : score >= 50 ? "text-amber-300" : "text-red-300";
  const ring =
    score >= 80 ? "stroke-emerald-400" : score >= 50 ? "stroke-amber-400" : "stroke-red-400";

  const data = trend.map((p) => ({ date: p.date.slice(5), score: p.score }));

  return (
    <div className="panel">
      <h2 className="mb-3 text-lg font-semibold">Governance Score</h2>
      <div className="flex items-center gap-6">
        <div className="relative h-28 w-28">
          <svg className="h-28 w-28 -rotate-90" viewBox="0 0 100 100">
            <circle cx="50" cy="50" r="42" className="stroke-aegis-border" strokeWidth="10" fill="none" />
            <circle
              cx="50"
              cy="50"
              r="42"
              className={ring}
              strokeWidth="10"
              fill="none"
              strokeLinecap="round"
              strokeDasharray={`${(score / 100) * 264} 264`}
            />
          </svg>
          <div className={`absolute inset-0 flex items-center justify-center text-3xl font-bold ${color}`}>
            {score}
          </div>
        </div>
        <div className="text-sm text-slate-300">
          <div className="mb-1">
            <span className="text-2xl font-semibold text-white">{governed}</span>
            <span className="text-slate-500"> / {total} governed</span>
          </div>
          <div className="text-slate-400">compliance across discovered workloads</div>
        </div>
      </div>

      <div className="mt-4 h-32">
        <ResponsiveContainer width="100%" height="100%">
          <AreaChart data={data} margin={{ top: 5, right: 5, bottom: 0, left: -20 }}>
            <defs>
              <linearGradient id="scoreGrad" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor="#3b82f6" stopOpacity={0.5} />
                <stop offset="100%" stopColor="#3b82f6" stopOpacity={0} />
              </linearGradient>
            </defs>
            <CartesianGrid stroke="#243049" strokeDasharray="3 3" vertical={false} />
            <XAxis dataKey="date" stroke="#64748b" fontSize={11} tickLine={false} />
            <YAxis domain={[0, 100]} stroke="#64748b" fontSize={11} tickLine={false} />
            <Tooltip
              contentStyle={{
                background: "#0b1020",
                border: "1px solid #243049",
                borderRadius: 8,
                fontSize: 12,
              }}
              labelStyle={{ color: "#94a3b8" }}
            />
            <Area
              type="monotone"
              dataKey="score"
              stroke="#3b82f6"
              strokeWidth={2}
              fill="url(#scoreGrad)"
              connectNulls
            />
          </AreaChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}
