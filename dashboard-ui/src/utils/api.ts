/**
 * Backend API client + shared types for the Aegis dashboard.
 *
 * Uses a relative `/api` base so the Vite dev proxy (or a reverse proxy in
 * production) routes requests to the backend, avoiding CORS entirely.
 */
import axios from "axios";

export const api = axios.create({
  baseURL: "/api",
  timeout: 15000,
  headers: { Accept: "application/json" },
});

// --------------------------------------------------------------------------- //
// Types (mirror backend Pydantic schemas)
// --------------------------------------------------------------------------- //
export type PolicyAction = "block" | "allow" | "mask";

export interface Policy {
  id: number;
  name: string;
  description?: string | null;
  action: PolicyAction;
  model_names: string[];
  is_active: boolean;
  created_at: string;
}

export interface RecentScan {
  scan_id: number;
  mlbom_id: number;
  workload_name: string;
  model_name: string | null;
  governance_score: number | null;
  issues_count: number;
  mocked: boolean;
  scanned_at: string;
}

export interface TopIssue {
  code: string;
  severity: string;
  count: number;
}

export interface RecentViolation {
  audit_id: number;
  action: PolicyAction;
  model_name: string | null;
  agent_id: string | null;
  tool_name: string | null;
  policy_name: string | null;
  decision_reason: string | null;
  timestamp: string;
}

export interface ScoreTrendPoint {
  date: string;
  score: number | null;
}

export interface DashboardSummary {
  total_workloads: number;
  governed_workloads: number;
  compliance_score: number;
  policy_violations: number;
  recent_scans: RecentScan[];
  top_issues: TopIssue[];
  recent_violations: RecentViolation[];
  score_trend: ScoreTrendPoint[];
  top_issue_types: TopIssue[];
}

export interface DashboardWorkload {
  id: number;
  cluster_name: string;
  workload_name: string;
  model_name: string | null;
  framework: string | null;
  created_at: string;
  governed: boolean;
  latest_score: number | null;
  latest_scan_at: string | null;
  policy_action: PolicyAction;
  status: "governed" | "pending" | "violation";
  violation_count: number;
}

export interface WorkloadsResponse {
  workloads: DashboardWorkload[];
  total: number;
  limit: number;
  offset: number;
}

export interface AuditLogRow {
  id: number;
  action: PolicyAction;
  model_name: string | null;
  agent_id: string | null;
  tool_name: string | null;
  input_summary: string | null;
  decision_reason: string | null;
  hmac_hash: string | null;
  previous_hash: string | null;
  timestamp: string;
  details: Record<string, unknown>;
  chain_valid?: boolean | null;
}

export interface AuditChainStatus {
  valid: boolean;
  total: number;
  broken_at: number | null;
  first_id: number | null;
  last_id: number | null;
}

export interface AuditLogsResponse {
  logs: AuditLogRow[];
  chain: AuditChainStatus | null;
}

export interface PolicySyncMessage {
  type: "policy_update" | "hello" | "heartbeat";
  event?: "create" | "update" | "delete";
  policy_id?: number | null;
  message?: string | null;
  timestamp?: string;
}

// --------------------------------------------------------------------------- //
// Week 4 types: approvals, OPA, reports
// --------------------------------------------------------------------------- //
export type ApprovalRequestType = "model_delete" | "prod_deploy" | "policy_change" | "data_export";
export type ApprovalStatus = "pending" | "approved" | "rejected";

export interface ApprovalRequest {
  id: number;
  request_type: ApprovalRequestType;
  resource_id: string | null;
  reason: string | null;
  requested_by: string | null;
  status: ApprovalStatus;
  approved_by: string | null;
  approval_reason: string | null;
  created_at: string;
  approved_at: string | null;
  details: Record<string, unknown>;
}

export interface OpaStatus {
  enabled: boolean;
  backend: string;
  policy_path: string;
  policy_version: string;
  last_sync: string | null;
  last_error: string | null;
  rules_loaded: number;
}

export interface OpaEvaluateResponse {
  action: PolicyAction;
  reason: string;
  backend: string;
  signals: Record<string, unknown>;
}

// --------------------------------------------------------------------------- //
// API calls
// --------------------------------------------------------------------------- //
export const Api = {
  dashboard: () => api.get<DashboardSummary>("/dashboard").then((r) => r.data),
  scoreTrend: (days = 30) =>
    api.get<{ days: number; points: ScoreTrendPoint[] }>(`/dashboard/score-trend`, {
      params: { days },
    }).then((r) => r.data),
  workloads: (status = "all", limit = 100, offset = 0) =>
    api
      .get<WorkloadsResponse>("/dashboard/workloads", { params: { status, limit, offset } })
      .then((r) => r.data),
  policies: (only_active = false) =>
    api.get<Policy[]>("/policies", { params: { only_active } }).then((r) => r.data),
  createPolicy: (p: {
    name: string;
    description?: string;
    action: PolicyAction;
    model_names: string[];
    is_active: boolean;
  }) => api.post<Policy>("/policies", p).then((r) => r.data),
  updatePolicy: (id: number, p: Partial<Policy>) =>
    api.put<Policy>(`/policies/${id}`, p).then((r) => r.data),
  deletePolicy: (id: number) => api.delete(`/policies/${id}`),
  auditLogs: (params: { filter?: string; chain_verify?: boolean; limit?: number } = {}) =>
    api
      .get<AuditLogsResponse>("/audit/logs", { params })
      .then((r) => r.data),
  // Week 4
  approvals: {
    pending: () =>
      api.get<ApprovalRequest[]>("/approvals/pending").then((r) => r.data),
    request: (p: { request_type: ApprovalRequestType; resource_id?: string; reason?: string }) =>
      api.post<ApprovalRequest>("/approvals/request", p).then((r) => r.data),
    approve: (id: number, reason?: string) =>
      api.post<ApprovalRequest>(`/approvals/${id}/approve`, { reason }).then((r) => r.data),
    reject: (id: number, reason?: string) =>
      api.post<ApprovalRequest>(`/approvals/${id}/reject`, { reason }).then((r) => r.data),
  },
  opa: {
    status: () => api.get<OpaStatus>("/policies/opa-status").then((r) => r.data),
    sync: () => api.post<OpaStatus>("/policies/opa-sync").then((r) => r.data),
    evaluate: (p: Record<string, unknown>) =>
      api.post<OpaEvaluateResponse>("/policies/opa-evaluate", p).then((r) => r.data),
  },
  reports: {
    url: (format: "pdf" | "html") => `/api/reports/compliance?format=${format}`,
  },
};

/** Resolve the WebSocket URL relative to the current page origin. */
export function wsPolicySyncUrl(agentId: string): string {
  const proto = window.location.protocol === "https:" ? "wss:" : "ws:";
  return `${proto}//${window.location.host}/ws/policy-sync?agent_id=${encodeURIComponent(agentId)}`;
}
