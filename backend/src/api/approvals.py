# Copyright (c) 2026 Project Aegis.
# SPDX-License-Identifier: Apache-2.0

"""Human-in-the-Loop (HITL) approval workflow (Week 4).

Routes:
    POST /api/approvals/request        create an approval request (any user)
    GET  /api/approvals/pending        list pending approvals (any user)
    GET  /api/approvals/{id}           fetch one approval request
    POST /api/approvals/{id}/approve   approve (admin only)
    POST /api/approvals/{id}/reject    reject  (admin only)

Critical actions (``model_delete``, ``prod_deploy``) are expected to create a
request here and block until an admin transitions it to ``approved``. The
endpoint itself does not perform the gated action — callers check the status
before proceeding, so the workflow composes with any operation.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from src.api.auth import Principal, current_principal, require_admin
from src.database import get_db
from src.models import ApprovalRequest
from src.monitoring import metrics
from src.schemas import (
    ApprovalDecisionIn,
    ApprovalRequestIn,
    ApprovalRequestOut,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/approvals", tags=["approvals"])


def _to_out(row: ApprovalRequest) -> ApprovalRequestOut:
    return ApprovalRequestOut.model_validate(row)


@router.post("/request", response_model=ApprovalRequestOut, status_code=status.HTTP_201_CREATED)
def create_request(
    payload: ApprovalRequestIn,
    principal: Principal = Depends(current_principal),
    db: Session = Depends(get_db),
) -> ApprovalRequestOut:
    """Create a new HITL approval request."""
    record = ApprovalRequest(
        request_type=payload.request_type,
        resource_id=payload.resource_id,
        reason=payload.reason,
        requested_by=principal.identity,
        status="pending",
        details=payload.details,
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    metrics.approvals_total.labels(status="pending").inc()
    logger.info(
        "ApprovalRequest id=%s type=%s resource=%s requested_by=%s",
        record.id,
        record.request_type,
        record.resource_id,
        principal.identity,
    )
    return _to_out(record)


@router.get("/pending", response_model=list[ApprovalRequestOut])
def list_pending(
    limit: int = Query(100, ge=1, le=1000),
    db: Session = Depends(get_db),
) -> list[ApprovalRequestOut]:
    """List pending approval requests, oldest first."""
    rows = list(
        db.scalars(
            select(ApprovalRequest)
            .where(ApprovalRequest.status == "pending")
            .order_by(ApprovalRequest.created_at.asc())
            .limit(limit)
        ).all()
    )
    return [_to_out(r) for r in rows]


@router.get("/{request_id}", response_model=ApprovalRequestOut)
def get_request(
    request_id: int,
    db: Session = Depends(get_db),
) -> ApprovalRequestOut:
    row = db.get(ApprovalRequest, request_id)
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"ApprovalRequest id={request_id} not found",
        )
    return _to_out(row)


def _transition(
    request_id: int,
    new_status: str,
    principal: Principal,
    reason: str | None,
    db: Session,
) -> ApprovalRequest:
    row = db.get(ApprovalRequest, request_id)
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"ApprovalRequest id={request_id} not found",
        )
    if row.status != "pending":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"ApprovalRequest id={request_id} is already {row.status}.",
        )
    row.status = new_status
    row.approved_by = principal.identity
    row.approval_reason = reason
    row.approved_at = datetime.now(UTC)
    db.commit()
    db.refresh(row)
    metrics.approvals_total.labels(status=new_status).inc()
    logger.info(
        "ApprovalRequest id=%s -> %s by=%s reason=%s",
        request_id,
        new_status,
        principal.identity,
        reason,
    )
    return row


@router.post("/{request_id}/approve", response_model=ApprovalRequestOut)
def approve(
    request_id: int,
    payload: ApprovalDecisionIn,
    principal: Principal = Depends(require_admin),
    db: Session = Depends(get_db),
) -> ApprovalRequestOut:
    """Approve a pending request. Requires admin privileges."""
    return _to_out(_transition(request_id, "approved", principal, payload.reason, db))


@router.post("/{request_id}/reject", response_model=ApprovalRequestOut)
def reject(
    request_id: int,
    payload: ApprovalDecisionIn,
    principal: Principal = Depends(require_admin),
    db: Session = Depends(get_db),
) -> ApprovalRequestOut:
    """Reject a pending request. Requires admin privileges."""
    return _to_out(_transition(request_id, "rejected", principal, payload.reason, db))
