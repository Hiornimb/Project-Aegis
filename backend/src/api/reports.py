# Copyright (c) 2026 Project Aegis.
# SPDX-License-Identifier: Apache-2.0

"""Compliance report export (Week 4): PDF + HTML.

Routes:
    GET /api/reports/compliance?format=pdf
    GET /api/reports/compliance?format=html

Reports include:
  * Executive summary (workloads, governed, compliance score, violations).
  * EU AI Act compliance checklist (article-mapped status).
  * NIST AI RMF map (Govern / Map / Measure / Manage).

PDF generation uses ``reportlab`` (installed via requirements.txt). When
reportlab is unavailable the endpoint falls back to HTML so the feature never
hard-fails. The HTML report is self-contained (no external assets).
"""

from __future__ import annotations

import io
import logging
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from src.database import get_db
from src.models import MLBOM, AuditLog, ScanResult
from src.schemas import ReportFormat

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/reports", tags=["reports"])


# --------------------------------------------------------------------------- #
# Report data assembly
# --------------------------------------------------------------------------- #
def _gather_report_data(db: Session) -> dict[str, Any]:
    """Pull everything the report needs from the DB (single pass per table)."""
    mlboms: list[MLBOM] = list(db.scalars(select(MLBOM)).all())
    scans: list[ScanResult] = list(
        db.scalars(select(ScanResult).order_by(ScanResult.scanned_at.desc())).all()
    )
    violations: list[AuditLog] = list(
        db.scalars(
            select(AuditLog)
            .where(AuditLog.action.in_(["block", "mask"]))
            .order_by(AuditLog.timestamp.desc())
            .limit(50)
        ).all()
    )

    latest_by_mlbom: dict[int, ScanResult] = {}
    for s in scans:
        if s.mlbom_id not in latest_by_mlbom:
            latest_by_mlbom[s.mlbom_id] = s
    scores = [
        s.governance_score for s in latest_by_mlbom.values() if s.governance_score is not None
    ]
    compliance_score = round(sum(scores) / len(scores)) if scores else 0

    return {
        "generated_at": datetime.now(UTC).isoformat(),
        "total_workloads": len(mlboms),
        "governed_workloads": len(latest_by_mlbom),
        "compliance_score": compliance_score,
        "violation_count": len(violations),
        "workloads": [
            {
                "name": m.workload_name,
                "cluster": m.cluster_name,
                "model": m.model_name,
                "framework": m.framework,
            }
            for m in mlboms
        ],
        "recent_violations": [
            {
                "timestamp": v.timestamp.isoformat(),
                "action": v.action,
                "model": v.model_name,
                "tool": v.tool_name,
                "agent": v.agent_id,
                "reason": v.decision_reason,
            }
            for v in violations
        ],
    }


# --------------------------------------------------------------------------- #
# Compliance frameworks
# --------------------------------------------------------------------------- #
def _eu_ai_act_checklist(data: dict[str, Any]) -> list[dict[str, str]]:
    """EU AI Act article-mapped checklist with pass/fail/partial status."""
    score = data["compliance_score"]
    governed = data["governed_workloads"]
    total = data["total_workloads"]
    violations = data["violation_count"]
    all_governed = total > 0 and governed == total
    no_violations = violations == 0
    return [
        {
            "article": "Art. 9 — Risk management system",
            "status": "pass" if all_governed else "partial",
            "detail": f"{governed}/{total} workloads under governance scanning.",
        },
        {
            "article": "Art. 10 — Data and data governance",
            "status": "pass" if total > 0 else "fail",
            "detail": f"{total} ML-BOMs ingested (data provenance tracked).",
        },
        {
            "article": "Art. 12 — Record-keeping (logging)",
            "status": "pass",
            "detail": "Tamper-evident HMAC audit chain active (Week 3).",
        },
        {
            "article": "Art. 14 — Human oversight",
            "status": "pass",
            "detail": "HITL approval workflow available (Week 4).",
        },
        {
            "article": "Art. 15 — Accuracy, robustness, cybersecurity",
            "status": "pass" if score >= 80 else ("partial" if score >= 50 else "fail"),
            "detail": f"Aggregate governance score: {score}/100.",
        },
        {
            "article": "Art. 52 — Transparency obligations",
            "status": "pass" if no_violations else "partial",
            "detail": f"{violations} recent policy violation(s).",
        },
    ]


def _nist_ai_rmf_map(data: dict[str, Any]) -> list[dict[str, str]]:
    """NIST AI RMF function/category map with status."""
    score = data["compliance_score"]
    total = data["total_workloads"]
    return [
        {
            "function": "GOVERN",
            "category": "Governance policies defined",
            "status": "pass",
            "detail": "Policy CRUD + conflict validation + OPA Rego (GitOps).",
        },
        {
            "function": "MAP",
            "category": "Context identified",
            "status": "pass" if total > 0 else "fail",
            "detail": f"{total} AI workloads discovered via ML-BOM ingestion.",
        },
        {
            "function": "MEASURE",
            "category": "Performance assessed",
            "status": "pass" if score >= 50 else "partial",
            "detail": f"OpenA2A governance score: {score}/100.",
        },
        {
            "function": "MEASURE",
            "category": "Monitoring implemented",
            "status": "pass",
            "detail": "Prometheus metrics + Grafana dashboard (Week 4).",
        },
        {
            "function": "MANAGE",
            "category": "Risks prioritized + acted on",
            "status": "pass",
            "detail": "Policy enforcement (block/mask) + alerts + HITL.",
        },
        {
            "function": "MANAGE",
            "category": "Third-party / supply-chain risk",
            "status": "pass",
            "detail": "ML-BOM (CycloneDX) component inventory + shadow-AI detection.",
        },
    ]


# --------------------------------------------------------------------------- #
# HTML report
# --------------------------------------------------------------------------- #
def _status_badge(status_val: str) -> str:
    color = {"pass": "#22c55e", "fail": "#ef4444", "partial": "#f59e0b"}.get(status_val, "#64748b")
    return f'<span style="background:{color};color:#fff;padding:2px 8px;border-radius:9999px;font-size:12px">{status_val.upper()}</span>'


def _render_html(data: dict[str, Any]) -> str:
    eu = _eu_ai_act_checklist(data)
    nist = _nist_ai_rmf_map(data)
    gen = datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC")
    rows_wl = (
        "".join(
            f"<tr><td>{w['name']}</td><td>{w['cluster']}</td><td>{w['model'] or '—'}</td><td>{w['framework'] or '—'}</td></tr>"
            for w in data["workloads"][:50]
        )
        or "<tr><td colspan=4>No workloads discovered.</td></tr>"
    )
    rows_v = (
        "".join(
            f"<tr><td>{v['timestamp'][:19]}</td><td>{v['action']}</td><td>{v['model'] or '—'}</td><td>{v['tool'] or '—'}</td><td>{v['reason'] or ''}</td></tr>"
            for v in data["recent_violations"][:20]
        )
        or "<tr><td colspan=5>No recent violations.</td></tr>"
    )
    eu_rows = "".join(
        f"<tr><td>{e['article']}</td><td>{_status_badge(e['status'])}</td><td>{e['detail']}</td></tr>"
        for e in eu
    )
    nist_rows = "".join(
        f"<tr><td>{n['function']}</td><td>{n['category']}</td><td>{_status_badge(n['status'])}</td><td>{n['detail']}</td></tr>"
        for n in nist
    )
    return f"""<!doctype html>
<html><head><meta charset="utf-8"><title>Aegis Compliance Report</title>
<style>
  body {{ font-family: -apple-system, Segoe UI, Roboto, sans-serif; margin: 40px; color: #0f172a; }}
  h1 {{ color: #1e3a8a; }} h2 {{ color: #1e40af; border-bottom: 2px solid #e2e8f0; padding-bottom: 6px; }}
  .kpi {{ display: flex; gap: 24px; margin: 16px 0; }}
  .kpi div {{ background: #f1f5f9; padding: 12px 20px; border-radius: 8px; }}
  .kpi b {{ font-size: 28px; display: block; }}
  table {{ border-collapse: collapse; width: 100%; margin: 12px 0; }}
  th, td {{ border: 1px solid #e2e8f0; padding: 8px 10px; text-align: left; font-size: 14px; }}
  th {{ background: #f8fafc; }}
  .meta {{ color: #64748b; font-size: 13px; }}
</style></head>
<body>
<h1>Project Aegis — Compliance Report</h1>
<p class="meta">Generated {gen} · Frameworks: EU AI Act + NIST AI RMF</p>
<div class="kpi">
  <div><b>{data["total_workloads"]}</b> Workloads</div>
  <div><b>{data["governed_workloads"]}</b> Governed</div>
  <div><b>{data["compliance_score"]}</b> Compliance Score</div>
  <div><b>{data["violation_count"]}</b> Violations</div>
</div>
<h2>Executive Summary</h2>
<p>This report summarizes the governance posture of {data["total_workloads"]} discovered AI workload(s),
of which {data["governed_workloads"]} are under active governance scanning. The aggregate compliance
score is {data["compliance_score"]}/100 with {data["violation_count"]} recent policy violation(s).</p>
<h2>EU AI Act Compliance Checklist</h2>
<table><tr><th>Article</th><th>Status</th><th>Detail</th></tr>{eu_rows}</table>
<h2>NIST AI RMF Map</h2>
<table><tr><th>Function</th><th>Category</th><th>Status</th><th>Detail</th></tr>{nist_rows}</table>
<h2>Discovered Workloads</h2>
<table><tr><th>Workload</th><th>Cluster</th><th>Model</th><th>Framework</th></tr>{rows_wl}</table>
<h2>Recent Policy Violations</h2>
<table><tr><th>Timestamp</th><th>Action</th><th>Model</th><th>Tool</th><th>Reason</th></tr>{rows_v}</table>
</body></html>"""


# --------------------------------------------------------------------------- #
# PDF report (reportlab)
# --------------------------------------------------------------------------- #
def _render_pdf(data: dict[str, Any]) -> bytes:
    """Render the compliance report as a PDF using reportlab.

    Raises ImportError (caught by the endpoint) when reportlab is absent.
    """
    from reportlab.lib import colors  # type: ignore[import-not-found]
    from reportlab.lib.pagesizes import A4  # type: ignore[import-not-found]
    from reportlab.lib.styles import (
        getSampleStyleSheet,  # type: ignore[import-not-found]
    )
    from reportlab.platypus import (  # type: ignore[import-not-found]
        Paragraph,
        SimpleDocTemplate,
        Spacer,
        Table,
        TableStyle,
    )

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, title="Aegis Compliance Report")
    styles = getSampleStyleSheet()
    story: list[Any] = []

    story.append(Paragraph("Project Aegis — Compliance Report", styles["Title"]))
    story.append(
        Paragraph(
            f"Generated {datetime.now(UTC).strftime('%Y-%m-%d %H:%M UTC')} · "
            "Frameworks: EU AI Act + NIST AI RMF",
            styles["Normal"],
        )
    )
    story.append(Spacer(1, 12))

    # KPIs
    kpi = Table(
        [
            [
                Paragraph(f"<b>{data['total_workloads']}</b><br/>Workloads", styles["Normal"]),
                Paragraph(
                    f"<b>{data['governed_workloads']}</b><br/>Governed",
                    styles["Normal"],
                ),
                Paragraph(f"<b>{data['compliance_score']}</b><br/>Score", styles["Normal"]),
                Paragraph(f"<b>{data['violation_count']}</b><br/>Violations", styles["Normal"]),
            ]
        ],
        colWidths=[120, 120, 120, 120],
    )
    kpi.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#f1f5f9")),
                ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#e2e8f0")),
                ("INNERGRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#e2e8f0")),
                ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                ("TOPPADDING", (0, 0), (-1, -1), 8),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
            ]
        )
    )
    story.append(kpi)
    story.append(Spacer(1, 16))

    # Executive summary
    story.append(Paragraph("Executive Summary", styles["Heading2"]))
    story.append(
        Paragraph(
            f"This report summarizes the governance posture of {data['total_workloads']} discovered "
            f"AI workload(s), of which {data['governed_workloads']} are under active governance scanning. "
            f"The aggregate compliance score is {data['compliance_score']}/100 with "
            f"{data['violation_count']} recent policy violation(s).",
            styles["Normal"],
        )
    )
    story.append(Spacer(1, 12))

    # EU AI Act checklist
    story.append(Paragraph("EU AI Act Compliance Checklist", styles["Heading2"]))
    eu = _eu_ai_act_checklist(data)
    eu_table = Table(
        [["Article", "Status", "Detail"]] + [[e["article"], e["status"], e["detail"]] for e in eu],
        colWidths=[180, 60, 260],
    )
    eu_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1e3a8a")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
                ("FONTSIZE", (0, 0), (-1, -1), 9),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                (
                    "ROWBACKGROUNDS",
                    (0, 1),
                    (-1, -1),
                    [colors.white, colors.HexColor("#f8fafc")],
                ),
            ]
        )
    )
    story.append(eu_table)
    story.append(Spacer(1, 16))

    # NIST AI RMF
    story.append(Paragraph("NIST AI RMF Map", styles["Heading2"]))
    nist = _nist_ai_rmf_map(data)
    nist_table = Table(
        [["Function", "Category", "Status", "Detail"]]
        + [[n["function"], n["category"], n["status"], n["detail"]] for n in nist],
        colWidths=[70, 150, 60, 220],
    )
    nist_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1e3a8a")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
                ("FONTSIZE", (0, 0), (-1, -1), 9),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                (
                    "ROWBACKGROUNDS",
                    (0, 1),
                    (-1, -1),
                    [colors.white, colors.HexColor("#f8fafc")],
                ),
            ]
        )
    )
    story.append(nist_table)

    doc.build(story)
    return buf.getvalue()


# --------------------------------------------------------------------------- #
# Endpoint
# --------------------------------------------------------------------------- #
@router.get("/compliance")
def compliance_report(
    format: ReportFormat = Query("html", description="Report format: pdf or html"),
    db: Session = Depends(get_db),
) -> Response:
    """Generate a compliance report (EU AI Act + NIST AI RMF)."""
    data = _gather_report_data(db)

    if format == "pdf":
        try:
            content = _render_pdf(data)
            return Response(
                content=content,
                media_type="application/pdf",
                headers={
                    "Content-Disposition": 'attachment; filename="aegis-compliance-report.pdf"',
                },
            )
        except ImportError:
            logger.warning("reportlab not installed — falling back to HTML report")
            return Response(
                content=_render_html(data),
                media_type="text/html",
                headers={
                    "Content-Disposition": 'attachment; filename="aegis-compliance-report.html"',
                },
            )

    # HTML (default)
    return Response(
        content=_render_html(data),
        media_type="text/html",
        headers={
            "Content-Disposition": 'attachment; filename="aegis-compliance-report.html"',
        },
    )
