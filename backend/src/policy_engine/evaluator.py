# Copyright (c) 2026 Project Aegis.
# SPDX-License-Identifier: Apache-2.0

"""Policy evaluation logic for Project Aegis.

The canonical CRUD + evaluation logic lives in :mod:`src.policy_engine.policy_service`.
This module keeps the MLBOM-oriented evaluation entrypoint and re-exports the
service helpers so existing imports (`from src.policy_engine.evaluator import
...`) continue to work.
"""

from __future__ import annotations

from sqlalchemy.orm import Session

from src.models import MLBOM
from src.policy_engine.policy_service import (
    PolicyConflictError,
    PolicyDecision,
    PolicyNotFoundError,
    create_policy,
    delete_policy,
    evaluate_policy,
    get_policy,
    list_policies,
    update_policy,
)

__all__ = [
    "PolicyConflictError",
    "PolicyDecision",
    "PolicyNotFoundError",
    "create_policy",
    "delete_policy",
    "evaluate_mlbom",
    "evaluate_policy",
    "get_policy",
    "list_policies",
    "update_policy",
]


def evaluate_mlbom(db: Session, mlbom: MLBOM) -> PolicyDecision:
    """Evaluate an MLBOM against all active policies.

    Delegates to :func:`policy_service.evaluate_policy` using the MLBOM's
    ``model_name``. When no policy matches, an explicit ``allow`` decision is
    returned (fail-open), so callers always receive a concrete decision.
    """
    decision = evaluate_policy(db, mlbom.model_name)
    if decision is None:
        return PolicyDecision(
            action="allow",
            policy_id=None,
            policy_name=None,
            model_name=mlbom.model_name,
            reason="No active policy matched this workload.",
        )
    return decision
