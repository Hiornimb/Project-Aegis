# Copyright (c) 2026 Project Aegis.
# SPDX-License-Identifier: Apache-2.0

"""OpenA2A scanner integration.

Runs ``opena2a review --json`` against a saved ML-BOM, parses the JSON output,
and persists a :class:`ScanResult`. Degrades gracefully to a mocked result when
the ``opena2a`` CLI is unavailable so the platform remains usable in
development / CI environments.

The expected shape of ``opena2a review --json`` is:

    {
      "governance_score": 0-100,
      "issues": [{"severity": "high", "code": "...", "message": "..."}],
      "recommendations": [{"code": "...", "message": "..."}]
    }

Several common aliases (``score`` / ``findings`` / ``violations`` /
``fixes``) are tolerated for forward-compatibility.
"""

from __future__ import annotations

import json
import logging
import os
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy.orm import Session

from src.models import MLBOM, ScanResult

logger = logging.getLogger(__name__)

OPENA2A_PATH = os.getenv("OPENA2A_PATH", "opena2a")
OPENA2A_TIMEOUT = int(os.getenv("OPENA2A_TIMEOUT", "120"))

# Friendly instructions surfaced when the CLI is missing.
INSTALL_INSTRUCTIONS = (
    "opena2a CLI was not found. Install it (e.g. `pip install opena2a` or via your "
    "package manager) and set OPENA2A_PATH to its absolute path, then re-trigger "
    "the scan. A mocked ScanResult was stored so the pipeline remains functional."
)


@dataclass
class ParsedReview:
    """Structured representation of an ``opena2a review`` result."""

    governance_score: float | None
    issues: list[dict[str, Any]] = field(default_factory=list)
    recommendations: list[dict[str, Any]] = field(default_factory=list)


# --------------------------------------------------------------------------- #
# Workload detail extraction
# --------------------------------------------------------------------------- #
def extract_workload_details(mlbom: MLBOM) -> dict[str, Any]:
    """Extract workload metadata from a stored MLBOM.

    Returns a dict with ``model_name``, ``framework``, and ``container_image``
    (best-effort — derived from the MLBOM columns and the raw BOM document).
    """
    bom = mlbom.bom_json or {}
    container_image: str | None = None

    # Look for a container component in a CycloneDX-style components list.
    components = bom.get("components")
    if isinstance(components, list):
        for comp in components:
            if not isinstance(comp, dict):
                continue
            ctype = str(comp.get("type", "")).lower()
            if ctype == "container":
                name = comp.get("name")
                version = comp.get("version")
                container_image = (
                    f"{name}:{version}" if name and version else (name or container_image)
                )
                break

    # Fall back to common top-level keys emitted by some k8s-aibom versions.
    if not container_image:
        container_image = (
            bom.get("container_image")
            or bom.get("image")
            or (bom.get("metadata", {}) or {}).get("image")
        )

    return {
        "model_name": mlbom.model_name,
        "framework": mlbom.framework,
        "container_image": container_image,
        "cluster_name": mlbom.cluster_name,
        "workload_name": mlbom.workload_name,
    }


# --------------------------------------------------------------------------- #
# CLI availability + invocation
# --------------------------------------------------------------------------- #
def _opena2a_available() -> bool:
    """True if the configured opena2a binary exists on PATH or as an absolute path."""
    if os.path.isabs(OPENA2A_PATH):
        return os.path.exists(OPENA2A_PATH)
    return shutil.which(OPENA2A_PATH) is not None


def _write_bom_to_tempfile(bom: dict[str, Any], details: dict[str, Any]) -> str:
    """Write the BOM (enriched with workload metadata) to a temp JSON file."""
    fd, path = tempfile.mkstemp(prefix="aegis_mlbom_", suffix=".json")
    try:
        # Inject workload metadata so `opena2a review` has the full context
        # without relying on side-channel flags.
        enriched = dict(bom or {})
        enriched.setdefault("aegis", {}).update(details)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(enriched, fh)
    except Exception:
        os.unlink(path)
        raise
    return path


def _run_opena2a_review(bom_path: str) -> ParsedReview:
    """Invoke ``opena2a review --json <bom_path>`` and parse the output."""
    cmd = [OPENA2A_PATH, "review", "--json", bom_path]
    logger.info("Running opena2a review: %s", " ".join(cmd))

    proc = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        timeout=OPENA2A_TIMEOUT,
        check=False,
    )

    if proc.returncode != 0:
        logger.error(
            "opena2a review failed rc=%s stderr=%s",
            proc.returncode,
            proc.stderr.strip(),
        )
        raise RuntimeError(
            f"opena2a review exited with code {proc.returncode}: {proc.stderr.strip()}"
        )

    try:
        payload = json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        logger.error("opena2a returned non-JSON output: %s", exc)
        raise

    return _parse_review_payload(payload)


def _parse_review_payload(payload: Any) -> ParsedReview:
    """Normalize the opena2a review payload into a :class:`ParsedReview`.

    The exact schema of ``opena2a review --json`` is not stable across
    versions, so we tolerate several common shapes.
    """
    if not isinstance(payload, dict):
        return ParsedReview(governance_score=None)

    # --- governance_score -------------------------------------------------- #
    score = payload.get("governance_score")
    if score is None:
        score = payload.get("score")
    try:
        score_f: float | None = float(score) if score is not None else None
    except (TypeError, ValueError):
        score_f = None
    # Clamp to the documented 0-100 range.
    if score_f is not None:
        score_f = max(0.0, min(100.0, score_f))

    # --- issues ------------------------------------------------------------ #
    issues = payload.get("issues") or payload.get("findings") or payload.get("violations") or []
    if not isinstance(issues, list):
        issues = [issues]
    issues = [i for i in issues if i is not None]

    # --- recommendations --------------------------------------------------- #
    recs = (
        payload.get("recommendations")
        or payload.get("recommendation")
        or payload.get("fixes")
        or []
    )
    if not isinstance(recs, list):
        recs = [recs]
    recs = [r for r in recs if r is not None]

    return ParsedReview(governance_score=score_f, issues=list(issues), recommendations=list(recs))


def _mock_review(mlbom: MLBOM) -> ParsedReview:
    """Produce a deterministic mocked review when opena2a is unavailable."""
    logger.warning(
        "opena2a CLI not found at '%s' — returning mocked ScanResult for MLBOM id=%s",
        OPENA2A_PATH,
        mlbom.id,
    )
    details = extract_workload_details(mlbom)
    return ParsedReview(
        governance_score=85.0,
        issues=[
            {
                "severity": "info",
                "code": "opena2a.unavailable",
                "message": (
                    "opena2a CLI was not available; this is a mocked governance review. "
                    "Install opena2a and set OPENA2A_PATH to enable real scans."
                ),
                "workload": details,
            }
        ],
        recommendations=[
            {
                "code": "opena2a.install",
                "message": INSTALL_INSTRUCTIONS,
            }
        ],
    )


# --------------------------------------------------------------------------- #
# Public API
# --------------------------------------------------------------------------- #
def scan_mlbom(db: Session, mlbom: MLBOM) -> tuple[ScanResult, bool, str]:
    """Scan a stored MLBOM with opena2a and persist the result.

    Args:
        db: SQLAlchemy session.
        mlbom: The MLBOM record to scan.

    Returns:
        A tuple ``(ScanResult, mocked, message)``. ``mocked`` is True when
        opena2a was unavailable (or errored) and a mocked result was stored
        instead. ``message`` carries informational text (e.g. install
        instructions) and is empty for real scans.
    """
    mocked = False
    message = ""
    bom_path: str | None = None

    try:
        if not _opena2a_available():
            mocked = True
            message = INSTALL_INSTRUCTIONS
            parsed = _mock_review(mlbom)
        else:
            details = extract_workload_details(mlbom)
            logger.info("opena2a scan workload details for MLBOM id=%s: %s", mlbom.id, details)
            bom_path = _write_bom_to_tempfile(mlbom.bom_json or {}, details)
            parsed = _run_opena2a_review(bom_path)
    except subprocess.TimeoutExpired:
        logger.error("opena2a review timed out after %ss", OPENA2A_TIMEOUT)
        mocked = True
        message = f"opena2a review timed out after {OPENA2A_TIMEOUT}s; mocked result stored."
        parsed = ParsedReview(
            governance_score=None,
            issues=[
                {
                    "severity": "error",
                    "code": "opena2a.timeout",
                    "message": f"opena2a review timed out after {OPENA2A_TIMEOUT}s",
                }
            ],
        )
    except Exception as exc:
        logger.exception("opena2a review failed")
        mocked = True
        message = f"opena2a review failed: {exc}; mocked result stored."
        parsed = ParsedReview(
            governance_score=None,
            issues=[
                {
                    "severity": "error",
                    "code": "opena2a.error",
                    "message": f"opena2a review failed: {exc}",
                }
            ],
        )
    finally:
        if bom_path and os.path.exists(bom_path):
            try:
                os.unlink(bom_path)
            except OSError:
                logger.warning("Failed to clean up temp BOM file %s", bom_path)

    scan = ScanResult(
        mlbom_id=mlbom.id,
        governance_score=parsed.governance_score,
        issues=parsed.issues,
        recommendations=parsed.recommendations,
        mocked=mocked,
    )
    db.add(scan)
    db.commit()
    db.refresh(scan)

    logger.info(
        "Stored ScanResult id=%s for MLBOM id=%s (mocked=%s, score=%s, issues=%d, recs=%d)",
        scan.id,
        mlbom.id,
        mocked,
        scan.governance_score,
        len(scan.issues),
        len(scan.recommendations),
    )
    return scan, mocked, message


def scan_mlbom_by_id(db: Session, mlbom_id: int) -> tuple[ScanResult, bool, str]:
    """Load an MLBOM by id and scan it.

    Raises:
        LookupError: when no MLBOM exists with the given id.
    """
    mlbom = db.get(MLBOM, mlbom_id)
    if mlbom is None:
        raise LookupError(f"MLBOM id={mlbom_id} not found")
    return scan_mlbom(db, mlbom)
