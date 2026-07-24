# Copyright (c) 2026 Project Aegis.
# SPDX-License-Identifier: Apache-2.0

"""Seed realistic demo data so the dashboard is not empty during evaluations.

Generates ~75 ML-BOM records (CycloneDX), a ScanResult for each, a few
governance policies, a tamper-evident HMAC audit chain of enforcement events,
and a couple of HITL approval requests. Timestamps are spread across the last
30 days so the compliance-score trend and audit timeline look lived-in.

Idempotent: by default it seeds only when the MLBOM table is empty. Use
``--force`` to append more. Audit rows are chain-signed at load time so the
chain is always valid for the deployment's ``AEGIS_AUDIT_HMAC_SECRET``.

Usage (from the backend dir, with a reachable DATABASE_URL):
    python -m scripts.seed_demo_data
    python -m scripts.seed_demo_data --count 120 --force
"""

from __future__ import annotations

import argparse
import logging
import random
import sys
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select

from src.audit.chain import append_to_chain
from src.database import SessionLocal
from src.models import MLBOM, ApprovalRequest, AuditLog, Policy, ScanResult

logger = logging.getLogger("aegis.seed_demo")
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
    stream=sys.stdout,
)

RNG = random.Random(42)  # deterministic for reproducible demo data

CLUSTERS = [
    "prod-us-east-1", "prod-eu-west-1", "staging", "ml-platform", "edge-dev",
]
# (model_name, framework, base_score)
MODELS = [
    ("llama3-8b", "vllm", 88),
    ("llama3-70b", "vllm", 82),
    ("mistral-7b", "vllm", 85),
    ("mixtral-8x7b", "vllm", 79),
    ("gpt-4o-mini", "openai", 91),
    ("claude-3-5-sonnet", "anthropic", 93),
    ("vLLM-server", "vllm", 58),
    ("triton-inference", "triton", 54),
    ("stable-diffusion-xl", "diffusers", 76),
    ("whisper-large", "transformers", 84),
    ("fraud-detect-xgb", "custom", 69),
    ("reranker-msmarco", "sentence-transformers", 81),
    ("phi-3-mini", "ollama", 86),
    ("gemma-2-9b", "transformers", 80),
    ("qwen2-7b", "vllm", 78),
]
NAMESPACES = [
    "default", "fraud", "nlp", "search", "vision", "rag", "edge", "infra",
    "support", "risk", "content", "recsys",
]
VERBS = ["server", "svc", "api", "worker", "gateway", "relay", "proxy", "engine"]

ISSUE_CODES = [
    ("high", "no-rate-limit", "No input rate limiting on the inference endpoint."),
    ("high", "unauth-endpoint", "Model endpoint reachable without authentication."),
    ("medium", "missing-pii-guard", "No PII redaction between prompt and model."),
    ("medium", "no-output-filter", "Output content filtering not configured."),
    ("low", "verbose-logging", "Prompt payloads logged at INFO level."),
    ("low", "stale-deps", "Outdated dependency with known advisory."),
    ("high", "shadow-ai", "Workload has no governing policy (Shadow-AI)."),
    ("medium", "no-telemetry", "Governance telemetry not exported to Prometheus."),
]
RECOMMENDATIONS = [
    "Add an API gateway with per-key rate limiting.",
    "Require authenticated access (mTLS or API key) on the model endpoint.",
    "Insert a PII-redaction stage before inference.",
    "Enable output content moderation filters.",
    "Reduce request logging to WARN and redact prompt bodies.",
    "Pin and patch dependencies; rebuild the image.",
    "Attach an active governance policy to this workload.",
    "Expose /metrics for Prometheus scraping.",
    "Add a human-approval gate for production deploys.",
]


def _bom(model_name: str, framework: str) -> dict:
    """Build a CycloneDX-shaped ML-BOM with a few components."""
    components = [
        {
            "type": "library",
            "name": framework,
            "version": RNG.choice(["0.4.2", "0.5.1", "1.2.0", "4.40.1"]),
        },
        {
            "type": "library",
            "name": "transformers",
            "version": RNG.choice(["4.40.0", "4.41.2", "4.42.4"]),
        },
        {"type": "library", "name": "torch", "version": RNG.choice(["2.3.0", "2.3.1", "2.4.0"])},
    ]
    if RNG.random() < 0.2:
        components.append(
            {"type": "library", "name": "unauthorized-oauth-client", "version": "1.0"}
        )
    return {
        "bomFormat": "CycloneDX",
        "specVersion": "1.5",
        "metadata": {"component": {"name": model_name, "type": "application"}},
        "components": components,
    }


def _issues_and_recs(score: int) -> tuple[list[dict], list[str]]:
    issues: list[dict] = []
    recs: list[str] = []
    for sev, code, msg in ISSUE_CODES:
        threshold = {"high": 70, "medium": 80, "low": 90}.get(sev, 85)
        if score < threshold and RNG.random() < 0.5:
            issues.append({"severity": sev, "code": code, "message": msg})
            recs.append(RNG.choice(RECOMMENDATIONS))
    if not issues and score < 60:
        issues.append({"severity": "high", "code": "shadow-ai", "message": ISSUE_CODES[6][2]})
        recs.append(RECOMMENDATIONS[6])
    return issues, recs


def _backdated(days_span: int = 30) -> datetime:
    delta = timedelta(
        days=RNG.randint(0, days_span),
        hours=RNG.randint(0, 23),
        minutes=RNG.randint(0, 59),
    )
    return datetime.now(UTC) - delta


def seed_mlboms(db, count: int) -> list[MLBOM]:
    mlboms: list[MLBOM] = []
    for _ in range(count):
        model_name, framework, base = RNG.choice(MODELS)
        ns = RNG.choice(NAMESPACES)
        workload = f"{ns}/{model_name}-{RNG.choice(VERBS)}-{RNG.randint(1, 99)}"
        score = max(28, min(97, int(RNG.gauss(base, 9))))
        created = _backdated()
        mlbom = MLBOM(
            cluster_name=RNG.choice(CLUSTERS),
            workload_name=workload,
            model_name=model_name,
            framework=framework,
            bom_json=_bom(model_name, framework),
            created_at=created,
        )
        db.add(mlbom)
        db.flush()  # assign id
        issues, recs = _issues_and_recs(score)
        scan = ScanResult(
            mlbom_id=mlbom.id,
            governance_score=score,
            issues=issues,
            recommendations=recs,
            mocked=RNG.random() < 0.15,
            scanned_at=created + timedelta(minutes=RNG.randint(1, 90)),
        )
        db.add(scan)
        mlboms.append(mlbom)
    db.commit()
    return mlboms


def seed_policies(db) -> list[Policy]:
    specs = [
        {
            "name": "block-unauthorized-inference-servers",
            "description": "Block vLLM/Triton servers not on the allow-list.",
            "action": "block",
            "model_names": ["vLLM-server", "triton-inference"],
            "is_active": True,
        },
        {
            "name": "allow-approved-models",
            "description": "Allow approved open-weight models.",
            "action": "allow",
            "model_names": ["llama3-8b", "llama3-70b", "mistral-7b", "gemma-2-9b", "phi-3-mini"],
            "is_active": True,
        },
        {
            "name": "mask-pii-models",
            "description": "Mask PII in outputs from unredacted models.",
            "action": "mask",
            "model_names": ["gpt-4o-mini", "claude-3-5-sonnet"],
            "is_active": True,
        },
        {
            "name": "block-external-unsanctioned",
            "description": "Block unsanctioned external API models.",
            "action": "block",
            "model_names": [],
            "is_active": False,
        },
    ]
    policies: list[Policy] = []
    for spec in specs:
        existing = db.scalar(select(Policy).where(Policy.name == spec["name"]))
        if existing is not None:
            policies.append(existing)
            continue
        p = Policy(**spec)
        db.add(p)
        db.flush()
        policies.append(p)
    db.commit()
    return policies


def seed_audit_chain(db, mlboms: list[MLBOM], policies: list[Policy], count: int) -> None:
    actions = ["allow"] * 60 + ["block"] * 25 + ["mask"] * 15
    action_types = ["inference", "training", "lookup", "tool_call", "data_export"]
    tools = ["web-search", "sql-query", "retriever", "calculator", "code-interpreter", "summarizer"]
    agents = ["demo-agent-1", "fraud-agent", "support-agent", "rag-agent", "risk-agent"]
    reasons = {
        "allow": "Model on approved allow-list; request permitted.",
        "block": "Matched block policy; unauthorized inference server.",
        "mask": "PII detected in output; masked per policy.",
    }
    for _ in range(count):
        mlbom = RNG.choice(mlboms)
        policy = RNG.choice(policies)
        action = RNG.choice(actions)
        ts = _backdated()
        record = AuditLog(
            mlbom_id=mlbom.id,
            policy_id=policy.id,
            action=action,
            model_name=mlbom.model_name,
            action_type=RNG.choice(action_types),
            agent_id=RNG.choice(agents),
            tool_name=RNG.choice(tools),
            input_summary=f"sample {action} event for {mlbom.workload_name}",
            decision_reason=reasons[action],
            timestamp=ts,
            details={"cluster": mlbom.cluster_name, "framework": mlbom.framework, "demo": True},
        )
        append_to_chain(db, record)
        db.add(record)
        db.commit()


def seed_approvals(db, mlboms: list[MLBOM]) -> None:
    if db.scalar(select(func.count(ApprovalRequest.id))):
        return
    now = datetime.now(UTC)
    specs = [
        (
            "prod_deploy",
            mlboms[0].workload_name if mlboms else None,
            "Deploy llama3-70b to production.",
            "deploy-bot", "pending", None, None,
        ),
        (
            "model_delete",
            f"MLBOM #{mlboms[1].id}" if len(mlboms) > 1 else None,
            "Retire stale stable-diffusion-xl workload.",
            "platform-admin", "approved", "cleanup-admin", now - timedelta(days=2),
        ),
        (
            "data_export", "audit-export",
            "Export audit log for compliance review.",
            "compliance", "rejected", "ciso", now - timedelta(days=5),
        ),
        (
            "policy_change", "block-external-unsanctioned",
            "Activate block on unsanctioned external models.",
            "sec-team", "pending", None, None,
        ),
    ]
    for rtype, res, reason, by, status, approver, approved_at in specs:
        db.add(ApprovalRequest(
            request_type=rtype, resource_id=res, reason=reason, requested_by=by,
            status=status, approved_by=approver, approved_at=approved_at,
            created_at=now - timedelta(days=RNG.randint(1, 12)),
            approval_reason=(
                "Approved for scheduled rollout." if status == "approved"
                else ("Denied: insufficient risk assessment." if status == "rejected" else None)
            ),
            details={"demo": True},
        ))
    db.commit()


def main() -> None:
    ap = argparse.ArgumentParser(description="Seed Project Aegis demo data.")
    ap.add_argument("--count", type=int, default=75, help="number of ML-BOM records (default 75)")
    ap.add_argument("--force", action="store_true", help="seed even if data already exists")
    args = ap.parse_args()

    db = SessionLocal()
    try:
        existing = db.scalar(select(func.count(MLBOM.id))) or 0
        if existing and not args.force:
            logger.info(
                "MLBOM table already has %d row(s); skipping (use --force to append).",
                existing,
            )
            return
        logger.info("Seeding %d ML-BOM records + scans...", args.count)
        mlboms = seed_mlboms(db, args.count)
        policies = seed_policies(db)
        logger.info("Seeding audit chain (~100 events)...")
        seed_audit_chain(db, mlboms, policies, count=100)
        seed_approvals(db, mlboms)
        logger.info(
            "Demo data seeded: %d MLBOMs, %d policies, %d audit events, approvals created.",
            len(mlboms), len(policies), 100,
        )
    finally:
        db.close()


if __name__ == "__main__":
    main()
