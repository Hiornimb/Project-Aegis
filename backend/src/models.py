"""SQLAlchemy ORM models for Project Aegis.

Models:
    MLBOM            — an ingested Machine Learning Bill of Materials document.
    Policy           — a governance policy rule (block / allow / mask).
    ScanResult       — the outcome of an OpenA2A review against an MLBOM.
    AuditLog         — a tamper-evident audit event for an enforced decision.
    ApprovalRequest  — a Human-in-the-Loop approval for a critical action.

A dialect-aware JSON column type is used so the same models work against
PostgreSQL in production (rendered as ``JSONB``) and SQLite in tests
(rendered as ``JSON`` / ``TEXT``). The Alembic migrations explicitly use
``postgresql.JSONB`` so the production schema is unaffected.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any, List, Optional

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    String,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.database import Base

# Dialect-aware JSON type: JSONB on PostgreSQL, plain JSON elsewhere (SQLite).
JSONType = JSON().with_variant(JSONB(), "postgresql")


class MLBOM(Base):
    __tablename__ = "mlbom"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    cluster_name: Mapped[str] = mapped_column(String(255), index=True, nullable=False)
    workload_name: Mapped[str] = mapped_column(String(512), index=True, nullable=False)
    model_name: Mapped[Optional[str]] = mapped_column(String(255), index=True, nullable=True)
    framework: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    bom_json: Mapped[Any] = mapped_column(JSONType, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    scans: Mapped[List["ScanResult"]] = relationship(
        back_populates="mlbom", cascade="all, delete-orphan", order_by="ScanResult.scanned_at.desc()"
    )
    audit_events: Mapped[List["AuditLog"]] = relationship(
        back_populates="mlbom", cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:  # pragma: no cover - debug helper
        return (
            f"<MLBOM id={self.id} cluster={self.cluster_name} "
            f"workload={self.workload_name} model={self.model_name}>"
        )


class Policy(Base):
    __tablename__ = "policy"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    description: Mapped[Optional[str]] = mapped_column(String(2048), nullable=True)
    # One of: "block", "allow", "mask"
    action: Mapped[str] = mapped_column(String(32), nullable=False, default="block")
    # List of model names this policy applies to. An empty list or ["*"] acts
    # as a wildcard (matches every model).
    model_names: Mapped[List[str]] = mapped_column(JSONType, nullable=False, default=list)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    audit_events: Mapped[List["AuditLog"]] = relationship(back_populates="policy")

    def __repr__(self) -> str:  # pragma: no cover - debug helper
        return f"<Policy id={self.id} name={self.name} action={self.action}>"


class ScanResult(Base):
    __tablename__ = "scan_result"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    mlbom_id: Mapped[int] = mapped_column(
        ForeignKey("mlbom.id", ondelete="CASCADE"), index=True, nullable=False
    )
    governance_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    issues: Mapped[Any] = mapped_column(JSONType, nullable=False, default=list)
    # Fix suggestions returned by `opena2a review`. Added in Week 2 migration.
    recommendations: Mapped[Any] = mapped_column(JSONType, nullable=False, default=list)
    # True when the opena2a CLI was unavailable and a mocked result was stored.
    mocked: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    scanned_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    mlbom: Mapped["MLBOM"] = relationship(back_populates="scans")

    def __repr__(self) -> str:  # pragma: no cover - debug helper
        return (
            f"<ScanResult id={self.id} mlbom_id={self.mlbom_id} "
            f"score={self.governance_score} mocked={self.mocked}>"
        )


class AuditLog(Base):
    """A tamper-evident audit event emitted whenever a policy decision is enforced.

    Written by the ``POST /api/audit/log`` endpoint (used by the demo agent)
    and by any internal enforcement path that needs a durable record.

    Tamper-evidence (Week 3)
    -----------------------
    Each row stores a ``previous_hash`` (the ``hmac_hash`` of the immediately
    preceding row, ordered by ``id``) and its own ``hmac_hash`` computed as
    ``HMAC-SHA256(secret, previous_hash || canonical(entry_data))``. Modifying
    any field of a stored row (or reordering/deleting a row) breaks the chain,
    which ``GET /api/audit/logs?chain_verify=true`` detects. The secret lives
    in ``AEGIS_AUDIT_HMAC_SECRET`` (see :mod:`src.config`) and never leaves the
    backend.
    """

    __tablename__ = "audit_log"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    mlbom_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("mlbom.id", ondelete="SET NULL"), index=True, nullable=True
    )
    policy_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("policy.id", ondelete="SET NULL"), index=True, nullable=True
    )
    # Enforcement action that was applied: "block" | "allow" | "mask"
    action: Mapped[str] = mapped_column(String(32), nullable=False)
    # The model the decision applied to (free-form, e.g. "vLLM", "llama3").
    model_name: Mapped[Optional[str]] = mapped_column(String(255), index=True, nullable=True)
    # The operation type being audited (e.g. "inference", "training", "lookup").
    action_type: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    # --- Week 3: agent + tool context ------------------------------------ #
    agent_id: Mapped[Optional[str]] = mapped_column(String(255), index=True, nullable=True)
    tool_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    # Short, deterministic summary of the tool input (truncated for storage).
    input_summary: Mapped[Optional[str]] = mapped_column(String(1024), nullable=True)
    # Human-readable reason returned by the policy engine for this decision.
    decision_reason: Mapped[Optional[str]] = mapped_column(String(2048), nullable=True)
    # --- Week 3: HMAC hash-chain ----------------------------------------- #
    # HMAC-SHA256(secret, previous_hash || canonical_entry_data), hex-encoded.
    hmac_hash: Mapped[Optional[str]] = mapped_column(String(128), index=True, nullable=True)
    # hmac_hash of the preceding row (genesis "0"*64 for the first row).
    previous_hash: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False, index=True
    )
    # Arbitrary structured context (tool name, agent id, raw decision, ...).
    details: Mapped[Any] = mapped_column(JSONType, nullable=False, default=dict)

    mlbom: Mapped[Optional["MLBOM"]] = relationship(back_populates="audit_events")
    policy: Mapped[Optional["Policy"]] = relationship(back_populates="audit_events")

    def __repr__(self) -> str:  # pragma: no cover - debug helper
        return (
            f"<AuditLog id={self.id} action={self.action} "
            f"model={self.model_name} agent={self.agent_id} policy_id={self.policy_id}>"
        )


class ApprovalRequest(Base):
    """A Human-in-the-Loop (HITL) approval request for critical actions.

    Critical operations (e.g. ``model_delete``, ``prod_deploy``) create a row
    here in ``pending`` state; the operation may only proceed once an admin
    transitions it to ``approved``. This implements the Week 4 HITL workflow.
    """

    __tablename__ = "approval_request"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    # The kind of critical action requiring approval.
    request_type: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    # The resource the request targets (e.g. MLBOM id, workload name).
    resource_id: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    # Free-form description of the requested action + justification.
    reason: Mapped[Optional[str]] = mapped_column(String(2048), nullable=True)
    # Who requested it (API-key identity / agent id).
    requested_by: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    # "pending" | "approved" | "rejected"
    status: Mapped[str] = mapped_column(String(32), index=True, nullable=False, default="pending")
    # Who approved/rejected it.
    approved_by: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    approval_reason: Mapped[Optional[str]] = mapped_column(String(2048), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False, index=True
    )
    approved_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    # Structured context (payload snapshot, risk metadata, ...).
    details: Mapped[Any] = mapped_column(JSONType, nullable=False, default=dict)

    def __repr__(self) -> str:  # pragma: no cover - debug helper
        return (
            f"<ApprovalRequest id={self.id} type={self.request_type} "
            f"status={self.status} resource={self.resource_id}>"
        )
