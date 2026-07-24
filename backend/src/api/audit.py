# Copyright (c) 2026 Project Aegis.
# SPDX-License-Identifier: Apache-2.0

"""Audit log endpoints (Week 3: tamper-evident HMAC hash-chain).

Routes:
    POST /api/audit/log      record an enforcement/audit event (server signs)
    GET  /api/audit/log      list audit events (backward-compat, newest first)
    GET  /api/audit/logs     list events + optional chain verification + filtering

The server computes the HMAC hash-chain (``previous_hash`` + ``hmac_hash``) on
every POST, so agents only submit auditable fields and never need the secret.
``GET /api/audit/logs?chain_verify=true`` walks the whole chain and reports
whether it is intact, annotating each row with its per-row verification status.
"""

from __future__ import annotations

import logging

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from src.alerting import alert_manager
from src.audit.chain import append_to_chain, verify_chain
from src.database import get_db
from src.models import MLBOM, AuditLog, Policy
from src.schemas import (
    AuditChainStatus,
    AuditLogIn,
    AuditLogOut,
    AuditLogsResponse,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/audit", tags=["audit"])


def _to_out(row: AuditLog, chain_valid: bool | None = None) -> AuditLogOut:
    out = AuditLogOut.model_validate(row)
    if chain_valid is not None:
        out.chain_valid = chain_valid
    return out


def _create_audit_row(db: Session, payload: AuditLogIn) -> AuditLog:
    """Validate FKs, build + chain-sign an AuditLog row, commit, and return it."""
    if payload.mlbom_id is not None and db.get(MLBOM, payload.mlbom_id) is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"MLBOM id={payload.mlbom_id} does not exist.",
        )
    if payload.policy_id is not None and db.get(Policy, payload.policy_id) is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Policy id={payload.policy_id} does not exist.",
        )

    record = AuditLog(
        mlbom_id=payload.mlbom_id,
        policy_id=payload.policy_id,
        action=payload.action,
        model_name=payload.model_name,
        action_type=payload.action_type,
        agent_id=payload.agent_id,
        tool_name=payload.tool_name,
        input_summary=payload.input_summary,
        decision_reason=payload.decision_reason,
        details=payload.details,
    )
    # Sign the row against the chain before committing.
    append_to_chain(db, record)
    db.add(record)
    db.commit()
    db.refresh(record)
    logger.info(
        "AuditLog id=%s action=%s model=%s agent=%s policy_id=%s hmac=%s",
        record.id,
        record.action,
        record.model_name,
        record.agent_id,
        record.policy_id,
        (record.hmac_hash or "")[:12] + "…",
    )
    return record


# --------------------------------------------------------------------------- #
# POST /api/audit/log
# --------------------------------------------------------------------------- #
@router.post("/log", response_model=AuditLogOut, status_code=status.HTTP_201_CREATED)
def post_audit_log(
    payload: AuditLogIn,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
) -> AuditLogOut:
    """Record an audit event and append it to the HMAC hash-chain.

    When the action is ``block`` a policy-violation alert is dispatched
    (best-effort, in a background task) to the configured Slack/Email channels.
    """
    record = _create_audit_row(db, payload)

    if record.action == "block":
        policy_name: str | None = None
        if record.policy_id is not None:
            pol = db.get(Policy, record.policy_id)
            policy_name = pol.name if pol else None
        background_tasks.add_task(
            alert_manager.alert_policy_violation,
            agent_id=record.agent_id,
            model_name=record.model_name,
            tool_name=record.tool_name,
            policy_name=policy_name,
            reason=record.decision_reason,
        )

    return _to_out(record)


# --------------------------------------------------------------------------- #
# GET /api/audit/log (backward-compatible singular list)
# --------------------------------------------------------------------------- #
@router.get("/log", response_model=list[AuditLogOut])
def get_audit_log(
    limit: int = Query(100, ge=1, le=1000),
    model_name: str | None = Query(None, description="Filter by model name"),
    db: Session = Depends(get_db),
) -> list[AuditLogOut]:
    """List audit events, newest first (backward-compatible)."""
    stmt = select(AuditLog).order_by(AuditLog.timestamp.desc()).limit(limit)
    if model_name:
        stmt = stmt.where(AuditLog.model_name == model_name)
    rows: list[AuditLog] = list(db.scalars(stmt).all())
    return [_to_out(r) for r in rows]


# --------------------------------------------------------------------------- #
# GET /api/audit/logs (plural, Week 3)
# --------------------------------------------------------------------------- #
def _filter_violation(rows: list[AuditLog]) -> list[AuditLog]:
    """A 'violation' is any blocked (or masked) enforcement event."""
    return [r for r in rows if r.action in {"block", "mask"}]


def _per_row_chain_status(rows: list[AuditLog], db: Session) -> dict[int, bool]:
    """Return ``{audit_id: valid}`` for each row using the global verification.

    The chain is verified globally once (O(n)); a row is marked invalid if it
    is the broken row or any row at/after it in id order (since a break
    cascades forward). For simplicity and correctness, we mark the broken row
    and everything after it as invalid.
    """
    verification = verify_chain(db)
    status_map: dict[int, bool] = {}
    if verification.valid:
        for r in rows:
            status_map[r.id] = True
        return status_map

    broken_at = verification.broken_at
    for r in rows:
        # Everything from the broken row onward is suspect.
        status_map[r.id] = (broken_at is None) or (r.id < broken_at)
    return status_map


@router.get("/logs", response_model=AuditLogsResponse)
def get_audit_logs(
    limit: int = Query(100, ge=1, le=1000),
    offset: int = Query(0, ge=0),
    model_name: str | None = Query(None, description="Filter by model name"),
    agent_id: str | None = Query(None, description="Filter by agent id"),
    action: str | None = Query(None, description="Filter by action (block/allow/mask)"),
    filter: str | None = Query(None, description="'violation' returns only block/mask events"),
    chain_verify: bool = Query(False, description="Verify the HMAC hash-chain"),
    db: Session = Depends(get_db),
) -> AuditLogsResponse:
    """List audit events with optional filtering and chain verification."""
    stmt = select(AuditLog).order_by(AuditLog.id.asc())
    if model_name:
        stmt = stmt.where(AuditLog.model_name == model_name)
    if agent_id:
        stmt = stmt.where(AuditLog.agent_id == agent_id)
    if action:
        stmt = stmt.where(AuditLog.action == action)

    all_rows: list[AuditLog] = list(db.scalars(stmt).all())
    if filter == "violation":
        all_rows = _filter_violation(all_rows)

    paged = all_rows[offset : offset + limit]

    chain_status: AuditChainStatus | None = None
    per_row: dict[int, bool] = {}
    if chain_verify:
        verification = verify_chain(db)
        chain_status = AuditChainStatus(
            valid=verification.valid,
            total=verification.total,
            broken_at=verification.broken_at,
            first_id=verification.first_id,
            last_id=verification.last_id,
        )
        per_row = _per_row_chain_status(all_rows, db)

    logs = [_to_out(r, per_row.get(r.id)) for r in paged]
    return AuditLogsResponse(logs=logs, chain=chain_status)
