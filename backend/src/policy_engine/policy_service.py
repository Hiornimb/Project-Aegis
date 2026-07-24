# Copyright (c) 2026 Project Aegis.
# SPDX-License-Identifier: Apache-2.0

"""CRUD + evaluation service for governance policies.

This module is the canonical home for policy operations. The legacy
``evaluator.py`` re-exports these helpers for backward compatibility.

Policy semantics
----------------
* ``action`` is one of ``"block"``, ``"allow"``, ``"mask"``.
* ``model_names`` is a JSON list of model names. An empty list ``[]`` or the
  wildcard ``["*"]`` matches every model.
* ``is_active`` gates whether a policy participates in evaluation.
* No two *active* policies may have *conflicting* actions for an overlapping
  model set. A conflict is raised by :class:`PolicyConflictError` on create /
  update.
* Evaluation precedence: a policy that names the model explicitly always wins
  over a wildcard policy. Among equally specific rules, action precedence is
  ``block`` > ``mask`` > ``allow``.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from src.models import Policy

logger = logging.getLogger(__name__)

# Wildcard token that means "matches every model".
WILDCARD = "*"

# Action precedence (higher wins among equally specific rules).
_ACTION_PRECEDENCE = {"block": 3, "mask": 2, "allow": 1}

# Severities that count as policy violations on the dashboard.
VIOLATION_SEVERITIES = {"error", "critical", "high"}


# --------------------------------------------------------------------------- #
# Errors
# --------------------------------------------------------------------------- #
class PolicyConflictError(ValueError):
    """Raised when a new/updated active policy conflicts with an existing one."""


class PolicyNotFoundError(LookupError):
    """Raised when a policy id does not exist."""


# --------------------------------------------------------------------------- #
# Decision dataclass
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class PolicyDecision:
    """Outcome of evaluating a model against the active policy set."""

    action: str  # "allow" | "block" | "mask"
    policy_id: int | None
    policy_name: str | None
    model_name: str | None
    reason: str


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #
def _is_wildcard(names: list[str] | None) -> bool:
    """True when ``names`` is empty or contains the ``*`` wildcard."""
    if not names:
        return True
    return WILDCARD in names


def _matches_model(policy: Policy, model_name: str | None) -> bool:
    names = policy.model_names or []
    if _is_wildcard(names):
        return True
    if model_name is None:
        return False
    return model_name in names


def _sets_intersect(a: list[str] | None, b: list[str] | None) -> bool:
    """True when the two model-name sets overlap (wildcards intersect all)."""
    a, b = a or [], b or []
    if _is_wildcard(a) or _is_wildcard(b):
        return True
    return bool(set(a) & set(b))


def _specificity(policy: Policy, model_name: str | None) -> int:
    """2 = policy names the model explicitly, 1 = wildcard, 0 = no match."""
    if not _matches_model(policy, model_name):
        return 0
    return 1 if _is_wildcard(policy.model_names) else 2


def _validate_no_conflict(db: Session, policy: Policy, exclude_id: int | None = None) -> None:
    """Ensure no other *active* policy with a *different* action overlaps.

    Two active policies conflict when their ``model_names`` sets intersect and
    their ``action`` values differ. Same-action overlap is allowed (e.g. two
    allow-lists for different models).
    """
    stmt = select(Policy).where(
        Policy.is_active.is_(True),
        Policy.action != policy.action,
    )
    if exclude_id is not None:
        stmt = stmt.where(Policy.id != exclude_id)
    others: list[Policy] = list(db.scalars(stmt).all())

    for other in others:
        if _sets_intersect(policy.model_names, other.model_names):
            raise PolicyConflictError(
                f"Active policy '{other.name}' (action={other.action}) already covers an "
                f"overlapping model set; refusing to {policy.action!r} policy "
                f"'{policy.name}' for the same model(s)."
            )


# --------------------------------------------------------------------------- #
# CRUD
# --------------------------------------------------------------------------- #
def create_policy(
    db: Session,
    *,
    name: str,
    description: str | None = None,
    action: str = "block",
    model_names: list[str] | None = None,
    is_active: bool = True,
) -> Policy:
    """Create and persist a new policy.

    Raises:
        PolicyConflictError: if an active policy with a conflicting action
            already covers an overlapping model set.
        IntegrityError: if a policy with the same name already exists.
    """
    model_names = list(model_names or [])
    policy = Policy(
        name=name,
        description=description,
        action=action,
        model_names=model_names,
        is_active=is_active,
    )
    if is_active:
        _validate_no_conflict(db, policy)

    db.add(policy)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise
    db.refresh(policy)
    logger.info(
        "Created policy id=%s name=%s action=%s models=%s",
        policy.id,
        policy.name,
        policy.action,
        policy.model_names,
    )
    return policy


def get_policy(db: Session, policy_id: int) -> Policy:
    """Return a policy by id or raise :class:`PolicyNotFoundError`."""
    policy = db.get(Policy, policy_id)
    if policy is None:
        raise PolicyNotFoundError(f"Policy id={policy_id} not found")
    return policy


def list_policies(db: Session, active_only: bool = False) -> list[Policy]:
    """List policies ordered by id, optionally filtering to active only."""
    stmt = select(Policy).order_by(Policy.id.asc())
    if active_only:
        stmt = stmt.where(Policy.is_active.is_(True))
    return list(db.scalars(stmt).all())


def update_policy(db: Session, policy_id: int, **kwargs: Any) -> Policy:
    """Update mutable fields of a policy.

    Only provided (non-None, except ``description``) fields are changed. When
    ``action``, ``model_names``, or ``is_active`` change and the policy is
    active, conflict validation is re-run.

    Raises:
        PolicyNotFoundError: if the id does not exist.
        PolicyConflictError: if the update would create a conflict.
        IntegrityError: if ``name`` is changed to a duplicate.
    """
    policy = get_policy(db, policy_id)

    affects_conflict = False
    for key, value in kwargs.items():
        if not hasattr(policy, key):
            continue
        # `description` is the only field where None is a meaningful value.
        if value is None and key != "description":
            continue
        if key == "model_names" and value is not None:
            value = list(value)
        setattr(policy, key, value)
        if key in {"action", "model_names", "is_active"}:
            affects_conflict = True

    if policy.is_active and affects_conflict:
        _validate_no_conflict(db, policy, exclude_id=policy.id)

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise
    db.refresh(policy)
    logger.info("Updated policy id=%s name=%s", policy.id, policy.name)
    return policy


def delete_policy(db: Session, policy_id: int) -> None:
    """Delete a policy by id."""
    policy = get_policy(db, policy_id)
    db.delete(policy)
    db.commit()
    logger.info("Deleted policy id=%s name=%s", policy_id, policy.name)


# --------------------------------------------------------------------------- #
# Evaluation
# --------------------------------------------------------------------------- #
def evaluate_policy(
    db: Session,
    model_name: str | None,
    action_type: str | None = None,
) -> PolicyDecision | None:
    """Evaluate a model against all active policies.

    Args:
        db: SQLAlchemy session.
        model_name: The model to evaluate (e.g. "vLLM", "llama3").
        action_type: The operation being audited (e.g. "inference"). Stored
            on the decision for audit logging; the current policy schema does
            not scope by operation type, so matching is on ``model_name`` only.

    Returns:
        A :class:`PolicyDecision` for the best-matching policy, or ``None``
        when no active policy matches (the caller should treat this as
        "allow" by default).
    """
    stmt = select(Policy).where(Policy.is_active.is_(True)).order_by(Policy.id.asc())
    policies: list[Policy] = list(db.scalars(stmt).all())

    best: Policy | None = None
    best_spec = 0
    best_rank = 0

    for policy in policies:
        spec = _specificity(policy, model_name)
        if spec == 0:
            continue
        rank = _ACTION_PRECEDENCE.get(policy.action, 0)
        if spec > best_spec or (spec == best_spec and rank > best_rank):
            best = policy
            best_spec = spec
            best_rank = rank

    if best is None:
        return None

    return PolicyDecision(
        action=best.action,
        policy_id=best.id,
        policy_name=best.name,
        model_name=model_name,
        reason=(
            f"Matched policy '{best.name}' (action={best.action}"
            + (f", action_type={action_type}" if action_type else "")
            + ")."
        ),
    )
