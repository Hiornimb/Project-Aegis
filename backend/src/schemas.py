"""Pydantic schemas used by the API layer.

Kept separate from ORM models so the API contract is decoupled from the
database schema.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field


# ---------------------------------------------------------------------------
# MLBOM
# ---------------------------------------------------------------------------
class MLBOMIn(BaseModel):
    """Inbound ML-BOM payload received from k8s-aibom."""

    cluster_name: str = Field(..., description="Source cluster name")
    workload_name: str = Field(..., description="workload, e.g. 'default/llama-server'")
    model_name: Optional[str] = Field(None, description="Model identifier")
    framework: Optional[str] = Field(None, description="Inference framework (vllm, torch, ...)")
    bom: dict[str, Any] = Field(
        default_factory=dict, description="Raw ML-BOM document (SPDX/CycloneDX-like JSON)"
    )


class MLBOMOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    cluster_name: str
    workload_name: str
    model_name: Optional[str]
    framework: Optional[str]
    bom_json: dict[str, Any]
    created_at: datetime


# ---------------------------------------------------------------------------
# Policy
# ---------------------------------------------------------------------------
PolicyAction = Literal["block", "allow", "mask"]


class PolicyIn(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    description: Optional[str] = Field(None, max_length=2048)
    action: PolicyAction = "block"
    model_names: List[str] = Field(default_factory=list)
    is_active: bool = True


class PolicyUpdate(BaseModel):
    """All-optional payload for PATCH/PUT updates."""

    name: Optional[str] = Field(None, min_length=1, max_length=255)
    description: Optional[str] = Field(None, max_length=2048)
    action: Optional[PolicyAction] = None
    model_names: Optional[List[str]] = None
    is_active: Optional[bool] = None


class PolicyOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    description: Optional[str]
    action: PolicyAction
    model_names: List[str]
    is_active: bool
    created_at: datetime


class PolicyEvaluateResponse(BaseModel):
    """Effective policy decision for a (model_name, action_type) pair."""

    model_name: Optional[str]
    action_type: Optional[str] = None
    action: PolicyAction
    policy_id: Optional[int] = None
    policy_name: Optional[str] = None
    reason: str


# ---------------------------------------------------------------------------
# ScanResult
# ---------------------------------------------------------------------------
class ScanResultOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    mlbom_id: int
    governance_score: Optional[float]
    issues: List[Any]
    recommendations: List[Any] = Field(default_factory=list)
    mocked: bool = False
    scanned_at: datetime


class ScanTriggerResponse(BaseModel):
    mlbom_id: int
    scan_id: int
    governance_score: Optional[float]
    issues: List[Any]
    recommendations: List[Any] = Field(default_factory=list)
    mocked: bool = Field(
        False, description="True when opena2a was unavailable and a mock result was stored"
    )
    message: Optional[str] = Field(
        None, description="Informational message (e.g. install instructions when mocked)"
    )


# ---------------------------------------------------------------------------
# AuditLog
# ---------------------------------------------------------------------------
class AuditLogIn(BaseModel):
    """Inbound audit event from a governed agent / enforcement path.

    The server computes the HMAC hash-chain (``previous_hash`` / ``hmac_hash``)
    so agents never need the secret — they only submit the auditable fields.
    """

    mlbom_id: Optional[int] = None
    policy_id: Optional[int] = None
    action: PolicyAction
    model_name: Optional[str] = Field(None, max_length=255)
    action_type: Optional[str] = Field(None, max_length=64)
    agent_id: Optional[str] = Field(None, max_length=255, description="Governing agent identifier")
    tool_name: Optional[str] = Field(None, max_length=255)
    input_summary: Optional[str] = Field(None, max_length=1024, description="Short tool-input digest")
    decision_reason: Optional[str] = Field(None, max_length=2048)
    details: dict[str, Any] = Field(default_factory=dict)


class AuditLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    mlbom_id: Optional[int]
    policy_id: Optional[int]
    action: PolicyAction
    model_name: Optional[str]
    action_type: Optional[str]
    agent_id: Optional[str] = None
    tool_name: Optional[str] = None
    input_summary: Optional[str] = None
    decision_reason: Optional[str] = None
    hmac_hash: Optional[str] = None
    previous_hash: Optional[str] = None
    timestamp: datetime
    details: dict[str, Any]
    # Only populated by the chain-verification endpoint.
    chain_valid: Optional[bool] = None


class AuditChainStatus(BaseModel):
    """Result of ``GET /api/audit/logs?chain_verify=true``."""

    valid: bool
    total: int
    broken_at: Optional[int] = None
    first_id: Optional[int] = None
    last_id: Optional[int] = None


class AuditLogsResponse(BaseModel):
    """Envelope returned by the plural ``GET /api/audit/logs`` endpoint."""

    logs: List[AuditLogOut]
    chain: Optional[AuditChainStatus] = None


# ---------------------------------------------------------------------------
# Dashboard
# ---------------------------------------------------------------------------
class RecentScan(BaseModel):
    scan_id: int
    mlbom_id: int
    workload_name: str
    model_name: Optional[str]
    governance_score: Optional[float]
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
    model_name: Optional[str] = None
    agent_id: Optional[str] = None
    tool_name: Optional[str] = None
    policy_name: Optional[str] = None
    decision_reason: Optional[str] = None
    timestamp: datetime


class ScoreTrendPoint(BaseModel):
    date: str  # ISO date (YYYY-MM-DD)
    score: Optional[float]


class ScoreTrend(BaseModel):
    days: int
    points: List[ScoreTrendPoint]


class DashboardSummary(BaseModel):
    """Aggregated governance view returned by ``GET /api/dashboard``.

    Week 2 fields are retained for backward compatibility; Week 3 adds
    ``recent_violations``, ``score_trend``, and ``top_issue_types``.
    """

    total_workloads: int
    governed_workloads: int
    compliance_score: int
    policy_violations: int
    recent_scans: List[RecentScan]
    top_issues: List[TopIssue]
    # --- Week 3 additions ------------------------------------------------ #
    recent_violations: List[RecentViolation] = Field(default_factory=list)
    score_trend: List[ScoreTrendPoint] = Field(default_factory=list)
    top_issue_types: List[TopIssue] = Field(default_factory=list)


class DashboardTimelinePoint(BaseModel):
    date: str  # ISO date (YYYY-MM-DD)
    scans: int
    avg_score: Optional[float]


class DashboardWorkload(BaseModel):
    id: int
    cluster_name: str
    workload_name: str
    model_name: Optional[str]
    framework: Optional[str]
    created_at: datetime
    governed: bool
    latest_score: Optional[float]
    latest_scan_at: Optional[datetime]
    policy_action: PolicyAction
    # Week 3: enriched governance status for filtering/visualization.
    status: Literal["governed", "pending", "violation"] = "pending"
    violation_count: int = 0


class DashboardWorkloadsResponse(BaseModel):
    """Paginated workloads list returned by ``GET /api/dashboard/workloads``."""

    workloads: List[DashboardWorkload]
    total: int
    limit: int
    offset: int


class DashboardTimeline(BaseModel):
    days: int
    points: List[DashboardTimelinePoint]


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
    event: Optional[Literal["create", "update", "delete"]] = None
    policy_id: Optional[int] = None
    agent_id: Optional[str] = None
    message: Optional[str] = None
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


# ---------------------------------------------------------------------------
# Week 4: HITL ApprovalRequest
# ---------------------------------------------------------------------------
ApprovalRequestType = Literal["model_delete", "prod_deploy", "policy_change", "data_export"]
ApprovalStatus = Literal["pending", "approved", "rejected"]


class ApprovalRequestIn(BaseModel):
    request_type: ApprovalRequestType
    resource_id: Optional[str] = Field(None, max_length=512)
    reason: Optional[str] = Field(None, max_length=2048)
    details: dict[str, Any] = Field(default_factory=dict)


class ApprovalDecisionIn(BaseModel):
    """Body for approve/reject endpoints."""

    reason: Optional[str] = Field(None, max_length=2048)


class ApprovalRequestOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    request_type: ApprovalRequestType
    resource_id: Optional[str]
    reason: Optional[str]
    requested_by: Optional[str]
    status: ApprovalStatus
    approved_by: Optional[str]
    approval_reason: Optional[str]
    created_at: datetime
    approved_at: Optional[datetime]
    details: dict[str, Any]


# ---------------------------------------------------------------------------
# Week 4: OPA / GitOps status
# ---------------------------------------------------------------------------
class OpaStatusOut(BaseModel):
    enabled: bool
    backend: str
    policy_path: str
    policy_version: str
    last_sync: Optional[str] = None
    last_error: Optional[str] = None
    rules_loaded: int = 0


class OpaEvaluateRequest(BaseModel):
    """Ad-hoc OPA evaluation request (used by the Settings page + tests)."""

    model_name: Optional[str] = None
    framework: Optional[str] = None
    workload_name: Optional[str] = None
    cluster_name: Optional[str] = None
    container_image: Optional[str] = None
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
