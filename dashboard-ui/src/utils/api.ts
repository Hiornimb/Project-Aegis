// Copyright (c) 2026 Project Aegis.
// SPDX-License-Identifier: Apache-2.0

/**
 * Project Aegis — dashboard API client + shared types.
 *
 * All requests use same-origin relative paths (empty baseURL). This works for
 * every deploy mode:
 *   - `vite dev`    : the dev proxy (vite.config.ts) forwards /api + /ws to :8000
 *   - docker-compose: nginx proxies /api + /ws to the backend container
 *   - single-container (Render): FastAPI serves the API + the built bundle on
 *     one origin, so relative paths resolve to the same host.
 *
 * Set VITE_BACKEND_URL only if you must target a different origin (e.g. a
 * separate backend service). It then becomes the axios baseURL.
 */
import axios from "axios";

const BASE_URL: string = (import.meta.env.VITE_BACKEND_URL as string | undefined) || "";

export const http = axios.create({
  baseURL: BASE_URL,
  // Give the backend a moment for background scans / report generation.
  timeout: 30_000,
  headers: { "Content-Type": "application/json" },
});

// Attach an admin API key from localStorage when present so the HITL
// approve/reject + policy management endpoints work with auth enabled.
// When auth is disabled (the demo default) no key is required.
http.interceptors.request.use((config) => {
  const key = (() => {
    try {
      return localStorage.getItem("aegis_admin_api_key");
    } catch {
      return null;
    }
  })();
  if (key) {
    config.headers = config.headers ?? {};
    config.headers["X-AEGIS-API-Key"] = key;
  }
  return config;
});

// --------------------------------------------------------------------------- //
// Shared types (mirror the backend Pydantic schemas in src/schemas.py)
// --------------------------------------------------------------------------- //
export type PolicyAction = "block" | "allow" | "mask";

export interface Policy {
  id: number;
  name: string;
  description: string | null;
  action: PolicyAction;
  model_names: string[];
  is_active: boolean;
  created_at: string;
}

export interface ScoreTrendPoint {
  date: string; // ISO date YYYY-MM-DD
  score: number | null;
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

export type WorkloadStatus = "governed" | "pending" | "violation";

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
  status: WorkloadStatus;
  violation_count: number;
}

export interface DashboardWorkloadsResponse {
  workloads: DashboardWorkload[];
  total: number;
  limit: number;
  offset: number;
}

export interface AuditLogRow {
  id: number;
  mlbom_id: number | null;
  policy_id: number | null;
  action: PolicyAction;
  model_name: string | null;
  action_type: string | null;
  agent_id: string | null;
  tool_name: string | null;
  input_summary: string | null;
  decision_reason: string | null;
  hmac_hash: string | null;
  previous_hash: string | null;
  timestamp: string;
  details: Record<string, unknown>;
  chain_valid: boolean | null;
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

export type ApprovalRequestType =
  | "model_delete"
  | "prod_deploy"
  | "policy_change"
  | "data_export";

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

export interface PolicySyncMessage {
  type: "policy_update" | "hello" | "heartbeat";
  event?: "create" | "update" | "delete";
  policy_id?: number | null;
  agent_id?: string | null;
  message?: string | null;
  timestamp?: string;
}

// --------------------------------------------------------------------------- //
// API surface
// --------------------------------------------------------------------------- //
export const Api = {
  // --- Dashboard ---------------------------------------------------------- //
  async dashboard(): Promise<DashboardSummary> {
    const { data } = await http.get<DashboardSummary>("/api/dashboard");
    return data;
  },

  async workloads(
    status: string = "all",
    limit: number = 100,
    offset: number = 0,
  ): Promise<DashboardWorkloadsResponse> {
    const { data } = await http.get<DashboardWorkloadsResponse>(
      "/api/dashboard/workloads",
      { params: { status, limit, offset } },
    );
    return data;
  },

  // --- Policies ----------------------------------------------------------- //
  async policies(onlyActive: boolean = false): Promise<Policy[]> {
    const { data } = await http.get<Policy[]>("/api/policies", {
      params: { only_active: onlyActive },
    });
    return data;
  },

  async createPolicy(
    payload: Partial<Policy> & { name: string; action: PolicyAction },
  ): Promise<Policy> {
    const { data } = await http.post<Policy>("/api/policies", payload);
    return data;
  },

  async updatePolicy(
    id: number,
    payload: Partial<Policy>,
  ): Promise<Policy> {
    const { data } = await http.put<Policy>(`/api/policies/${id}`, payload);
    return data;
  },

  async deletePolicy(id: number): Promise<void> {
    await http.delete(`/api/policies/${id}`);
  },

  // --- Audit log ---------------------------------------------------------- //
  async auditLogs(params: {
    chain_verify?: boolean;
    filter?: string;
    limit?: number;
    offset?: number;
    model_name?: string;
    agent_id?: string;
    action?: string;
  }): Promise<AuditLogsResponse> {
    const { data } = await http.get<AuditLogsResponse>("/api/audit/logs", {
      params,
    });
    return data;
  },

  // --- HITL approvals ----------------------------------------------------- //
  approvals: {
    async pending(): Promise<ApprovalRequest[]> {
      const { data } = await http.get<ApprovalRequest[]>(
        "/api/approvals/pending",
      );
      return data;
    },
    async request(
      payload: Pick<ApprovalRequest, "request_type"> &
        Partial<Pick<ApprovalRequest, "resource_id" | "reason" | "details">>,
    ): Promise<ApprovalRequest> {
      const { data } = await http.post<ApprovalRequest>(
        "/api/approvals/request",
        payload,
      );
      return data;
    },
    async approve(id: number, reason?: string): Promise<ApprovalRequest> {
      const { data } = await http.post<ApprovalRequest>(
        `/api/approvals/${id}/approve`,
        { reason: reason ?? null },
      );
      return data;
    },
    async reject(id: number, reason?: string): Promise<ApprovalRequest> {
      const { data } = await http.post<ApprovalRequest>(
        `/api/approvals/${id}/reject`,
        { reason: reason ?? null },
      );
      return data;
    },
  },

  // --- OPA / Rego --------------------------------------------------------- //
  opa: {
    async status(): Promise<OpaStatus> {
      const { data } = await http.get<OpaStatus>("/api/policies/opa-status");
      return data;
    },
    async sync(): Promise<OpaStatus> {
      const { data } = await http.post<OpaStatus>("/api/policies/opa-sync");
      return data;
    },
    async evaluate(payload: {
      model_name?: string;
      framework?: string;
      workload_name?: string;
      cluster_name?: string;
      container_image?: string;
      has_governance_policy?: boolean;
      gpu_spike?: boolean;
      has_unauthorized_oauth_token?: boolean;
    }): Promise<OpaEvaluateResponse> {
      const { data } = await http.post<OpaEvaluateResponse>(
        "/api/policies/opa-evaluate",
        payload,
      );
      return data;
    },
  },

  // --- Compliance reports (downloaded as blobs by the Reports component) -- //
  reports: {
    url(format: "pdf" | "html"): string {
      return `${BASE_URL}/api/reports/compliance?format=${format}`;
    },
  },
};
