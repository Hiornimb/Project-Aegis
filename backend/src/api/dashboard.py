"""Dashboard endpoints.

Routes:
    GET /api/dashboard               aggregate governance summary (Week 3 enriched)
    GET /api/dashboard/timeline      scan history over the last N days
    GET /api/dashboard/score-trend   daily compliance-score trend (Week 3)
    GET /api/dashboard/workloads     workloads with status + pagination/filter

Aggregations are computed in Python (rather than PostgreSQL-specific JSON
functions) so the same code path works against SQLite in tests and PostgreSQL
in production.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from src.database import get_db
from src.models import AuditLog, MLBOM, Policy, ScanResult
from src.policy_engine.evaluator import evaluate_mlbom
from src.policy_engine.policy_service import VIOLATION_SEVERITIES
from src.schemas import (
    DashboardSummary,
    DashboardTimeline,
    DashboardTimelinePoint,
    DashboardWorkload,
    DashboardWorkloadsResponse,
    RecentScan,
    RecentViolation,
    ScoreTrend,
    ScoreTrendPoint,
    TopIssue,
)

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #
def _issue_code(issue: Any) -> str:
    """Stable grouping key for an issue (falls back to its message)."""
    if isinstance(issue, dict):
        return str(issue.get("code") or issue.get("message") or "unknown")
    return "unknown"


def _issue_severity(issue: Any) -> str:
    if isinstance(issue, dict):
        return str(issue.get("severity") or "info").lower()
    return "info"


def _is_violation(issue: Any) -> bool:
    return _issue_severity(issue) in VIOLATION_SEVERITIES


def _to_utc(ts: datetime) -> datetime:
    if ts.tzinfo is None:
        return ts.replace(tzinfo=timezone.utc)
    return ts.astimezone(timezone.utc)


def _latest_scans_by_mlbom(scans: list[ScanResult]) -> dict[int, ScanResult]:
    """Map mlbom_id -> latest scan. ``scans`` may be in any order."""
    latest: dict[int, ScanResult] = {}
    for scan in scans:
        cur = latest.get(scan.mlbom_id)
        if cur is None or scan.scanned_at > cur.scanned_at:
            latest[scan.mlbom_id] = scan
    return latest


# --------------------------------------------------------------------------- #
# GET /api/dashboard
# --------------------------------------------------------------------------- #
@router.get("", response_model=DashboardSummary)
def get_dashboard(db: Session = Depends(get_db)) -> DashboardSummary:
    """Aggregate counts of workloads, governed workloads, compliance score,
    policy violations, recent scans, recent violations, score trend, and top
    issue types."""
    mlboms: list[MLBOM] = list(db.scalars(select(MLBOM)).all())
    scans: list[ScanResult] = list(
        db.scalars(select(ScanResult).order_by(ScanResult.scanned_at.desc())).all()
    )
    # Recent block/mask audit events (violations), newest first.
    recent_audit: list[AuditLog] = list(
        db.scalars(
            select(AuditLog)
            .where(AuditLog.action.in_(["block", "mask"]))
            .order_by(AuditLog.timestamp.desc())
            .limit(10)
        ).all()
    )

    total_workloads = len(mlboms)
    latest_scan_by_mlbom = _latest_scans_by_mlbom(scans)
    governed_workloads = len(latest_scan_by_mlbom)

    # Compliance score = mean of latest-per-workload governance scores.
    scores = [
        s.governance_score
        for s in latest_scan_by_mlbom.values()
        if s.governance_score is not None
    ]
    compliance_score = int(round(sum(scores) / len(scores))) if scores else 0

    # Single pass over scans x issues for violations count + top issue types.
    policy_violations = 0
    code_counter: Counter[str] = Counter()
    severity_by_code: dict[str, str] = {}
    for scan in scans:
        for issue in scan.issues or []:
            if _is_violation(issue):
                policy_violations += 1
            code = _issue_code(issue)
            code_counter[code] += 1
            severity_by_code.setdefault(code, _issue_severity(issue))
    top_issues = [
        TopIssue(code=code, severity=severity_by_code.get(code, "info"), count=count)
        for code, count in code_counter.most_common(5)
    ]
    # Week 3 alias "top_issue_types" mirrors top_issues for the UI.
    top_issue_types = list(top_issues)

    # Recent scans (most recent 10) enriched with workload metadata.
    mlbom_by_id = {m.id: m for m in mlboms}
    recent_scans: list[RecentScan] = []
    for scan in scans[:10]:
        mlbom = mlbom_by_id.get(scan.mlbom_id)
        recent_scans.append(
            RecentScan(
                scan_id=scan.id,
                mlbom_id=scan.mlbom_id,
                workload_name=mlbom.workload_name if mlbom else "",
                model_name=mlbom.model_name if mlbom else None,
                governance_score=scan.governance_score,
                issues_count=len(scan.issues or []),
                mocked=scan.mocked,
                scanned_at=scan.scanned_at,
            )
        )

    # Recent violations (Week 3).
    policy_by_id = {p.id: p for p in db.scalars(select(Policy)).all()}
    recent_violations: list[RecentViolation] = []
    for row in recent_audit:
        pol = policy_by_id.get(row.policy_id) if row.policy_id is not None else None
        recent_violations.append(
            RecentViolation(
                audit_id=row.id,
                action=row.action,  # type: ignore[arg-type]
                model_name=row.model_name,
                agent_id=row.agent_id,
                tool_name=row.tool_name,
                policy_name=pol.name if pol else None,
                decision_reason=row.decision_reason,
                timestamp=row.timestamp,
            )
        )

    # Score trend = daily mean compliance score over the last 7 days (Week 3).
    score_trend = _compute_score_trend(scans, days=7)

    return DashboardSummary(
        total_workloads=total_workloads,
        governed_workloads=governed_workloads,
        compliance_score=compliance_score,
        policy_violations=policy_violations,
        recent_scans=recent_scans,
        top_issues=top_issues,
        recent_violations=recent_violations,
        score_trend=score_trend,
        top_issue_types=top_issue_types,
    )


def _compute_score_trend(scans: list[ScanResult], days: int) -> list[ScoreTrendPoint]:
    """Daily mean governance score (latest-per-workload within each day)."""
    today = datetime.now(timezone.utc).date()
    start = today - timedelta(days=days - 1)
    # For each day, take the latest scan per workload, then average their scores.
    by_day: dict[str, dict[int, float]] = defaultdict(dict)
    for scan in scans:
        ts = _to_utc(scan.scanned_at)
        if ts.date() < start:
            continue
        if scan.governance_score is None:
            continue
        day_key = ts.date().isoformat()
        # keep the latest score per workload for that day
        by_day[day_key][scan.mlbom_id] = float(scan.governance_score)

    points: list[ScoreTrendPoint] = []
    for i in range(days):
        day = start + timedelta(days=i)
        key = day.isoformat()
        day_scores = list(by_day.get(key, {}).values())
        avg = round(sum(day_scores) / len(day_scores), 1) if day_scores else None
        points.append(ScoreTrendPoint(date=key, score=avg))
    return points


# --------------------------------------------------------------------------- #
# GET /api/dashboard/score-trend  (Week 3)
# --------------------------------------------------------------------------- #
@router.get("/score-trend", response_model=ScoreTrend)
def get_score_trend(
    days: int = Query(30, ge=1, le=365, description="Number of days to include"),
    db: Session = Depends(get_db),
) -> ScoreTrend:
    """Historical daily compliance-score trend (mean of latest-per-workload
    scores each day)."""
    scans: list[ScanResult] = list(db.scalars(select(ScanResult)).all())
    points = _compute_score_trend(scans, days=days)
    return ScoreTrend(days=days, points=points)


# --------------------------------------------------------------------------- #
# GET /api/dashboard/timeline
# --------------------------------------------------------------------------- #
@router.get("/timeline", response_model=DashboardTimeline)
def get_timeline(
    days: int = Query(7, ge=1, le=90, description="Number of days to include"),
    db: Session = Depends(get_db),
) -> DashboardTimeline:
    """Scan history over the last ``days`` days (one point per day)."""
    today = datetime.now(timezone.utc).date()
    start = today - timedelta(days=days - 1)

    scans: list[ScanResult] = list(
        db.scalars(
            select(ScanResult).where(
                ScanResult.scanned_at >= datetime.combine(start, datetime.min.time())
            )
        ).all()
    )

    counts: dict[str, int] = defaultdict(int)
    score_sums: dict[str, float] = defaultdict(float)
    score_counts: dict[str, int] = defaultdict(int)
    for scan in scans:
        ts = _to_utc(scan.scanned_at)
        day_key = ts.date().isoformat()
        counts[day_key] += 1
        if scan.governance_score is not None:
            score_sums[day_key] += scan.governance_score
            score_counts[day_key] += 1

    points: list[DashboardTimelinePoint] = []
    for i in range(days):
        day = start + timedelta(days=i)
        key = day.isoformat()
        n = counts.get(key, 0)
        avg = (score_sums[key] / score_counts[key]) if score_counts.get(key) else None
        points.append(DashboardTimelinePoint(date=key, scans=n, avg_score=avg))

    return DashboardTimeline(days=days, points=points)


# --------------------------------------------------------------------------- #
# GET /api/dashboard/workloads  (Week 3: status filter + pagination)
# --------------------------------------------------------------------------- #
@router.get("/workloads", response_model=DashboardWorkloadsResponse)
def get_workloads(
    status_filter: str = Query(
        "all", alias="status", description="all | governed | violation | pending"
    ),
    limit: int = Query(100, ge=1, le=1000),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
) -> DashboardWorkloadsResponse:
    """List workloads with governance status, optional filtering, and pagination.

    Status semantics:
      * ``governed``  — has at least one scan AND the effective policy is allow.
      * ``violation`` — effective policy is block/mask, OR has block/mask audit
        events against its model.
      * ``pending``   — has no scan yet (not yet governed).
      * ``all``       — every workload (default).
    """
    mlboms: list[MLBOM] = list(
        db.scalars(select(MLBOM).order_by(MLBOM.created_at.desc())).all()
    )
    scans: list[ScanResult] = list(db.scalars(select(ScanResult)).all())
    latest_scan_by_mlbom = _latest_scans_by_mlbom(scans)

    # Map mlbom_id -> violation count from audit log (block/mask events on
    # that workload's model). Preload once to avoid an N+1.
    audit_violation_counts: dict[int, int] = defaultdict(int)
    audit_rows: list[AuditLog] = list(
        db.scalars(
            select(AuditLog).where(AuditLog.action.in_(["block", "mask"]))
        ).all()
    )
    mlbom_id_by_model: dict[str, list[int]] = defaultdict(list)
    for m in mlboms:
        if m.model_name:
            mlbom_id_by_model[m.model_name].append(m.id)
    for row in audit_rows:
        if row.mlbom_id is not None:
            audit_violation_counts[row.mlbom_id] += 1
        elif row.model_name:
            for mid in mlbom_id_by_model.get(row.model_name, []):
                audit_violation_counts[mid] += 1

    all_rows: list[DashboardWorkload] = []
    for mlbom in mlboms:
        latest = latest_scan_by_mlbom.get(mlbom.id)
        decision = evaluate_mlbom(db, mlbom)  # always returns a concrete decision
        violation_count = audit_violation_counts.get(mlbom.id, 0)
        if decision.action in {"block", "mask"} or violation_count > 0:
            wl_status = "violation"
        elif latest is None:
            wl_status = "pending"
        else:
            wl_status = "governed"
        all_rows.append(
            DashboardWorkload(
                id=mlbom.id,
                cluster_name=mlbom.cluster_name,
                workload_name=mlbom.workload_name,
                model_name=mlbom.model_name,
                framework=mlbom.framework,
                created_at=mlbom.created_at,
                governed=latest is not None,
                latest_score=latest.governance_score if latest else None,
                latest_scan_at=latest.scanned_at if latest else None,
                policy_action=decision.action,  # type: ignore[arg-type]
                status=wl_status,  # type: ignore[arg-type]
                violation_count=violation_count,
            )
        )

    if status_filter and status_filter != "all":
        all_rows = [r for r in all_rows if r.status == status_filter]

    total = len(all_rows)
    paged = all_rows[offset : offset + limit]
    return DashboardWorkloadsResponse(
        workloads=paged, total=total, limit=limit, offset=offset
    )
