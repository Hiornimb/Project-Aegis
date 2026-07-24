# Copyright (c) 2026 Project Aegis.
# SPDX-License-Identifier: Apache-2.0

"""Advanced Shadow-AI heuristic detection (Week 4).

Complements the policy-based Shadow-AI alert (no governing policy) with
runtime heuristics derived from the ML-BOM document + k8s-aibom metadata:

1. **GPU spike** — the BOM's ``metadata.gpu_utilization`` (or ``gpu_hours``)
   exceeds a threshold, suggesting unsanctioned training.
2. **Unauthorized OAuth tokens** — the BOM's components/secrets contain a
   Secret whose name matches ``oauth_token`` / ``access_token`` and is not on
   an allow-list.
3. **Known Shadow-AI images** — the container image matches a known rogue
   image list (mirrors the OPA ``block_shadow_image`` rule).

Each finding is returned as a structured issue; the caller (the webhook) stores
it as a ``ScanResult`` with severity ``critical`` and dispatches an alert.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any

from src.policy_engine.opa_evaluator import KNOWN_SHADOW_IMAGES, _is_shadow_image

logger = logging.getLogger(__name__)

# GPU heuristic thresholds (configurable via env in a real deployment).
GPU_UTILIZATION_THRESHOLD = 90  # percent sustained
GPU_HOURS_THRESHOLD = 24  # hours of GPU usage in the reporting window

# Secret-name patterns that indicate OAuth tokens worth flagging.
OAUTH_SECRET_PATTERNS = ("oauth_token", "access_token", "api_key", "secret_token")
OAUTH_SECRET_ALLOWLIST = {"aegis-internal-token"}


@dataclass
class HeuristicFinding:
    """One Shadow-AI heuristic finding."""

    signal: str  # "gpu_spike" | "unauthorized_oauth" | "shadow_image"
    severity: str  # "critical" | "high" | "warning"
    code: str
    message: str
    details: dict[str, Any] = field(default_factory=dict)

    def to_issue(self) -> dict[str, Any]:
        return {
            "severity": self.severity,
            "code": self.code,
            "message": self.message,
            "source": "heuristic_scanner",
            "signal": self.signal,
            **self.details,
        }


def _extract_components(bom: dict[str, Any]) -> list[dict[str, Any]]:
    comps = bom.get("components")
    if isinstance(comps, list):
        return [c for c in comps if isinstance(c, dict)]
    return []


def _extract_container_image(bom: dict[str, Any]) -> str | None:
    for comp in _extract_components(bom):
        if str(comp.get("type", "")).lower() == "container":
            name = comp.get("name")
            version = comp.get("version")
            return f"{name}:{version}" if name and version else (name or None)
    meta = bom.get("metadata", {}) or {}
    return meta.get("image") or bom.get("container_image") or bom.get("image")


def _extract_gpu_metrics(bom: dict[str, Any]) -> dict[str, Any]:
    """Pull GPU usage signals from the BOM metadata."""
    meta = bom.get("metadata", {}) or {}
    gpu = meta.get("gpu") or meta.get("gpu_metrics") or {}
    if not isinstance(gpu, dict):
        return {}
    return {
        "utilization": gpu.get("utilization_percent") or gpu.get("utilization"),
        "hours": gpu.get("hours") or gpu.get("gpu_hours"),
        "sustained": gpu.get("sustained"),
    }


def _extract_secrets(bom: dict[str, Any]) -> list[dict[str, Any]]:
    """Pull Secret references from the BOM."""
    meta = bom.get("metadata", {}) or {}
    secrets = meta.get("secrets") or bom.get("secrets") or []
    if not isinstance(secrets, list):
        return []
    return [s for s in secrets if isinstance(s, dict)]


def scan_bom_for_shadow_ai(
    bom: dict[str, Any],
    *,
    workload_name: str | None = None,
) -> list[HeuristicFinding]:
    """Run all Shadow-AI heuristics against a BOM document.

    Returns a list of findings (empty when the BOM is clean). The caller is
    responsible for persisting them as a ``ScanResult`` and alerting.
    """
    findings: list[HeuristicFinding] = []
    wl = workload_name or bom.get("metadata", {}).get("workload", "unknown")

    # --- 1. GPU spike ---------------------------------------------------- #
    gpu = _extract_gpu_metrics(bom)
    util = gpu.get("utilization")
    hours = gpu.get("hours")
    gpu_spike = False
    if util is not None:
        try:
            if float(util) >= GPU_UTILIZATION_THRESHOLD:
                gpu_spike = True
        except (TypeError, ValueError):
            pass
    if hours is not None and not gpu_spike:
        try:
            if float(hours) >= GPU_HOURS_THRESHOLD:
                gpu_spike = True
        except (TypeError, ValueError):
            pass
    if gpu_spike:
        findings.append(
            HeuristicFinding(
                signal="gpu_spike",
                severity="critical",
                code="shadow_ai.gpu_spike",
                message=(
                    f"Workload {wl!r} shows sustained GPU utilization "
                    f"(util={util}, hours={hours}) above the threshold — possible "
                    "unsanctioned training job."
                ),
                details={"gpu_utilization": util, "gpu_hours": hours, "workload": wl},
            )
        )

    # --- 2. Unauthorized OAuth tokens ----------------------------------- #
    for secret in _extract_secrets(bom):
        name = str(secret.get("name", "")).lower()
        if not any(pat in name for pat in OAUTH_SECRET_PATTERNS):
            continue
        if name in OAUTH_SECRET_ALLOWLIST:
            continue
        findings.append(
            HeuristicFinding(
                signal="unauthorized_oauth",
                severity="critical",
                code="shadow_ai.unauthorized_oauth",
                message=(
                    f"Workload {wl!r} references secret {secret.get('name')!r} "
                    "matching an OAuth/API-key pattern that is not allow-listed."
                ),
                details={"secret_name": secret.get("name"), "workload": wl},
            )
        )

    # --- 3. Known Shadow-AI container images ---------------------------- #
    image = _extract_container_image(bom)
    if _is_shadow_image(image):
        findings.append(
            HeuristicFinding(
                signal="shadow_image",
                severity="critical",
                code="shadow_ai.known_image",
                message=(
                    f"Workload {wl!r} uses a known Shadow-AI container image "
                    f"{image!r} (matches {KNOWN_SHADOW_IMAGES})."
                ),
                details={"container_image": image, "workload": wl},
            )
        )

    return findings


def summarize_findings(findings: list[HeuristicFinding]) -> dict[str, Any]:
    """Build a ``ScanResult``-shaped summary from heuristic findings."""
    issues = [f.to_issue() for f in findings]
    # Score: start at 100, deduct 25 per critical finding, floor at 0.
    score = max(0, 100 - 25 * sum(1 for f in findings if f.severity == "critical"))
    return {
        "governance_score": float(score),
        "issues": issues,
        "recommendations": [
            {
                "code": f.to_issue()["code"],
                "message": f"Review and remediate: {f.message}",
            }
            for f in findings
        ],
    }
