# Copyright (c) 2026 Project Aegis.
# SPDX-License-Identifier: Apache-2.0

"""Pydantic schemas used by the API layer.

Kept separate from ORM models so the API contract is decoupled from the
database schema.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


# ---------------------------------------------------------------------------
# MLBOM
# ---------------------------------------------------------------------------
class MLBOMIn(BaseModel):
    """Inbound ML-BOM payload received from k8s-aibom."""

    cluster_name: str = Field(..., description="Source cluster name")
    workload_name: str = Field(..., description="workload, e.g. 'default/llama-server'")
    model_name: str | None = Field(None, description="Model identifier")
    framework: str | None = Field(None, description="Inference framework (vllm, torch, ...)")
    bom: dict[str, Any] = Field(
        default_factory=dict,
        description="Raw ML-BOM document (SPDX/CycloneDX-like JSON)",
    )


class MLBOMOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    cluster_name: str
    workload_name: str
    model_name: str | None
    framework: str | None
    bom_json: dict[str, Any]
    created_at: datetime


# ---------------------------------------------------------------------------
# Policy
# ---------------------------------------------------------------------------
PolicyAction = Literal["block", "allow", "mask"]


class PolicyIn(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    description: str | None = Field(None, max_length=2048)
    action: PolicyAction = "block"
    model_names: list[str] = Field(default_factory=list)
    is_active: bool = True


class PolicyUpdate(BaseModel):
    """All-optional payload for PATCH/PUT updates."""

    name: str | None = Field(None, min_length=1, max_length=255)
    description: str | None = Field(None, max_length=2048)
    action: PolicyAction | None = None
    model_names: list[str] | None = None
    is_active: bool | None = None


class PolicyOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    description: str | None
    action: PolicyAction
    model_names: list[str]
    is_active: bool
    created_at: datetime


class PolicyEvaluateResponse(BaseModel):
    """Effective policy decision for a (model_name, action_type) pair."""

    model_name: str | None
    action_type: str | None = None
    action: PolicyAction
    policy_id: int | None = None
    policy_name: str | None = None
    reason: str


# ---------------------------------------------------------------------------
# ScanResult
# ---------------------------------------------------------------------------
class ScanResultOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    mlbom_id: int
    governance_score: float | None
    issues: list[Any]
    recommendations: list[Any] = Field(default_factory=list)
    mocked: bool = False
    scanned_at: datetime


class ScanTriggerResponse(BaseModel):
    mlbom_id: int
    scan_id: int
    governance_score: float | None
    issues: list[Any]
    recommendations: list[Any] = Field(default_factory=list)
    mocked: bool = Field(
        False,
        description="True when opena2a was unavailable and a mock result was stored",
    )
    message: str | None = Field(
        None,
        description="Informational message (e.g. install instructions when mocked)",
    )


# ---------------------------------------------------------------------------
# AuditLog
# ---------------------------------------------------------------------------
class AuditLogIn(BaseModel):
    """Inbound audit event from a governed agent / enforcement path.

    The server computes the HMAC hash-chain (``previous_hash`` / ``hmac_hash``)
    so agents never need the secret — they only submit the auditable fields.
    """

    mlbom_id: int | None = None
    policy_id: int | None = None
    action: PolicyAction
    model_name: str | None = Field(None, max_length=255)
    action_type: str | None = Field(None, max_length=64)
    agent_id: str | None = Field(None, max_length=255, description="Governing agent identifier")
    tool_name: str | None = Field(None, max_length=255)
    input_summary: str | None = Field(None, max_length=1024, description="Short tool-input digest")
    decision_reason: str | None = Field(None, max_length=2048)
    details: dict[str, Any] = Field(default_factory=dict)


class AuditLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    mlbom_id: int | None
    policy_id: int | None
    action: PolicyAction
    model_name: str | None
    action_type: str | None
    agent_id: str | None = None
    tool_name: str | None = None
    input_summary: str | None = None
    decision_reason: str | None = None
    hmac_hash: str | None = None
    previous_hash: str | None = None
    timestamp: datetime
    details: dict[str, Any]
    # Only populated by the chain-verification endpoint.
    chain_valid: bool | None = None


class AuditChainStatus(BaseModel):
    """Result of ``GET /api/audit/logs?chain_verify=true``."""

    valid: bool
    total: int
    broken_at: int | None = None
    first_id: int | None = None
    last_id: int | None = None


class AuditLogsResponse(BaseModel):
    """Envelope returned by the plural ``GET /api/audit/logs`` endpoint."""

    logs: list[AuditLogOut]
    chain: AuditChainStatus | None = None


# ---------------------------------------------------------------------------
# Dashboard
# ---------------------------------------------------------------------------
class RecentScan(BaseModel):
    scan_id: int
    mlbom_id: int
    workload_name: str
    model_name: str | None
    governance_score: float | None
    issues_count: int
    mocked: bool = False
    scanned_at: datetime


class TopIssue(BaseModel):
    code: str
    severity: str
    count: int


class RecentViolation(BaseModel):
    """A recent policy-violation audit event surfaced on the dashboard."""

    audit_id: int
    action: PolicyAction
    model_name: str | None = None
    agent_id: str | None = None
    tool_name: str | None = None
    policy_name: str | None = None
    decision_reason: str | None = None
    timestamp: datetime


class ScoreTrendPoint(BaseModel):
    date: str  # ISO date (YYYY-MM-DD)
    score: float | None


class ScoreTrend(BaseModel):
    days: int
    points: list[ScoreTrendPoint]


class DashboardSummary(BaseModel):
    """Aggregated governance view returned by ``GET /api/dashboard``.

    Week 2 fields are retained for backward compatibility; Week 3 adds
    ``recent_violations``, ``score_trend``, and ``top_issue_types``.
    """

    total_workloads: int
    governed_workloads: int
    compliance_score: int
    policy_violations: int
    recent_scans: list[RecentScan]
    top_issues: list[TopIssue]
    # --- Week 3 additions ------------------------------------------------ #
    recent_violations: list[RecentViolation] = Field(default_factory=list)
    score_trend: list[ScoreTrendPoint] = Field(default_factory=list)
    top_issue_types: list[TopIssue] = Field(default_factory=list)


class DashboardTimelinePoint(BaseModel):
    date: str  # ISO date (YYYY-MM-DD)
    scans: int
    avg_score: float | None


class DashboardWorkload(BaseModel):
    id: int
    cluster_name: str
    workload_name: str
    model_name: str | None
    framework: str | None
    created_at: datetime
    governed: bool
    latest_score: float | None
    latest_scan_at: datetime | None
    policy_action: PolicyAction
    # Week 3: enriched governance status for filtering/visualization.
    status: Literal["governed", "pending", "violation"] = "pending"
    violation_count: int = 0


class DashboardWorkloadsResponse(BaseModel):
    """Paginated workloads list returned by ``GET /api/dashboard/workloads``."""

    workloads: list[DashboardWorkload]
    total: int
    limit: int
    offset: int


class DashboardTimeline(BaseModel):
    days: int
    points: list[DashboardTimelinePoint]


# ---------------------------------------------------------------------------
# WebSocket policy-sync messages
# ---------------------------------------------------------------------------
class PolicySyncMessage(BaseModel):
    """Message broadcast over ``/ws/policy-sync`` to connected agents.

    Agents re-fetch the full policy set on receipt of a ``policy_update``
    message (rather than applying a delta) to avoid drift between the server
    and the locally cached ruleset.
    """

    type: Literal["policy_update", "hello", "heartbeat"]
    event: Literal["create", "update", "delete"] | None = None
    policy_id: int | None = None
    agent_id: str | None = None
    message: str | None = None
    timestamp: datetime = Field(default_factory=lambda: datetime.now(UTC))


# ---------------------------------------------------------------------------
# Week 4: HITL ApprovalRequest
# ---------------------------------------------------------------------------
ApprovalRequestType = Literal["model_delete", "prod_deploy", "policy_change", "data_export"]
ApprovalStatus = Literal["pending", "approved", "rejected"]


class ApprovalRequestIn(BaseModel):
    request_type: ApprovalRequestType
    resource_id: str | None = Field(None, max_length=512)
    reason: str | None = Field(None, max_length=2048)
    details: dict[str, Any] = Field(default_factory=dict)


class ApprovalDecisionIn(BaseModel):
    """Body for approve/reject endpoints."""

    reason: str | None = Field(None, max_length=2048)


class ApprovalRequestOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    request_type: ApprovalRequestType
    resource_id: str | None
    reason: str | None
    requested_by: str | None
    status: ApprovalStatus
    approved_by: str | None
    approval_reason: str | None
    created_at: datetime
    approved_at: datetime | None
    details: dict[str, Any]


# ---------------------------------------------------------------------------
# Week 4: OPA / GitOps status
# ---------------------------------------------------------------------------
class OpaStatusOut(BaseModel):
    enabled: bool
    backend: str
    policy_path: str
    policy_version: str
    last_sync: str | None = None
    last_error: str | None = None
    rules_loaded: int = 0


class OpaEvaluateRequest(BaseModel):
    """Ad-hoc OPA evaluation request (used by the Settings page + tests)."""

    model_name: str | None = None
    framework: str | None = None
    workload_name: str | None = None
    cluster_name: str | None = None
    container_image: str | None = None
    has_governance_policy: bool = False
    gpu_spike: bool = False
    has_unauthorized_oauth_token: bool = False


class OpaEvaluateResponse(BaseModel):
    action: PolicyAction
    reason: str
    backend: str
    signals: dict[str, Any] = Field(default_factory=dict)


# ---------------------------------------------------------------------------
# Week 4: Compliance report
# ---------------------------------------------------------------------------
ReportFormat = Literal["pdf", "html"]


class ComplianceReportMeta(BaseModel):
    """Metadata about a generated compliance report."""

    format: ReportFormat
    generated_at: datetime
    total_workloads: int
    governed_workloads: int
    compliance_score: int
    policy_violations: int
    framework: str  # "EU AI Act + NIST AI RMF"
