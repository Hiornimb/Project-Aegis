# Copyright (c) 2026 Project Aegis.
# SPDX-License-Identifier: Apache-2.0

"""ML-BOM webhook ingestor.

Persists incoming ML-BOM documents emitted by the k8s-aibom controller into the
``mlbom`` table, validates the payload against a pragmatic CycloneDX ML-BOM
schema, and runs the policy engine to flag violations up front.

The actual OpenA2A scan is *not* triggered here — the FastAPI route schedules
it as a background task (see ``src.main``) so the webhook returns quickly.
"""

from __future__ import annotations

import logging
from typing import Any

from sqlalchemy.orm import Session

from src.models import MLBOM
from src.policy_engine.evaluator import evaluate_mlbom
from src.schemas import MLBOMIn

logger = logging.getLogger(__name__)


class InvalidMLBOMError(ValueError):
    """Raised when an inbound ML-BOM payload fails schema validation."""


def validate_cyclonedx_mlbom(payload: MLBOMIn) -> None:
    """Validate that ``payload.bom`` looks like a CycloneDX ML-BOM document.

    The check is intentionally permissive so the platform remains compatible
    with minimal/internal ML-BOM shapes emitted by k8s-aibom while still
    rejecting genuinely malformed payloads:

    * ``bom`` must be a non-empty dict.
    * If ``bomFormat`` is present it must be ``"CycloneDX"`` (case-insensitive).
    * If ``components`` is present it must be a list.
    * If ``specVersion`` is present it must be a non-empty string.

    Raises:
        InvalidMLBOMError: when the payload does not satisfy the schema.
    """
    bom = payload.bom
    if not isinstance(bom, dict) or not bom:
        raise InvalidMLBOMError("`bom` must be a non-empty JSON object.")

    bom_format = bom.get("bomFormat")
    if bom_format is not None and str(bom_format).strip().lower() != "cyclonedx":
        raise InvalidMLBOMError(f"Unsupported bomFormat {bom_format!r}; expected 'CycloneDX'.")

    components = bom.get("components")
    if components is not None and not isinstance(components, list):
        raise InvalidMLBOMError("`bom.components` must be a list when present.")

    spec_version = bom.get("specVersion")
    if spec_version is not None and not (isinstance(spec_version, str) and spec_version.strip()):
        raise InvalidMLBOMError("`bom.specVersion` must be a non-empty string when present.")


def ingest_mlbom(db: Session, payload: MLBOMIn) -> MLBOM:
    """Validate and store an ML-BOM payload, then run an initial policy check.

    Args:
        db: SQLAlchemy session.
        payload: Validated inbound ML-BOM.

    Returns:
        The persisted :class:`MLBOM` ORM record (caller serializes it).

    Raises:
        InvalidMLBOMError: when schema validation fails.
    """
    # Schema validation happens before any DB writes so a bad payload never
    # leaves a partial row behind.
    validate_cyclonedx_mlbom(payload)

    record = MLBOM(
        cluster_name=payload.cluster_name,
        workload_name=payload.workload_name,
        model_name=payload.model_name,
        framework=payload.framework,
        bom_json=normalize_bom(payload.bom),
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    logger.info(
        "Ingested MLBOM id=%s cluster=%s workload=%s model=%s framework=%s",
        record.id,
        record.cluster_name,
        record.workload_name,
        record.model_name,
        record.framework,
    )

    # Run an upfront policy pass; violations are only logged here — the
    # canonical scan record is produced by the OpenA2A scanner.
    try:
        decision = evaluate_mlbom(db, record)
        if decision.action == "block":
            logger.warning(
                "Policy violation on MLBOM id=%s: action=block policy=%s reason=%s",
                record.id,
                decision.policy_name,
                decision.reason,
            )
        else:
            logger.info(
                "Initial policy check for MLBOM id=%s: action=%s policy=%s",
                record.id,
                decision.action,
                decision.policy_name,
            )
    except Exception:  # pragma: no cover - defensive; never block ingestion
        logger.exception("Policy evaluation failed for MLBOM id=%s", record.id)

    return record


def normalize_bom(raw: dict[str, Any]) -> dict[str, Any]:
    """Best-effort normalization of an incoming BOM document.

    k8s-aibom may emit SPDX or CycloneDX flavors. We keep the raw document
    untouched but ensure a convenience ``specName`` key for downstream
    consumers that expect one.
    """
    normalized = dict(raw or {})
    if "specName" not in normalized and "bomFormat" not in normalized:
        normalized.setdefault("specName", "aegis-mlbom")
    return normalized
