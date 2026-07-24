# Copyright (c) 2026 Project Aegis.
# SPDX-License-Identifier: Apache-2.0

"""FastAPI application entrypoint for Project Aegis.

Wires together the ML-BOM webhook, policy management, dashboard, audit log,
OpenA2A scanner endpoints, the WebSocket policy-sync stream (Week 3), and the
Week 4 additions: Prometheus metrics, HITL approvals, OPA/Rego evaluation,
compliance reports, advanced Shadow-AI detection, and rate limiting.
"""

from __future__ import annotations

import asyncio
import logging
import os
import sys
import time
from contextlib import asynccontextmanager

from fastapi import (
    BackgroundTasks,
    Depends,
    FastAPI,
    HTTPException,
    Request,
    Response,
    WebSocket,
    status,
)
from fastapi.middleware.cors import CORSMiddleware
from prometheus_client import CONTENT_TYPE_LATEST
from pydantic import ValidationError
from sqlalchemy.orm import Session

from src.alerting import alert_manager
from src.api import approvals as approvals_api
from src.api import audit as audit_api
from src.api import dashboard as dashboard_api
from src.api import policies as policies_api
from src.api import reports as reports_api
from src.config import settings
from src.database import get_db
from src.detection import heuristic_scanner
from src.ingestors.mlbom_webhook import InvalidMLBOMError, ingest_mlbom
from src.models import MLBOM
from src.monitoring import metrics
from src.orchestrator.opena2a_scanner import scan_mlbom_by_id
from src.policy_engine import opa_evaluator
from src.schemas import (
    MLBOMIn,
    MLBOMOut,
    ScanResultOut,
    ScanTriggerResponse,
)
from src.websocket.policy_sync import ConnectionManager, policy_sync_endpoint

# --------------------------------------------------------------------------- #
# Logging
# --------------------------------------------------------------------------- #
LOG_LEVEL = os.getenv("LOG_LEVEL", "info").upper()
logging.basicConfig(
    level=LOG_LEVEL,
    format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
    stream=sys.stdout,
)
logger = logging.getLogger("aegis")


# --------------------------------------------------------------------------- #
# Lifecycle
# --------------------------------------------------------------------------- #
@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Project Aegis backend starting (env=%s)", os.getenv("ENVIRONMENT", "dev"))
    # Bind the running event loop to the WS manager so sync handlers (policy
    # CRUD runs in a threadpool) can schedule broadcasts.
    app.state.policy_manager = ConnectionManager()
    app.state.policy_manager.bind_loop(asyncio.get_running_loop())
    # Week 4: load OPA/Rego policies from Git on startup.
    try:
        opa_status = opa_evaluator.load_policies()
        metrics.opa_policy_version.set(
            int(opa_status.policy_version, 16) % (2**31) if opa_status.policy_version else 0
        )
        logger.info(
            "OPA policy loaded: backend=%s version=%s rules=%d",
            opa_status.backend,
            opa_status.policy_version,
            opa_status.rules_loaded,
        )
    except Exception:  # pragma: no cover - defensive; never block startup
        logger.exception("OPA policy load failed at startup (continuing with fallback)")
    yield
    logger.info("Project Aegis backend shutting down")


# --------------------------------------------------------------------------- #
# App
# --------------------------------------------------------------------------- #
app = FastAPI(
    title="Project Aegis — AI Governance Platform",
    description=(
        "Ingests ML-BOM documents from k8s-aibom, evaluates governance policies "
        "(DB + OPA/Rego), runs OpenA2A reviews on discovered AI workloads, "
        "streams policy updates to governed agents over WebSocket, maintains a "
        "tamper-evident audit trail, and provides HITL approvals, compliance "
        "reports, Prometheus metrics, and advanced Shadow-AI detection."
    ),
    version="0.4.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(policies_api.router)
app.include_router(dashboard_api.router)
app.include_router(audit_api.router)
app.include_router(approvals_api.router)
app.include_router(reports_api.router)


# --------------------------------------------------------------------------- #
# Rate limiting (Week 4) — applied selectively when enabled
# --------------------------------------------------------------------------- #
if settings.rate_limit_enabled:
    try:
        from slowapi import Limiter, _rate_limit_exceeded_handler
        from slowapi.errors import RateLimitExceeded
        from slowapi.util import get_remote_address

        limiter = Limiter(key_func=get_remote_address, default_limits=[settings.rate_limit_default])
        app.state.limiter = limiter
        app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
        logger.info("Rate limiting enabled: %s", settings.rate_limit_default)
    except ImportError:  # pragma: no cover - slowapi optional
        logger.warning("slowapi not installed — rate limiting disabled")


# --------------------------------------------------------------------------- #
# Health
# --------------------------------------------------------------------------- #
@app.get("/health", tags=["health"])
def health() -> dict[str, str]:
    """Liveness probe."""
    return {"status": "ok"}


@app.get("/health/ready", tags=["health"])
def health_ready() -> dict[str, object]:
    """Readiness probe — includes the live agent WS connection count + OPA status."""
    manager: ConnectionManager = getattr(app.state, "policy_manager", None)
    opa = opa_evaluator.get_status()
    return {
        "status": "ok",
        "ws_connections": manager.connection_count if manager else 0,
        "opa_backend": opa.backend,
        "opa_version": opa.policy_version,
    }


# --------------------------------------------------------------------------- #
# Prometheus metrics (Week 4)
# --------------------------------------------------------------------------- #
@app.get("/metrics", tags=["monitoring"])
def prometheus_metrics() -> Response:
    """Prometheus text exposition endpoint.

    Refreshes the dashboard-derived gauges (workloads/score/violations) from
    the DB on each scrape so the metrics stay fresh without a separate
    background job.
    """
    # Best-effort gauge refresh; never let a DB error break /metrics.
    try:
        from sqlalchemy import func, select

        from src.database import SessionLocal
        from src.models import MLBOM, AuditLog, ScanResult

        db = SessionLocal()
        try:
            total = db.scalar(select(func.count(MLBOM.id))) or 0
            scans = list(
                db.scalars(select(ScanResult).order_by(ScanResult.scanned_at.desc())).all()
            )
            latest = {}
            for s in scans:
                if s.mlbom_id not in latest:
                    latest[s.mlbom_id] = s
            governed = len(latest)
            scores = [s.governance_score for s in latest.values() if s.governance_score is not None]
            score = round(sum(scores) / len(scores)) if scores else 0
            violations = (
                db.scalar(
                    select(func.count(AuditLog.id)).where(AuditLog.action.in_(["block", "mask"]))
                )
                or 0
            )
            metrics.update_dashboard_state(
                total=total, governed=governed, score=score, violations=violations
            )
            manager: ConnectionManager = getattr(app.state, "policy_manager", None)
            if manager is not None:
                metrics.ws_connections.set(manager.connection_count)
        finally:
            db.close()
    except Exception:  # pragma: no cover - defensive; /metrics must stay up
        logger.exception("Failed to refresh metrics gauges")

    return Response(content=metrics.render(), media_type=CONTENT_TYPE_LATEST)


# --------------------------------------------------------------------------- #
# WebSocket policy sync
# --------------------------------------------------------------------------- #
@app.websocket("/ws/policy-sync")
async def ws_policy_sync(websocket: WebSocket, agent_id: str | None = None) -> None:
    """Agent-facing WebSocket: real-time policy change notifications."""
    await policy_sync_endpoint(websocket, agent_id=agent_id)


# --------------------------------------------------------------------------- #
# Background scan (runs after the webhook response is sent)
# --------------------------------------------------------------------------- #
def _background_scan_mlbom(mlbom_id: int) -> None:
    """Scan an MLBOM in a background task using a fresh DB session.

    Uses a late import of ``SessionLocal`` so tests that monkeypatch
    ``src.database.SessionLocal`` are picked up here too. A low governance
    score triggers an alert (best-effort).
    """
    from src.database import SessionLocal  # noqa: WPS433 - intentional late binding

    db: Session = SessionLocal()
    try:
        mlbom = db.get(MLBOM, mlbom_id)
        if mlbom is None:
            logger.warning("Background scan: MLBOM id=%s not found", mlbom_id)
            return
        t0 = time.monotonic()
        scan, mocked, _message = scan_mlbom_by_id(db, mlbom_id)
        elapsed = time.monotonic() - t0
        metrics.record_scan(mocked=mocked, duration_s=elapsed)
        logger.info(
            "Background scan complete for MLBOM id=%s scan_id=%s mocked=%s (%.2fs)",
            mlbom_id,
            scan.id,
            mocked,
            elapsed,
        )
        # Low-score alert (only for real scores, not mocked None scores).
        if scan.governance_score is not None and not mocked:
            threshold = alert_manager.settings.score_alert_threshold
            if scan.governance_score < threshold:
                alert_manager.alert_low_score(
                    mlbom_id=mlbom.id,
                    workload_name=mlbom.workload_name,
                    score=float(scan.governance_score),
                    threshold=threshold,
                )
    except Exception:  # pragma: no cover - defensive; never crash the worker
        logger.exception("Background scan failed for MLBOM id=%s", mlbom_id)
    finally:
        db.close()


def _maybe_alert_shadow_ai(mlbom: MLBOM) -> None:
    """Fire a Shadow-AI alert when a workload has no governing policy.

    "No governing policy" means no active policy matched the workload's model
    (the evaluator's default decision). Runs in the webhook background task so
    it never blocks ingestion.
    """
    from src.database import SessionLocal  # noqa: WPS433
    from src.policy_engine.evaluator import evaluate_mlbom

    db: Session = SessionLocal()
    try:
        decision = evaluate_mlbom(db, mlbom)
        if decision.policy_id is None:
            alert_manager.alert_shadow_ai(
                workload_name=mlbom.workload_name,
                model_name=mlbom.model_name,
                cluster_name=mlbom.cluster_name,
            )
    except Exception:  # pragma: no cover - defensive
        logger.exception("Shadow-AI alert check failed for MLBOM id=%s", mlbom.id)
    finally:
        db.close()


def _run_heuristic_scan(mlbom_id: int) -> None:
    """Run the advanced Shadow-AI heuristic scanner (Week 4) on a new MLBOM.

    Findings are stored as a separate ``ScanResult`` (severity=critical) and
    trigger alerts. Uses a fresh DB session.
    """
    from src.database import SessionLocal  # noqa: WPS433
    from src.models import ScanResult

    db: Session = SessionLocal()
    try:
        mlbom = db.get(MLBOM, mlbom_id)
        if mlbom is None:
            return
        findings = heuristic_scanner.scan_bom_for_shadow_ai(
            mlbom.bom_json or {}, workload_name=mlbom.workload_name
        )
        if not findings:
            return
        summary = heuristic_scanner.summarize_findings(findings)
        scan = ScanResult(
            mlbom_id=mlbom.id,
            governance_score=summary["governance_score"],
            issues=summary["issues"],
            recommendations=summary["recommendations"],
            mocked=False,
        )
        db.add(scan)
        db.commit()
        db.refresh(scan)
        logger.warning(
            "Heuristic Shadow-AI scan found %d critical finding(s) for MLBOM id=%s",
            len(findings),
            mlbom_id,
        )
        # Per-signal metrics + alerts.
        for f in findings:
            metrics.shadow_ai_detections_total.labels(signal=f.signal).inc()
            alert_manager.dispatch_alert(
                "shadow_ai",
                title=f"Shadow-AI detected: {f.signal}",
                message=f.message,
                fields={**f.details, "signal": f.signal, "code": f.code},
                severity="high",
            )
    except Exception:  # pragma: no cover - defensive
        logger.exception("Heuristic scan failed for MLBOM id=%s", mlbom_id)
    finally:
        db.close()


# --------------------------------------------------------------------------- #
# ML-BOM webhook
# --------------------------------------------------------------------------- #
@app.post(
    "/webhook/mlbom",
    response_model=MLBOMOut,
    status_code=status.HTTP_200_OK,
    tags=["webhook"],
)
async def webhook_mlbom(
    request: Request,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
) -> MLBOMOut:
    """Receive an ML-BOM document from k8s-aibom and persist it.

    Returns 200 on success and 400 on an invalid payload (malformed JSON,
    schema validation failure, or CycloneDX shape violation). After the
    response is sent, three background tasks run: an OpenA2A scan, a Shadow-AI
    policy alert check, and the advanced heuristic Shadow-AI scanner.
    """
    # --- read + log the raw request --------------------------------------- #
    try:
        body = await request.json()
    except Exception as exc:
        logger.warning("Webhook received invalid JSON: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Request body is not valid JSON.",
        ) from exc

    logger.info(
        "Webhook POST /webhook/mlbom from=%s bytes=%d",
        request.client.host if request.client else "unknown",
        len(str(body)),
    )

    # --- validate against the MLBOM schema -------------------------------- #
    try:
        payload = MLBOMIn.model_validate(body)
    except ValidationError as exc:
        logger.warning("Webhook ML-BOM schema validation failed: %s", exc.errors())
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid ML-BOM payload: {exc.errors()}",
        ) from exc

    # --- store + schedule background tasks -------------------------------- #
    try:
        record = ingest_mlbom(db, payload)
    except InvalidMLBOMError as exc:
        logger.warning("Webhook ML-BOM schema rejected: %s", exc)
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except Exception as exc:
        db.rollback()
        logger.exception("ML-BOM ingestion failed")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to ingest ML-BOM.",
        ) from exc

    background_tasks.add_task(_background_scan_mlbom, record.id)
    background_tasks.add_task(
        _maybe_alert_shadow_ai,
        MLBOM(
            id=record.id,
            workload_name=record.workload_name,
            model_name=record.model_name,
            cluster_name=record.cluster_name,
        ),
    )
    background_tasks.add_task(_run_heuristic_scan, record.id)

    return MLBOMOut.model_validate(record)


# --------------------------------------------------------------------------- #
# Scan trigger
# --------------------------------------------------------------------------- #
@app.post(
    "/api/scan/{mlbom_id}",
    response_model=ScanTriggerResponse,
    tags=["scan"],
)
def trigger_scan(mlbom_id: int, db: Session = Depends(get_db)) -> ScanTriggerResponse:
    """Run an OpenA2A review against a stored ML-BOM.

    Degrades to a mocked result (with install instructions) if the ``opena2a``
    CLI is unavailable.
    """
    try:
        t0 = time.monotonic()
        scan, mocked, message = scan_mlbom_by_id(db, mlbom_id)
        metrics.record_scan(mocked=mocked, duration_s=time.monotonic() - t0)
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except Exception as exc:
        db.rollback()
        logger.exception("Scan trigger failed for MLBOM id=%s", mlbom_id)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Scan failed: {exc}",
        ) from exc

    return ScanTriggerResponse(
        mlbom_id=mlbom_id,
        scan_id=scan.id,
        governance_score=scan.governance_score,
        issues=scan.issues,
        recommendations=scan.recommendations,
        mocked=mocked,
        message=message or None,
    )


# --------------------------------------------------------------------------- #
# Convenience read endpoints
# --------------------------------------------------------------------------- #
@app.get("/api/mlbom", response_model=list[MLBOMOut], tags=["mlbom"])
def list_mlbom(
    limit: int = 100,
    db: Session = Depends(get_db),
) -> list[MLBOMOut]:
    """List recently ingested ML-BOM documents."""
    rows = db.query(MLBOM).order_by(MLBOM.created_at.desc()).limit(max(1, min(limit, 1000))).all()
    return [MLBOMOut.model_validate(r) for r in rows]


@app.get("/api/mlbom/{mlbom_id}/scans", response_model=list[ScanResultOut], tags=["mlbom"])
def list_scans(mlbom_id: int, db: Session = Depends(get_db)) -> list[ScanResultOut]:
    """List all scan results for a given ML-BOM."""
    mlbom = db.get(MLBOM, mlbom_id)
    if mlbom is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"MLBOM id={mlbom_id} not found",
        )
    return [ScanResultOut.model_validate(s) for s in mlbom.scans]


# --------------------------------------------------------------------------- #
# Production: serve the built React dashboard from the same origin.
# --------------------------------------------------------------------------- #
# Active only when AEGIS_STATIC_DIR points at a real directory — i.e. the
# single-container image that embeds the Vite build. The API/WS/docs routes
# declared above are matched first (Starlette checks routes in registration
# order), so they keep working; unknown paths fall back to index.html for
# client-side routing. This lets one Render Web Service expose both the API
# and the dashboard on a single URL (e.g. https://aegis.onrender.com).
_STATIC_DIR = os.getenv("AEGIS_STATIC_DIR")
if _STATIC_DIR and os.path.isdir(_STATIC_DIR):
    from fastapi.responses import FileResponse
    from fastapi.staticfiles import StaticFiles

    _INDEX_HTML = os.path.join(_STATIC_DIR, "index.html")
    _ASSETS_DIR = os.path.join(_STATIC_DIR, "assets")
    # Paths reserved for the API/WS/docs — never hijack them with the SPA.
    _RESERVED_TOP_LEVEL = {
        "api",
        "webhook",
        "ws",
        "health",
        "metrics",
        "docs",
        "redoc",
        "openapi.json",
    }

    if os.path.isdir(_ASSETS_DIR):
        app.mount("/assets", StaticFiles(directory=_ASSETS_DIR), name="dashboard-assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def spa_fallback(full_path: str) -> Response:
        """Serve a real static file when it exists, else index.html (SPA).

        Reserved API/WS/docs paths that reached this catch-all are unknown to
        the backend, so return a real 404 instead of the SPA shell.
        """
        top = full_path.split("/", 1)[0]
        if top in _RESERVED_TOP_LEVEL:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not Found")
        candidate = os.path.join(_STATIC_DIR, full_path)  # type: ignore[arg-type]
        if full_path and os.path.isfile(candidate):
            return FileResponse(candidate)
        return FileResponse(_INDEX_HTML)  # type: ignore[arg-type]

    logger.info("Serving dashboard from %s (single-container mode)", _STATIC_DIR)
else:
    logger.info("AEGIS_STATIC_DIR not set or missing — API-only mode")
