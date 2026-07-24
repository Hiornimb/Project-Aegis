# Copyright (c) 2026 Project Aegis.
# SPDX-License-Identifier: Apache-2.0

"""Policy management endpoints.

Routes:
    GET    /api/policies                 list policies (optional ?only_active=true)
    POST   /api/policies                 create a policy
    GET    /api/policies/{policy_id}     fetch a policy
    PUT    /api/policies/{policy_id}     update a policy
    DELETE /api/policies/{policy_id}     delete a policy
    GET    /api/policies/evaluate        effective action for a model/operation

Every create / update / delete broadcasts a ``policy_update`` message over the
``/ws/policy-sync`` WebSocket so connected agents re-fetch the policy set in
real time. The broadcast is fire-and-forget via the WS manager's
``broadcast_sync`` (safe to call from these sync, threadpool handlers).
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from src.database import get_db
from src.policy_engine.policy_service import (
    PolicyConflictError,
    PolicyNotFoundError,
    create_policy,
    delete_policy,
    evaluate_policy,
    get_policy,
    list_policies,
    update_policy,
)
from src.schemas import (
    OpaEvaluateRequest,
    OpaEvaluateResponse,
    OpaStatusOut,
    PolicyEvaluateResponse,
    PolicyIn,
    PolicyOut,
    PolicyUpdate,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/policies", tags=["policies"])


def _broadcast_policy_change(request: Request, event: str, policy_id: int | None) -> None:
    """Fire-and-forget WebSocket broadcast of a policy change.

    The WS manager lives on ``app.state.policy_manager`` (set in
    ``main.lifespan``). When absent (e.g. during unit tests that don't run the
    lifespan) this is a no-op.
    """
    manager = getattr(request.app.state, "policy_manager", None)
    if manager is None:
        return
    message = {
        "type": "policy_update",
        "event": event,
        "policy_id": policy_id,
        "timestamp": datetime.now(UTC).isoformat(),
        "message": f"Policy {event} (id={policy_id}); agents should re-fetch policies.",
    }
    try:
        manager.broadcast_sync(message)
    except Exception:  # pragma: no cover - defensive; never fail the request
        logger.exception("Policy-sync broadcast failed for event=%s policy_id=%s", event, policy_id)


# --------------------------------------------------------------------------- #
# List + create
# --------------------------------------------------------------------------- #
@router.get("", response_model=list[PolicyOut])
def get_policies(
    only_active: bool = Query(False, description="Filter to active policies only"),
    db: Session = Depends(get_db),
) -> list[PolicyOut]:
    """List all (or only active) governance policies."""
    policies = list_policies(db, active_only=only_active)
    return [PolicyOut.model_validate(p) for p in policies]


@router.post("", response_model=PolicyOut, status_code=status.HTTP_201_CREATED)
def post_policy(
    payload: PolicyIn,
    request: Request,
    db: Session = Depends(get_db),
) -> PolicyOut:
    """Create a new governance policy.

    Returns 409 when a policy with the same name exists, or when an active
    policy with a conflicting action already covers an overlapping model set.
    Broadcasts a ``policy_update`` (event=create) to connected agents.
    """
    try:
        policy = create_policy(
            db,
            name=payload.name,
            description=payload.description,
            action=payload.action,
            model_names=payload.model_names,
            is_active=payload.is_active,
        )
    except PolicyConflictError as exc:
        db.rollback()
        logger.warning("Policy creation rejected (conflict): %s", exc)
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except IntegrityError as exc:
        db.rollback()
        logger.warning("Policy creation failed (duplicate name=%s): %s", payload.name, exc)
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"A policy named '{payload.name}' already exists.",
        ) from exc
    _broadcast_policy_change(request, "create", policy.id)
    return PolicyOut.model_validate(policy)


# --------------------------------------------------------------------------- #
# Evaluate (declared before the {policy_id} routes so the path doesn't shadow it)
# --------------------------------------------------------------------------- #
@router.get("/evaluate", response_model=PolicyEvaluateResponse)
def evaluate(
    model_name: str = Query(..., description="Model to evaluate, e.g. 'vLLM'"),
    action: str = Query("inference", description="Operation type being audited"),
    db: Session = Depends(get_db),
) -> PolicyEvaluateResponse:
    """Return the effective policy action for a (model_name, action) pair.

    When no active policy matches, the effective action is ``allow``
    (fail-open). Otherwise the best-matching policy's action is returned.
    """
    decision = evaluate_policy(db, model_name=model_name, action_type=action)
    if decision is None:
        return PolicyEvaluateResponse(
            model_name=model_name,
            action_type=action,
            action="allow",
            policy_id=None,
            policy_name=None,
            reason="No active policy matched this model; defaulting to allow.",
        )
    return PolicyEvaluateResponse(
        model_name=decision.model_name,
        action_type=action,
        action=decision.action,  # type: ignore[arg-type]
        policy_id=decision.policy_id,
        policy_name=decision.policy_name,
        reason=decision.reason,
    )


# --------------------------------------------------------------------------- #
# OPA / Rego status + evaluation (Week 4 — before {policy_id} to avoid shadow)
# --------------------------------------------------------------------------- #
@router.get("/opa-status", response_model=OpaStatusOut)
def opa_status() -> OpaStatusOut:
    """Show the current OPA/Rego policy version and sync status."""
    from src.policy_engine import opa_evaluator

    s = opa_evaluator.get_status()
    return OpaStatusOut(
        enabled=s.enabled,
        backend=s.backend,
        policy_path=s.policy_path,
        policy_version=s.policy_version,
        last_sync=s.last_sync,
        last_error=s.last_error,
        rules_loaded=s.rules_loaded,
    )


@router.post("/opa-evaluate", response_model=OpaEvaluateResponse)
def opa_evaluate(payload: OpaEvaluateRequest) -> OpaEvaluateResponse:
    """Evaluate an ad-hoc workload context against the loaded Rego policies."""
    from src.policy_engine import opa_evaluator

    input_obj = opa_evaluator.build_input(
        model_name=payload.model_name,
        framework=payload.framework,
        workload_name=payload.workload_name,
        cluster_name=payload.cluster_name,
        container_image=payload.container_image,
        has_governance_policy=payload.has_governance_policy,
        gpu_spike=payload.gpu_spike,
        has_unauthorized_oauth_token=payload.has_unauthorized_oauth_token,
    )
    decision = opa_evaluator.evaluate(input_obj)
    return OpaEvaluateResponse(
        action=decision.action,  # type: ignore[arg-type]
        reason=decision.reason,
        backend=decision.backend,
        signals=decision.signals,
    )


@router.post("/opa-sync", response_model=OpaStatusOut)
def opa_sync() -> OpaStatusOut:
    """Trigger a manual re-load of the Rego policy bundle from Git."""
    from src.monitoring import metrics
    from src.policy_engine import opa_evaluator

    s = opa_evaluator.load_policies()
    metrics.opa_policy_version.set(int(s.policy_version, 16) % (2**31) if s.policy_version else 0)
    return OpaStatusOut(
        enabled=s.enabled,
        backend=s.backend,
        policy_path=s.policy_path,
        policy_version=s.policy_version,
        last_sync=s.last_sync,
        last_error=s.last_error,
        rules_loaded=s.rules_loaded,
    )


# --------------------------------------------------------------------------- #
# Single-resource CRUD
# --------------------------------------------------------------------------- #
@router.get("/{policy_id}", response_model=PolicyOut)
def get_one(policy_id: int, db: Session = Depends(get_db)) -> PolicyOut:
    try:
        policy = get_policy(db, policy_id)
    except PolicyNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return PolicyOut.model_validate(policy)


@router.put("/{policy_id}", response_model=PolicyOut)
def update_one(
    policy_id: int,
    payload: PolicyUpdate,
    request: Request,
    db: Session = Depends(get_db),
) -> PolicyOut:
    """Update mutable fields of a policy.

    Only provided fields are changed. Returns 404 if the policy does not exist,
    409 on name conflict or action conflict with overlapping active policies.
    Broadcasts a ``policy_update`` (event=update) to connected agents.
    """
    # Pydantic v2: exclude None so unset fields are not treated as "clear".
    updates = payload.model_dump(exclude_unset=True)
    try:
        policy = update_policy(db, policy_id, **updates)
    except PolicyNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except PolicyConflictError as exc:
        db.rollback()
        logger.warning("Policy update rejected (conflict): %s", exc)
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A policy with that name already exists.",
        ) from exc
    _broadcast_policy_change(request, "update", policy.id)
    return PolicyOut.model_validate(policy)


@router.delete("/{policy_id}", status_code=status.HTTP_204_NO_CONTENT, response_model=None)
def delete_one(
    policy_id: int,
    request: Request,
    db: Session = Depends(get_db),
) -> None:
    try:
        delete_policy(db, policy_id)
    except PolicyNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    _broadcast_policy_change(request, "delete", policy_id)
