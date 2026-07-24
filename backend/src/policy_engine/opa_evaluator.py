# Copyright (c) 2026 Project Aegis.
# SPDX-License-Identifier: Apache-2.0

"""OPA/Rego policy evaluation (Week 4 GitOps policy engine).

Loads Rego policies from Git (``OPA_POLICY_PATH``) and evaluates them against
ML-BOM-derived workload context. Two evaluation backends are supported:

1. **Native OPA** — shells out to the ``opa`` binary (``OPA_PATH``) running
   ``opa eval --format json``. Used in production where OPA is installed.
2. **Python fallback** — a built-in interpreter that implements the *same*
   decision rules as ``policies/policies.rego``. Used when ``opa`` is absent
   (dev, CI, tests) so the platform stays functional.

The fallback is intentionally a faithful re-implementation of the Rego rules
rather than a generic Rego parser — the Rego file is the source of truth and
the fallback mirrors it. ``GET /api/policies/opa-status`` reports which backend
is active and the loaded policy version.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import shutil
import subprocess
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from src.config import settings

logger = logging.getLogger(__name__)

# Known Shadow-AI container image names/prefixes (mirrors policies.rego).
KNOWN_SHADOW_IMAGES = {
    "anon-llm:latest",
    "shadow-llm:latest",
    "unauthorized-gpt:latest",
    "rogue-inference:latest",
}


@dataclass
class OpaStatus:
    """Current OPA policy-load status."""

    enabled: bool
    backend: str  # "opa" | "python-fallback" | "disabled"
    policy_path: str
    policy_version: str  # sha256[:12] of the loaded Rego source
    last_sync: str | None = None  # ISO timestamp
    last_error: str | None = None
    rules_loaded: int = 0


@dataclass
class OpaDecision:
    """Result of evaluating the Rego policy bundle against a workload."""

    action: str  # "allow" | "block" | "mask"
    reason: str
    backend: str  # which evaluator produced this
    signals: dict[str, Any] = field(default_factory=dict)


# --------------------------------------------------------------------------- #
# Policy loader (thread-safe singleton state)
# --------------------------------------------------------------------------- #
_lock = threading.Lock()
_loaded_source: str = ""
_loaded_version: str = "000000000000"
_loaded_at: str = ""
_last_error: str | None = None
_rules_count: int = 0


def _read_policy_source() -> str:
    """Read the Rego source from ``OPA_POLICY_PATH``.

    Supports plain local files. A ``git+https://...`` URL is supported when the
    ``git`` CLI is available; the URL is cloned to a temp dir and the file at
    ``OPA_POLICY_PATH`` (after the ``git+`` prefix is stripped) is read. This
    keeps the GitOps flow simple for the demo.
    """
    path = settings.opa_policy_path
    if path.startswith("git+"):
        # GitOps: clone to a temp dir. The remainder is "<repo>#<subpath>".
        spec = path[4:]
        repo, _, subpath = spec.partition("#")
        subpath = subpath or "policies/policies.rego"
        import tempfile

        tmp = Path(tempfile.mkdtemp(prefix="aegis_opa_"))
        try:
            subprocess.run(
                ["git", "clone", "--depth", "1", repo, str(tmp)],
                check=True,
                capture_output=True,
                timeout=30,
            )
            return (tmp / subpath).read_text(encoding="utf-8")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    # Local file. Resolve against several candidate roots so the same code
    # works locally (repo root), in Docker (/app), and in tests.
    p = Path(path)
    if not p.is_absolute():
        candidates = [
            Path.cwd() / path,  # current working dir
            Path(__file__).resolve().parents[3]
            / path,  # repo root (<repo>/backend/src/.../ -> repo)
            Path(__file__).resolve().parents[2] / path,  # backend/ dir
            Path("/app") / path,  # Docker container root
        ]
        for c in candidates:
            if c.exists():
                p = c
                break
        else:
            p = candidates[0]  # fall through; exists() check below logs a warning
    if not p.exists():
        logger.warning("OPA policy file not found at %s — using empty source", p)
        return ""
    return p.read_text(encoding="utf-8")


def load_policies() -> OpaStatus:
    """(Re)load the Rego policy bundle from Git/disk. Thread-safe."""
    global _loaded_source, _loaded_version, _loaded_at, _last_error, _rules_count
    import datetime as _dt

    with _lock:
        try:
            source = _read_policy_source()
            _loaded_source = source
            _loaded_version = hashlib.sha256(source.encode("utf-8")).hexdigest()[:12]
            _loaded_at = _dt.datetime.now(_dt.UTC).isoformat()
            _last_error = None
            # Crude rule count: lines that look like ``rule_name if {``.
            _rules_count = sum(
                1
                for line in source.splitlines()
                if line.strip() and " if " in line and "default" not in line
            )
            logger.info(
                "OPA policies loaded: version=%s rules=%d bytes=%d",
                _loaded_version,
                _rules_count,
                len(source),
            )
        except Exception as exc:
            _last_error = str(exc)
            logger.exception("Failed to load OPA policies")
    return get_status()


def get_status() -> OpaStatus:
    """Snapshot of the current OPA policy-load status."""
    backend = "disabled"
    if _loaded_source:
        backend = "opa" if _opa_available() else "python-fallback"
    return OpaStatus(
        enabled=bool(_loaded_source),
        backend=backend,
        policy_path=settings.opa_policy_path,
        policy_version=_loaded_version,
        last_sync=_loaded_at or None,
        last_error=_last_error,
        rules_loaded=_rules_count,
    )


# --------------------------------------------------------------------------- #
# OPA CLI availability
# --------------------------------------------------------------------------- #
def _opa_available() -> bool:
    path = settings.opa_binary_path
    if os.path.isabs(path):
        return os.path.exists(path)
    return shutil.which(path) is not None


# --------------------------------------------------------------------------- #
# Input context construction
# --------------------------------------------------------------------------- #
def build_input(
    *,
    model_name: str | None,
    framework: str | None = None,
    workload_name: str | None = None,
    cluster_name: str | None = None,
    container_image: str | None = None,
    has_governance_policy: bool = False,
    gpu_spike: bool = False,
    has_unauthorized_oauth_token: bool = False,
) -> dict[str, Any]:
    """Build the Rego ``input`` object from MLBOM + heuristic-scan signals."""
    return {
        "model_name": model_name or "",
        "framework": framework or "",
        "workload_name": workload_name or "",
        "cluster_name": cluster_name or "",
        "container_image": container_image or "",
        "has_governance_policy": bool(has_governance_policy),
        "gpu_spike": bool(gpu_spike),
        "has_unauthorized_oauth_token": bool(has_unauthorized_oauth_token),
        "is_known_shadow_image": _is_shadow_image(container_image),
    }


def _is_shadow_image(image: str | None) -> bool:
    if not image:
        return False
    img = image.strip().lower()
    # Strip registry prefix and tag for matching.
    if "/" in img:
        img_name = img.rsplit("/", 1)[-1]
    else:
        img_name = img
    return any(known in img for known in KNOWN_SHADOW_IMAGES) or img_name in {
        k.split("/")[-1] for k in KNOWN_SHADOW_IMAGES
    }


# --------------------------------------------------------------------------- #
# Evaluation
# --------------------------------------------------------------------------- #
def evaluate(input_obj: dict[str, Any]) -> OpaDecision:
    """Evaluate the loaded Rego policies against ``input_obj``.

    Uses native OPA when available; otherwise the Python fallback.
    """
    if not _loaded_source:
        # Auto-load on first use (lazy) so tests that don't call load_policies
        # still get a working evaluator.
        load_policies()

    if _opa_available():
        try:
            return _eval_with_opa_cli(input_obj)
        except Exception as exc:
            logger.warning("OPA CLI evaluation failed, using Python fallback: %s", exc)
    return _eval_python_fallback(input_obj)


def _eval_with_opa_cli(input_obj: dict[str, Any]) -> OpaDecision:
    """Run ``opa eval`` against the loaded source + input."""
    import tempfile

    with tempfile.NamedTemporaryFile(
        mode="w", suffix=".rego", delete=False, encoding="utf-8"
    ) as rego_file:
        rego_file.write(_loaded_source)
        rego_path = rego_file.name

    try:
        cmd = [
            settings.opa_binary_path,
            "eval",
            "--format",
            "json",
            "--data",
            rego_path,
            "--input",
            "/dev/stdin",
            "data.aegis.decision",
        ]
        proc = subprocess.run(
            cmd,
            input=json.dumps({"input": input_obj}),
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
        if proc.returncode != 0:
            raise RuntimeError(f"opa eval exited {proc.returncode}: {proc.stderr.strip()}")

        payload = json.loads(proc.stdout)
        result = payload.get("result", [{}])[0].get("expressions", [{}])[0].get("value", {})
        action = str(result.get("action", "allow"))
        reason = str(result.get("reason", "OPA evaluated (no reason)."))
        return OpaDecision(
            action=action,
            reason=reason,
            backend="opa",
            signals={"raw": result},
        )
    finally:
        os.unlink(rego_path)


def _eval_python_fallback(input_obj: dict[str, Any]) -> OpaDecision:
    """Pure-Python re-implementation of ``policies/policies.rego``.

    Precedence (highest first): block_unauthorized_servers > block_shadow_image
    > block_unauthorized_oauth > mask_gpu_spike > allow_approved_models > allow.
    Mirrors the Rego decision assembly exactly.
    """
    model = input_obj.get("model_name", "")
    has_policy = input_obj.get("has_governance_policy", False)
    gpu_spike = input_obj.get("gpu_spike", False)
    oauth = input_obj.get("has_unauthorized_oauth_token", False)
    shadow = input_obj.get("is_known_shadow_image", False)

    signals: dict[str, Any] = {
        "model": model,
        "has_governance_policy": has_policy,
        "gpu_spike": gpu_spike,
        "has_unauthorized_oauth_token": oauth,
        "is_known_shadow_image": shadow,
    }

    # block_unauthorized_servers
    if model in {"vLLM", "Triton"} and not has_policy:
        return OpaDecision(
            action="block",
            reason="Unauthorized inference server without a governing policy.",
            backend="python-fallback",
            signals=signals,
        )
    # block_shadow_image
    if shadow:
        return OpaDecision(
            action="block",
            reason="Known Shadow-AI container image detected.",
            backend="python-fallback",
            signals=signals,
        )
    # block_unauthorized_oauth
    if oauth:
        return OpaDecision(
            action="block",
            reason="Unauthorized OAuth token detected in workload secrets.",
            backend="python-fallback",
            signals=signals,
        )
    # mask_gpu_spike
    if gpu_spike:
        return OpaDecision(
            action="mask",
            reason="Sudden GPU usage spike detected; pending human review.",
            backend="python-fallback",
            signals=signals,
        )
    # allow_approved_models
    if model in {"llama3", "mistral"}:
        return OpaDecision(
            action="allow",
            reason="Approved open-weight model.",
            backend="python-fallback",
            signals=signals,
        )
    # default allow
    return OpaDecision(
        action="allow",
        reason="No Rego rule matched; defaulting to allow.",
        backend="python-fallback",
        signals=signals,
    )
