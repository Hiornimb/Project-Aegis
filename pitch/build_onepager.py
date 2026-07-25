"""Build Project Aegis — Executive One-Pager (OnePager.pdf).

A single A4 page with all highlights for busy executives.
Run:  python3 pitch/build_onepager.py
"""

from __future__ import annotations

from pathlib import Path

from reportlab.lib.colors import HexColor
from reportlab.pdfgen import canvas
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.enums import TA_LEFT, TA_CENTER, TA_JUSTIFY
from reportlab.lib.pagesizes import A4

BG = HexColor("#0b1020")
PANEL = HexColor("#121a33")
PANEL2 = HexColor("#10182f")
BORDER = HexColor("#243049")
ACCENT = HexColor("#3b82f6")
ACCENT2 = HexColor("#60a5fa")
OK = HexColor("#22c55e")
WARN = HexColor("#f59e0b")
BAD = HexColor("#ef4444")
INK = HexColor("#e8edf7")
MUTED = HexColor("#8a97b4")
FAINT = HexColor("#5c6788")

ROOT = Path(__file__).resolve().parent
ASSETS = ROOT / "assets"
OUT = ROOT.parent / "OnePager.pdf"

FONT = "DejaVu"
FONT_B = "DejaVu-B"
FONT_I = "DejaVu-I"
try:
    pdfmetrics.registerFont(TTFont(FONT, "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"))
    pdfmetrics.registerFont(TTFont(FONT_B, "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"))
    pdfmetrics.registerFont(TTFont(FONT_I, "/usr/share/fonts/truetype/dejavu/DejaVuSans-Oblique.ttf"))
except Exception:
    FONT = FONT_B = FONT_I = "Helvetica"

PAGE_W, PAGE_H = A4  # 595 x 842


def _img(name):
    return str(ASSETS / name)


def main():
    c = canvas.Canvas(str(OUT), pagesize=A4)

    # background
    c.setFillColor(BG)
    c.rect(0, 0, PAGE_W, PAGE_H, fill=1, stroke=0)
    # top ribbon
    c.setFillColor(ACCENT)
    c.rect(0, PAGE_H - 6, PAGE_W, 6, fill=1, stroke=0)

    M = 32  # margin

    def panel(x, y, w, h, fc=PANEL, ec=BORDER, r=7, lw=1.0):
        c.setFillColor(fc)
        c.setStrokeColor(ec)
        c.setLineWidth(lw)
        c.roundRect(x, y, w, h, r, fill=1, stroke=1)

    def text(x, y, s, size=9, color=INK, font=FONT, anchor="left"):
        c.setFillColor(color)
        c.setFont(font, size)
        if anchor == "left":
            c.drawString(x, y, s)
        elif anchor == "center":
            c.drawCentredString(x, y, s)
        elif anchor == "right":
            c.drawRightString(x, y, s)

    def wrap(x, y, w, s, size=8.5, color=INK, font=FONT, leading=11, align=TA_LEFT):
        st = ParagraphStyle("p", fontName=font, fontSize=size, leading=leading,
                            textColor=color, alignment=align)
        p = Paragraph(s, st)
        _, ph = p.wrap(w, 9000)
        p.drawOn(c, x, y - ph)
        return ph

    def bar(x, y, w, h=2.5, color=ACCENT):
        c.setFillColor(color)
        c.roundRect(x, y, w, h, 1, fill=1, stroke=0)

    # ---------------- HEADER ----------------
    c.drawImage(_img("aegis_logo.png"), M, PAGE_H - 78, width=46, height=46, mask="auto")
    text(M + 56, PAGE_H - 44, "PROJECT AEGIS", size=20, color=INK, font=FONT_B)
    text(M + 56, PAGE_H - 60, "End-to-End AI Governance Platform", size=10.5,
         color=ACCENT2, font=FONT)
    # right header meta
    text(PAGE_W - M, PAGE_H - 42, "EXECUTIVE ONE-PAGER", size=8.5,
         color=MUTED, font=FONT_B, anchor="right")
    text(PAGE_W - M, PAGE_H - 56, "CONFIDENTIAL  ·  © 2026 Hxeleon  ·  Apache-2.0",
         size=7.5, color=FAINT, font=FONT, anchor="right")

    # tagline band
    panel(M, PAGE_H - 96, PAGE_W - 2 * M, 26, fc=PANEL2, ec=ACCENT, r=6, lw=1.2)
    text(PAGE_W / 2, PAGE_H - 80,
         "Policy enforcement, ML-BOM provenance & tamper-evident audit for AI workloads on Kubernetes",
         size=9.5, color=INK, font=FONT_B, anchor="center")

    y_cursor = PAGE_H - 110

    # ---------------- THE PROBLEM ----------------
    panel(M, y_cursor - 64, PAGE_W - 2 * M, 64, fc=HexColor("#1a1020"), ec=BAD, r=7, lw=1.0)
    bar(M + 10, y_cursor - 12, PAGE_W - 2 * M - 20, color=BAD)
    text(M + 12, y_cursor - 20, "THE PROBLEM", size=9.5, color=BAD, font=FONT_B)
    wrap(M + 12, y_cursor - 30, PAGE_W - 2 * M - 24,
         "AI is shipping faster than governance can follow. <b>Shadow AI</b> runs ungoverned on Kubernetes, "
         "models have <b>no provenance</b> (no ML-BOM), audit logs are <b>tamperable</b>, and policy is bolted "
         "on after launch. EU AI Act fines reach <b>7% of global revenue</b> — point-in-time audits no longer suffice.",
         size=8.6, color=MUTED, leading=10.6, align=TA_JUSTIFY)
    y_cursor -= 74

    # ---------------- THE SOLUTION ----------------
    panel(M, y_cursor - 64, PAGE_W - 2 * M, 64, fc=HexColor("#0e2017"), ec=OK, r=7, lw=1.0)
    bar(M + 10, y_cursor - 12, PAGE_W - 2 * M - 20, color=OK)
    text(M + 12, y_cursor - 20, "THE SOLUTION", size=9.5, color=OK, font=FONT_B)
    wrap(M + 12, y_cursor - 30, PAGE_W - 2 * M - 24,
         "One governance plane — <b>discover → decide → prove</b>. <font color='#22c55e'>k8s-aibom</font> auto-detects "
         "every AI workload and emits a CycloneDX ML-BOM; <font color='#3b82f6'>OPA/Rego</font> enforces block / allow / "
         "mask in real time at the agent; every decision is chained into an "
         "<font color='#f59e0b'>HMAC-SHA256</font> tamper-evident audit log.",
         size=8.6, color=MUTED, leading=10.6, align=TA_JUSTIFY)
    y_cursor -= 74

    # ---------------- KEY METRICS ROW ----------------
    metrics = [("$6.6B", "TAM by 2030", ACCENT),
               ("~40%", "CAGR", OK),
               ("ML-BOM", "provenance", WARN),
               ("HMAC", "audit chain", ACCENT2),
               ("100%", "tests green", OK)]
    mw = (PAGE_W - 2 * M - 4 * 8) / 5
    for i, (big, lab, col) in enumerate(metrics):
        x = M + i * (mw + 8)
        panel(x, y_cursor - 52, mw, 52, fc=PANEL, ec=col, r=6, lw=1.0)
        text(x + mw / 2, y_cursor - 20, big, size=15, color=col, font=FONT_B, anchor="center")
        text(x + mw / 2, y_cursor - 34, lab, size=7, color=MUTED, font=FONT, anchor="center")
    y_cursor -= 60

    # ---------------- TWO COLUMNS: USP + TECH STACK ----------------
    col_w = (PAGE_W - 2 * M - 10) / 2
    col_h = 150
    # left: USP
    lx = M
    panel(lx, y_cursor - col_h, col_w, col_h, fc=PANEL, ec=ACCENT, r=7, lw=1.2)
    text(lx + 12, y_cursor - 18, "UNIQUE SELLING POINTS", size=9.5, color=ACCENT, font=FONT_B)
    bar(lx + 12, y_cursor - 23, col_w - 24, color=ACCENT)
    usps = [
        ("ML-BOM Bill of Materials", "CycloneDX 1.5 auto-generated by k8s-aibom — full model/dataset/framework provenance, zero manual entry.", OK),
        ("HMAC-SHA256 audit chain", "Every decision cryptographically chained; tampering any row breaks the chain at that point.", ACCENT2),
        ("Real-time agent enforcement", "governance-sdk guards every tool call; blocked actions never execute.", OK),
        ("Kubernetes-native discovery", "Admission-webhook-based workload detection — no agents to install on models.", ACCENT),
    ]
    uy = y_cursor - 36
    for t, d, col in usps:
        c.setFillColor(col)
        c.circle(lx + 18, uy + 2, 2.4, fill=1, stroke=0)
        text(lx + 26, uy, t, size=8.4, color=INK, font=FONT_B)
        wrap(lx + 26, uy - 2, col_w - 40, d, size=7.6, color=MUTED, leading=9.2)
        uy -= 27

    # right: tech stack
    rx = M + col_w + 10
    panel(rx, y_cursor - col_h, col_w, col_h, fc=PANEL, ec=OK, r=7, lw=1.2)
    text(rx + 12, y_cursor - 18, "TECH STACK", size=9.5, color=OK, font=FONT_B)
    bar(rx + 12, y_cursor - 23, col_w - 24, color=OK)
    tech = [
        ("Kubernetes", "Minikube/Kind + k8s-aibom controller", OK),
        ("FastAPI", "Python 3.11 · SQLAlchemy 2.x · Alembic", ACCENT),
        ("OPA / Rego", "Open Policy Agent · GitOps policy-as-code", WARN),
        ("PostgreSQL 16", "ML-BOM store + HMAC audit chain", ACCENT2),
        ("React + Vite", "Real-time governance dashboard", ACCENT),
        ("governance-sdk", "TypeScript guard for LangChain agents", OK),
    ]
    ty = y_cursor - 36
    for t, d, col in tech:
        c.setFillColor(col)
        c.circle(rx + 18, ty + 2, 2.4, fill=1, stroke=0)
        text(rx + 26, ty, t, size=8.2, color=INK, font=FONT_B)
        text(rx + 26 + 96, ty, d, size=7.6, color=MUTED, font=FONT)
        ty -= 19

    y_cursor -= col_h + 10

    # ---------------- COMPETITOR MATRIX (compact) ----------------
    cols = ["Capability", "Aegis", "Credo AI", "Holistic AI", "Lakera", "Manual"]
    rows = [
        ("ML-BOM provenance", "1", "0", "0", "0", "0"),
        ("HMAC tamper-evident audit", "1", "0", "0", "0", "0"),
        ("Real-time agent enforcement", "1", "0", "0", "1", "0"),
        ("Kubernetes-native discovery", "1", "0", "0", "0", "0"),
        ("OPA / Rego policy-as-code", "1", "0", "0", "0", "0"),
    ]
    cw = [148, 62, 64, 64, 62, 56]  # sums ~456 within col_w
    table_w = sum(cw)
    tx0 = M
    th = 16
    # header
    cx = tx0
    for j, name in enumerate(cols):
        fc = ACCENT if j == 1 else PANEL2
        panel(cx, y_cursor - th, cw[j] - 3, th - 2, fc=fc, ec=BORDER, r=4, lw=0.8)
        tc = INK if j == 1 else MUTED
        fn = FONT_B if j <= 1 else FONT
        text(cx + (cw[j] - 3) / 2, y_cursor - th + 5, name, size=7, color=tc,
             font=fn, anchor="center")
        cx += cw[j]
    # body
    for i, row in enumerate(rows):
        cx = tx0
        ry = y_cursor - (i + 2) * th + 2
        for j, val in enumerate(row):
            fc = PANEL if j == 1 else (PANEL2 if j == 0 else HexColor("#0e1326"))
            panel(cx, ry, cw[j] - 3, th - 2, fc=fc, ec=BORDER, r=3, lw=0.6)
            if j == 0:
                text(cx + 7, ry + 5, val, size=7, color=INK, font=FONT)
            else:
                if val == "1":
                    c.setFillColor(OK)
                    c.circle(cx + (cw[j] - 3) / 2, ry + (th - 2) / 2 - 1, 4.5, fill=1, stroke=0)
                    c.setFillColor(BG)
                    c.setFont(FONT_B, 6)
                    c.drawCentredString(cx + (cw[j] - 3) / 2, ry + (th - 2) / 2 - 3, "✓")
                else:
                    c.setFillColor(FAINT)
                    c.setFont(FONT, 8)
                    c.drawCentredString(cx + (cw[j] - 3) / 2, ry + (th - 2) / 2 - 3, "—")
            cx += cw[j]
    y_cursor -= th * (len(rows) + 1) + 8

    # ---------------- WHY ACQUIRE ----------------
    panel(M, y_cursor - 86, PAGE_W - 2 * M, 86, fc=HexColor("#0f1c3a"), ec=ACCENT, r=7, lw=1.2)
    text(M + 12, y_cursor - 18, "WHY ACQUIRE — DAY-ONE BENEFIT", size=9.5,
         color=ACCENT, font=FONT_B)
    bar(M + 12, y_cursor - 23, PAGE_W - 2 * M - 24, color=ACCENT)
    benefits = [
        ("Governance moat", "Only platform combining ML-BOM provenance + HMAC audit — defensible, regulator-friendly IP."),
        ("6–9 months saved", "Working, tested, deployable platform absorbed instantly — single Docker/Helm command."),
        ("Compliance revenue unlock", "Turnkey EU AI Act / NIST RMF / ISO 42001 evidence opens upsell into every regulated deal."),
        ("Open & embeddable", "Built on OpenA2A, OPA, CycloneDX — plugs into the buyer's K8s stack with zero lock-in."),
    ]
    by = y_cursor - 34
    half = (PAGE_W - 2 * M - 24) / 2
    for i, (t, d) in enumerate(benefits):
        cc = i % 2
        rr = i // 2
        bx = M + 12 + cc * half
        bdy = by - rr * 24
        c.setFillColor(ACCENT2)
        c.circle(bx + 3, bdy + 2, 2.2, fill=1, stroke=0)
        text(bx + 10, bdy, t, size=8, color=INK, font=FONT_B)
        wrap(bx + 10, bdy - 1, half - 16, d, size=7.4, color=MUTED, leading=8.8)
    y_cursor -= 96

    # ---------------- CTA FOOTER ----------------
    panel(M, M + 12, PAGE_W - 2 * M, 34, fc=PANEL2, ec=OK, r=6, lw=1.0)
    text(PAGE_W / 2, M + 36, "Live demo · Helm chart · Swagger docs · compliance reports",
         size=8.5, color=OK, font=FONT_B, anchor="center")
    text(PAGE_W / 2, M + 22, "ML-BOM Provenance   ·   HMAC Audit Chain   ·   OPA Policy-as-Code   ·   Kubernetes-Native",
         size=7.5, color=MUTED, font=FONT, anchor="center")

    c.showPage()
    c.save()
    print(f"Wrote {OUT}  ({OUT.stat().st_size/1024:.1f} KB, 1 page)")


if __name__ == "__main__":
    main()
