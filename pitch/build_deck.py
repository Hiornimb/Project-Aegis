"""Build Project Aegis — Value Proposition Pitch Deck (PitchDeck.pdf).

12-slide 16:9 deck, dark theme matching the dashboard brand palette.
Run:  python3 pitch/build_deck.py
"""

from __future__ import annotations

from pathlib import Path

from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import landscape
from reportlab.pdfgen import canvas
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.enums import TA_LEFT, TA_CENTER

# --------------------------------------------------------------------------- #
# brand palette
# --------------------------------------------------------------------------- #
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
OUT = ROOT.parent / "PitchDeck.pdf"

# 16:9 page
PAGE_W, PAGE_H = 960, 540  # points (13.33 x 7.5 in)

# --------------------------------------------------------------------------- #
# fonts
# --------------------------------------------------------------------------- #
FONT = "DejaVu"
FONT_B = "DejaVu-B"
FONT_I = "DejaVu-I"
try:
    pdfmetrics.registerFont(TTFont(FONT, "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"))
    pdfmetrics.registerFont(TTFont(FONT_B, "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"))
    pdfmetrics.registerFont(TTFont(FONT_I, "/usr/share/fonts/truetype/dejavu/DejaVuSans-Oblique.ttf"))
except Exception:
    FONT = FONT_B = FONT_I = "Helvetica"


def _img(name: str) -> str:
    return str(ASSETS / name)


# --------------------------------------------------------------------------- #
# Slide rendering helpers
# --------------------------------------------------------------------------- #
class Deck:
    def __init__(self, path: Path):
        self.c = canvas.Canvas(str(path), pagesize=(PAGE_W, PAGE_H))
        self.n = 0

    # -- primitives --------------------------------------------------------- #
    def _bg(self):
        self.c.setFillColor(BG)
        self.c.rect(0, 0, PAGE_W, PAGE_H, fill=1, stroke=0)

    def _panel(self, x, y, w, h, fc=PANEL, ec=BORDER, r=10, lw=1.2):
        self.c.setFillColor(fc)
        self.c.setStrokeColor(ec)
        self.c.setLineWidth(lw)
        self.c.roundRect(x, y, w, h, r, fill=1, stroke=1)

    def _accent_bar(self, x, y, w=4, h=26, color=ACCENT):
        self.c.setFillColor(color)
        self.c.roundRect(x, y, w, h, 2, fill=1, stroke=0)

    def _text(self, x, y, s, size=12, color=INK, font=FONT, anchor="left"):
        self.c.setFillColor(color)
        self.c.setFont(font, size)
        if anchor == "left":
            self.c.drawString(x, y, s)
        elif anchor == "center":
            self.c.drawCentredString(x, y, s)
        elif anchor == "right":
            self.c.drawRightString(x, y, s)

    def _wrap(self, x, y, w, s, size=11, color=INK, font=FONT, leading=15, align=TA_LEFT):
        st = ParagraphStyle("p", fontName=font, fontSize=size, leading=leading,
                            textColor=color, alignment=align)
        p = Paragraph(s, st)
        pw, ph = p.wrap(w, 9000)
        p.drawOn(self.c, x, y - ph)
        return ph

    # -- chrome ------------------------------------------------------------- #
    def header(self, kicker, title, color=ACCENT):
        self._bg()
        # top accent ribbon
        self.c.setFillColor(color)
        self.c.rect(0, PAGE_H - 6, PAGE_W, 6, fill=1, stroke=0)
        self._text(48, PAGE_H - 52, kicker.upper(), size=11.5, color=color,
                   font=FONT_B)
        self._accent_bar(44, PAGE_H - 84, h=26, color=color)
        self._text(58, PAGE_H - 78, title, size=25, color=INK, font=FONT_B)

    def footer(self):
        self.c.setFillColor(FAINT)
        self.c.setFont(FONT, 8.5)
        self.c.drawString(48, 22, "Project Aegis  ·  End-to-End AI Governance")
        self.c.drawCentredString(PAGE_W / 2, 22, "CONFIDENTIAL")
        self.c.drawRightString(PAGE_W - 48, 22, f"{self.n:02d} / 12")

    def newpage(self):
        self.c.showPage()

    def save(self):
        self.c.save()

    # ------------------------------------------------------------------ #
    # SLIDES
    # ------------------------------------------------------------------ #
    def slide_cover(self):
        self._bg()
        self.n = 1
        # decorative diagonal accents
        self.c.setFillColor(PANEL2)
        self.c.rect(0, 0, PAGE_W, 220, fill=1, stroke=0)
        self.c.setFillColor(HexColor("#0d1530"))
        self.c.rect(0, PAGE_H - 150, PAGE_W, 150, fill=1, stroke=0)

        # logo
        self.c.drawImage(_img("aegis_logo.png"), 400, 270,
                         width=160, height=160, mask="auto")

        self._text(PAGE_W / 2, 232, "PROJECT AEGIS", size=46,
                   color=INK, font=FONT_B, anchor="center")
        self._text(PAGE_W / 2, 200, "End-to-End AI Governance Platform",
                   size=17, color=ACCENT2, font=FONT, anchor="center")

        # tagline pills
        pills = ["ML-BOM Bill of Materials", "HMAC Audit Chain",
                 "OPA Policy-as-Code", "Kubernetes-Native"]
        px = PAGE_W / 2 - 320
        for p in pills:
            tw = self.c.stringWidth(p, FONT, 10.5) + 26
            self._panel(px, 150, tw, 26, fc=PANEL, ec=BORDER, r=13, lw=1)
            self._text(px + tw / 2, 158, p, size=10.5, color=ACCENT2,
                       font=FONT_B, anchor="center")
            px += tw + 12

        self._text(PAGE_W / 2, 96,
                   "Policy enforcement, provenance tracking & tamper-evident audit for AI workloads on Kubernetes",
                   size=12.5, color=MUTED, font=FONT_I, anchor="center")
        self._text(PAGE_W / 2, 56, "Value Proposition Deck  ·  2026",
                   size=11, color=FAINT, font=FONT, anchor="center")
        self._text(PAGE_W - 48, 32, "© 2026 Hxeleon", size=9, color=FAINT,
                   font=FONT, anchor="right")
        self.newpage()

    def slide_problem(self):
        self.n = 2
        self.header("The Problem", "AI is shipping faster than governance can follow")
        cards = [
            ("Shadow AI everywhere", BAD,
             "Teams deploy LLMs and inference servers on Kubernetes with <b>no inventory</b> and no policy. Most are invisible to security & compliance teams."),
            ("Untraceable provenance", WARN,
             "No Machine-Learning Bill of Materials means models, datasets and versions are <b>unknowable</b> — a blind spot for regulators and auditors."),
            ("Audit logs can be tampered", BAD,
             "Plain-text logs offer <b>no integrity guarantee</b>. A breached or curious insider can rewrite history undetected."),
            ("Policy as afterthought", WARN,
             "Governance is bolted on after launch. <b>No real-time enforcement</b> — agents run first, controls are retrofitted later."),
            ("Fragmented tooling", MUTED,
             "Scanning, policy, audit and alerting live in <b>separate silos</b>. No single plane unifies discovery → decision → evidence."),
            ("Regulatory pressure mounting", WARN,
             "EU AI Act, NIST AI RMF and ISO 42001 demand <b>demonstrable, continuous</b> control — point-in-time audits no longer suffice."),
        ]
        cw, ch = 274, 132
        gx, gy = 30, 36
        x0 = (PAGE_W - (3 * cw + 2 * gx)) / 2
        y0 = 80
        for i, (t, col, body) in enumerate(cards):
            r, cc = divmod(i, 3)
            x = x0 + cc * (cw + gx)
            y = y0 + (1 - r) * (ch + gy)
            self._panel(x, y, cw, ch, fc=PANEL, ec=BORDER, r=12)
            self._accent_bar(x + 14, y + ch - 30, w=cw - 28, h=3, color=col)
            self._text(x + 16, y + ch - 28, t, size=13.5, color=INK, font=FONT_B)
            self._wrap(x + 16, y + ch - 48, cw - 32, body, size=9.6,
                       color=MUTED, leading=12.6)
        self._text(PAGE_W / 2, 50,
                   "The cost of inaction: fines up to 7% of global revenue (EU AI Act) + unquantifiable model-risk exposure",
                   size=11, color=WARN, font=FONT_I, anchor="center")
        self.footer()
        self.newpage()

    def slide_solution(self):
        self.n = 3
        self.header("The Solution", "One governance plane: discover → decide → prove")
        # diagram
        self.c.drawImage(_img("solution_diagram.png"), 44, 70,
                         width=PAGE_W - 88, height=300, mask="auto")
        # three pillar captions
        pillars = [("DISCOVER", "k8s-aibom auto-detects every AI workload and emits a CycloneDX ML-BOM", OK),
                   ("DECIDE", "OPA/Rego policies enforce block / allow / mask in real time at the agent", ACCENT),
                   ("PROVE", "HMAC-SHA256 hash-chain audit log delivers tamper-evident evidence on demand", WARN)]
        pw = (PAGE_W - 96 - 40) / 3
        for i, (t, b, col) in enumerate(pillars):
            x = 48 + i * (pw + 20)
            self._panel(x, 30, pw, 32, fc=PANEL2, ec=col, r=8, lw=1.2)
            self._text(x + 12, 42, t, size=10.5, color=col, font=FONT_B)
            self._text(x + self.c.stringWidth(t, FONT_B, 10.5) + 22, 42,
                       b, size=9, color=MUTED, font=FONT)
        self.footer()
        self.newpage()

    def slide_how_it_works(self):
        self.n = 4
        self.header("How It Works", "From cluster to evidence in seven steps")
        steps = [
            ("1", "Discover", "k8s-aibom controller scans the cluster and emits ML-BOM documents for every AI workload."),
            ("2", "Ingest", "ML-BOMs hit the FastAPI webhook, are validated (CycloneDX) and stored in PostgreSQL."),
            ("3", "Scan", "An OpenA2A review runs automatically, producing a governance score + recommendations."),
            ("4", "Evaluate", "Policy engine resolves block / allow / mask per model against active Rego rules."),
            ("5", "Enforce", "governance-sdk guards every agent tool call; blocked actions never execute."),
            ("6", "Audit", "Each decision is appended to an HMAC-SHA256 hash-chain — tamper-evident by construction."),
            ("7", "Alert", "Violations, shadow-AI and low scores push to Slack + Email in real time."),
        ]
        sw = (PAGE_W - 96 - 6 * 14) / 7
        x0 = 48
        y = 150
        for i, (num, t, b) in enumerate(steps):
            x = x0 + i * (sw + 14)
            # number circle
            self.c.setFillColor(ACCENT)
            self.c.circle(x + sw / 2, y + 150, 18, fill=1, stroke=0)
            self._text(x + sw / 2, y + 145, num, size=15, color=INK,
                       font=FONT_B, anchor="center")
            # card
            self._panel(x, y, sw, 130, fc=PANEL, ec=BORDER, r=10)
            self._text(x + sw / 2, y + 100, t, size=11.5, color=ACCENT2,
                       font=FONT_B, anchor="center")
            self._wrap(x + 8, y + 88, sw - 16, b, size=8.4, color=MUTED,
                       leading=10.8, align=TA_CENTER)
            # connector arrow
            if i < 6:
                self.c.setStrokeColor(ACCENT)
                self.c.setFillColor(ACCENT)
                self.c.setLineWidth(1.6)
                ax = x + sw + 2
                ay = y + 65
                self.c.line(ax, ay, ax + 10, ay)
                self.c.setLineWidth(1)
                p = self.c.beginPath()
                p.moveTo(ax + 11, ay)
                p.lineTo(ax + 7, ay + 3)
                p.lineTo(ax + 7, ay - 3)
                p.close()
                self.c.drawPath(p, fill=1, stroke=0)
        self._panel(48, 70, PAGE_W - 96, 58, fc=PANEL2, ec=ACCENT, r=10, lw=1.2)
        self._wrap(64, 112, PAGE_W - 128,
                   "<b>One unifying loop:</b>  discovery feeds policy, policy feeds enforcement, "
                   "enforcement feeds audit, audit feeds alerts — and policy changes stream back to "
                   "agents instantly over the <font color='#3b82f6'>/ws/policy-sync</font> WebSocket.",
                   size=10.5, color=INK, leading=14)
        self.footer()
        self.newpage()

    def slide_tech_stack(self):
        self.n = 5
        self.header("Tech Stack", "Battle-tested, cloud-native, policy-as-code")
        layers = [
            ("Kubernetes", "Minikube / Kind + k8s-aibom controller", "Workload discovery & ML-BOM emission via admission webhook", OK),
            ("FastAPI", "Python 3.11 · SQLAlchemy 2.x · Alembic", "Policy engine, scan orchestration, WebSocket sync, audit signing", ACCENT),
            ("OPA / Rego", "Open Policy Agent · GitOps loaded rules", "Declarative block / allow / mask decisions, version-controlled", WARN),
            ("PostgreSQL", "v16 · stateful on K8s", "ML-BOM store, scan results, policies, HMAC audit chain", ACCENT2),
            ("React + Vite", "React 19 · Tailwind 4 · Recharts 3", "Real-time governance dashboard, score trends, policy editor", ACCENT),
            ("governance-sdk", "TypeScript 5 · LangChain guard", "In-agent enforcement + WebSocket policy re-init", OK),
        ]
        cw, ch = 282, 124
        gx, gy = 22, 22
        x0 = (PAGE_W - (2 * cw + gx)) / 2
        y0 = 86
        for i, (name, sub, desc, col) in enumerate(layers):
            r, cc = divmod(i, 2)
            x = x0 + cc * (cw + gx)
            y = y0 + (1 - r) * (ch + gy)
            self._panel(x, y, cw, ch, fc=PANEL, ec=BORDER, r=12)
            self._accent_bar(x + 14, y + ch - 30, h=22, color=col)
            self._text(x + 26, y + ch - 26, name, size=15, color=INK, font=FONT_B)
            self._text(x + 26, y + ch - 46, sub, size=9, color=col, font=FONT)
            self._wrap(x + 16, y + ch - 62, cw - 32, desc, size=9.4,
                       color=MUTED, leading=12)
        self._text(PAGE_W / 2, 54,
                   "Single-container deploy (Docker / Render / Helm)  ·  in-memory SQLite for tests  ·  Prometheus + Grafana out of the box",
                   size=9.6, color=FAINT, font=FONT, anchor="center")
        self.footer()
        self.newpage()

    def slide_usp(self):
        self.n = 6
        self.header("Unique Selling Proposition", "ML-BOM + HMAC audit: provenance and proof, built in")
        # left: ML-BOM
        lx = 48
        lw = (PAGE_W - 96 - 28) / 2
        self._panel(lx, 70, lw, 360, fc=PANEL, ec=OK, r=14, lw=1.6)
        self._panel(lx, 388, lw, 42, fc=HexColor("#0e2017"), ec=OK, r=0, lw=0)
        self.c.setFillColor(OK)
        self.c.setFont(FONT_B, 15)
        self.c.drawString(lx + 18, 402, "ML-BOM  ·  Machine-Learning Bill of Materials")
        ml = [
            "CycloneDX 1.5 standard — models, datasets, frameworks, versions",
            "Auto-generated by the k8s-aibom controller — zero manual entry",
            "Stored, queryable, diff-able across releases",
            "Drives shadow-AI detection: ungoverned workloads flagged instantly",
            "Feeds compliance reports (PDF / HTML) for auditors on demand",
        ]
        yy = 366
        for m in ml:
            self.c.setFillColor(OK)
            self.c.circle(lx + 24, yy + 3, 2.6, fill=1, stroke=0)
            self._wrap(lx + 36, yy + 8, lw - 54, m, size=10.5, color=INK,
                       leading=13.4)
            yy -= 30
        self._panel(lx + 16, 86, lw - 32, 30, fc=HexColor("#0e2017"), ec=OK, r=8, lw=1)
        self._text(lx + lw / 2, 96, "Industry-first: full AI component provenance on K8s",
                   size=9.6, color=OK, font=FONT_B, anchor="center")

        # right: HMAC audit
        rx = lx + lw + 28
        self._panel(rx, 70, lw, 360, fc=PANEL, ec=ACCENT, r=14, lw=1.6)
        self._panel(rx, 388, lw, 42, fc=HexColor("#0f1c3a"), ec=ACCENT, r=0, lw=0)
        self.c.setFillColor(ACCENT2)
        self.c.setFont(FONT_B, 15)
        self.c.drawString(rx + 18, 402, "HMAC-SHA256  ·  Tamper-Evident Audit Chain")
        hm = [
            "Every event chained:  hmac = HMAC(secret, prev || entry)",
            "Secret lives only on the backend — agents submit raw events",
            "DELETE / reorder / edit any row → chain breaks at that point",
            "One-call verification:  GET /api/audit/logs?chain_verify=true",
            "Cryptographic evidence regulators and auditors can trust",
        ]
        yy = 366
        for m in hm:
            self.c.setFillColor(ACCENT)
            self.c.circle(rx + 24, yy + 3, 2.6, fill=1, stroke=0)
            self._wrap(rx + 36, yy + 8, lw - 54, m, size=10.5, color=INK,
                       leading=13.4)
            yy -= 30
        self._panel(rx + 16, 86, lw - 32, 30, fc=HexColor("#0f1c3a"), ec=ACCENT, r=8, lw=1)
        self._text(rx + lw / 2, 96, "No competitor chains decisions cryptographically",
                   size=9.6, color=ACCENT2, font=FONT_B, anchor="center")
        self.footer()
        self.newpage()

    def slide_market(self):
        self.n = 7
        self.header("Market Opportunity", "A $6.6B market growing ~40% a year")
        self.c.drawImage(_img("market_chart.png"), 44, 130,
                         width=PAGE_W - 88, height=294, mask="auto")
        stats = [("$6.6B", "Global TAM by 2030", ACCENT),
                 ("$2.0B", "Serviceable SAM by 2030", ACCENT2),
                 ("~40%", "CAGR through 2030", OK),
                 ("3 forces", "EU AI Act · NIST RMF · ISO 42001", WARN)]
        sw = (PAGE_W - 96 - 3 * 16) / 4
        for i, (big, lab, col) in enumerate(stats):
            x = 48 + i * (sw + 16)
            self._panel(x, 64, sw, 56, fc=PANEL2, ec=col, r=10, lw=1.2)
            self._text(x + sw / 2, 96, big, size=18, color=col,
                       font=FONT_B, anchor="center")
            self._text(x + sw / 2, 78, lab, size=8.6, color=MUTED,
                       font=FONT, anchor="center")
        self.footer()
        self.newpage()

    def slide_competitors(self):
        self.n = 8
        self.header("Competitive Landscape", "Only Aegis unifies discovery, enforcement and proof")
        cols = ["Capability", "Aegis", "Credo AI", "Holistic AI", "Lakera", "Manual / SIEM"]
        rows = [
            ("ML-BOM provenance (CycloneDX)", "1", "0", "0", "0", "0"),
            ("HMAC tamper-evident audit", "1", "0", "0", "0", "0"),
            ("Real-time agent enforcement", "1", "0", "0", "1", "0"),
            ("Kubernetes-native discovery", "1", "0", "0", "0", "0"),
            ("OPA / Rego policy-as-code", "1", "0", "0", "0", "0"),
            ("Open-source SDK for agents", "1", "0", "0", "0", "0"),
            ("Compliance reports (PDF/HTML)", "1", "1", "1", "0", "0"),
        ]
        x0 = 48
        y0 = 408
        cw = [210, 132, 122, 116, 110, 130]  # col widths
        rh = 44
        # header row
        cx = x0
        for j, (name, w) in enumerate(zip(cols, cw)):
            fc = ACCENT if j == 1 else PANEL2
            self._panel(cx, y0, w - 6, rh - 4, fc=fc, ec=BORDER, r=8, lw=1)
            tc = INK if j == 1 else MUTED
            fn = FONT_B if j <= 1 else FONT
            self._text(cx + (w - 6) / 2, y0 + 14, name, size=10.5, color=tc,
                       font=fn, anchor="center")
            cx += w
        # body
        for i, row in enumerate(rows):
            cx = x0
            ry = y0 - (i + 1) * (rh - 4)
            for j, (val, w) in enumerate(zip(row, cw)):
                fc = PANEL if j == 1 else (PANEL2 if j == 0 else HexColor("#0e1326"))
                self._panel(cx, ry, w - 6, rh - 8, fc=fc, ec=BORDER, r=6, lw=0.8)
                if j == 0:
                    self._text(cx + 12, ry + 11, val, size=9.6, color=INK, font=FONT)
                else:
                    if val == "1":
                        self.c.setFillColor(OK)
                        self.c.circle(cx + (w - 6) / 2, ry + (rh - 8) / 2 - 2,
                                      7, fill=1, stroke=0)
                        self.c.setFillColor(BG)
                        self.c.setFont(FONT_B, 9)
                        self.c.drawCentredString(cx + (w - 6) / 2,
                                                 ry + (rh - 8) / 2 - 5, "✓")
                    else:
                        self.c.setFillColor(FAINT)
                        self.c.setFont(FONT, 11)
                        self.c.drawCentredString(cx + (w - 6) / 2,
                                                 ry + (rh - 8) / 2 - 4, "—")
                cx += w
        self._text(PAGE_W / 2, 44,
                   "Aegis is the only platform combining Kubernetes-native discovery, "
                   "agent-level enforcement, and cryptographic audit in one open plane.",
                   size=9.8, color=ACCENT2, font=FONT_I, anchor="center")
        self.footer()
        self.newpage()

    def slide_dashboard(self):
        self.n = 9
        self.header("Live Governance Dashboard", "Real-time visibility, not quarterly snapshots")
        # dashboard screenshot (landscape crop, aspect ~1.21)
        self.c.drawImage(_img("dashboard_top.png"), 250, 74,
                         width=460, height=378, mask="auto")
        # left feature list
        self._panel(48, 74, 168, 378, fc=PANEL, ec=BORDER, r=12)
        feats = [
            ("Score card", OK),
            ("7-day trend", ACCENT),
            ("Workload table", ACCENT2),
            ("Violations feed", BAD),
            ("Audit badges", WARN),
            ("Policy editor", OK),
        ]
        yy = 436
        for t, col in feats:
            self.c.setFillColor(col)
            self.c.circle(62, yy + 3, 3.2, fill=1, stroke=0)
            self._text(74, yy, t, size=11, color=INK, font=FONT_B)
            yy -= 24
        self._panel(738, 74, 174, 378, fc=PANEL, ec=ACCENT, r=12)
        self._text(825, 420, "REAL-TIME", size=11, color=ACCENT,
                   font=FONT_B, anchor="center")
        self._wrap(752, 402, 146,
                   "Dashboard, audit log and agents all subscribe to the same "
                   "<font color='#3b82f6'>/ws/policy-sync</font> WebSocket — policy "
                   "changes propagate in milliseconds, no refresh required.",
                   size=10, color=INK, leading=13.2, align=TA_CENTER)
        self._panel(752, 88, 146, 34, fc=PANEL2, ec=OK, r=8, lw=1)
        self._text(825, 100, "Live demo available",
                   size=9.4, color=OK, font=FONT_B, anchor="center")
        self.footer()
        self.newpage()

    def slide_traction(self):
        self.n = 10
        self.header("Traction & Roadmap", "Working platform today, enterprise features next")
        # traction metrics
        metrics = [("8", "API surfaces shipped", OK),
                   ("40+", "integration tests passing", ACCENT),
                   ("1-cmd", "Docker / Helm deploy", ACCENT2),
                   ("100%", "test suite green", OK)]
        sw = (PAGE_W - 96 - 3 * 16) / 4
        for i, (big, lab, col) in enumerate(metrics):
            x = 48 + i * (sw + 16)
            self._panel(x, 360, sw, 70, fc=PANEL, ec=col, r=10, lw=1.2)
            self._text(x + sw / 2, 402, big, size=24, color=col,
                       font=FONT_B, anchor="center")
            self._text(x + sw / 2, 380, lab, size=9, color=MUTED,
                       font=FONT, anchor="center")
        # timeline
        self._text(48, 330, "ROADMAP", size=11, color=ACCENT, font=FONT_B)
        self.c.setStrokeColor(BORDER)
        self.c.setLineWidth(2)
        self.c.line(60, 300, PAGE_W - 60, 300)
        phases = [
            (90, "DONE", "Core platform", "FastAPI + ML-BOM + policies + audit", OK),
            (300, "DONE", "Production readiness", "OPA, HITL, Prometheus, Helm, CI/CD", OK),
            (510, "NOW", "Demo & metrics", "Seeded data, dashboard, walkthrough", ACCENT),
            (720, "NEXT", "Enterprise", "RBAC, SSO/SAML, multi-cluster, SOC2", WARN),
        ]
        for x, tag, t, d, col in phases:
            self.c.setFillColor(col)
            self.c.circle(x, 300, 8, fill=1, stroke=0)
            self.c.setFillColor(BG)
            self.c.setStrokeColor(col)
            self.c.setLineWidth(1.6)
            self.c.circle(x, 300, 4, fill=1, stroke=1)
            self._panel(x - 95, 140, 190, 120, fc=PANEL, ec=col, r=10, lw=1.2)
            self._text(x, 234, tag, size=9.5, color=col, font=FONT_B, anchor="center")
            self._text(x, 214, t, size=12, color=INK, font=FONT_B, anchor="center")
            self._wrap(x - 82, 206, 164, d, size=8.8, color=MUTED,
                       leading=11, align=TA_CENTER)
            self.c.setStrokeColor(BORDER)
            self.c.setLineWidth(1)
            self.c.line(x, 300, x, 262)
        self.footer()
        self.newpage()

    def slide_acquisition(self):
        self.n = 11
        self.header("Acquisition Benefit", "What the acquirer gains on day one")
        benefits = [
            ("Governance moat", ACCENT,
             "Day-1 differentiation: only platform with ML-BOM provenance <b>and</b> HMAC audit — defensible IP and a story regulators love."),
            ("Accelerated time-to-market", OK,
             "A working, tested, deployable platform — <b>6–9 months</b> of engineering and a hardened architecture absorbed instantly."),
            ("Open ecosystem leverage", ACCENT2,
             "Built on OpenA2A, OPA, CycloneDX and governance-sdk — plugs into the buyer's existing K8s + policy stack without lock-in."),
            ("Compliance revenue unlock", WARN,
             "Turnkey EU AI Act / NIST RMF / ISO 42001 evidence generation opens <b>upsell</b> into every regulated customer conversation."),
            ("Talent & IP", OK,
             "A full-stack team's worth of decisions captured in code: K8s controller, FastAPI engine, TS SDK, React dashboard, Rego policies."),
            ("Audit-ready by design", ACCENT,
             "Tamper-evident audit chain means the acquirer's own compliance posture <b>improves</b> by deploying Aegis internally."),
        ]
        cw, ch = 274, 132
        gx, gy = 30, 28
        x0 = (PAGE_W - (3 * cw + 2 * gx)) / 2
        y0 = 78
        for i, (t, col, body) in enumerate(benefits):
            r, cc = divmod(i, 3)
            x = x0 + cc * (cw + gx)
            y = y0 + (1 - r) * (ch + gy)
            self._panel(x, y, cw, ch, fc=PANEL, ec=col, r=12, lw=1.4)
            self._accent_bar(x + 14, y + ch - 30, w=cw - 28, h=3, color=col)
            self._text(x + 16, y + ch - 28, t, size=13, color=INK, font=FONT_B)
            self._wrap(x + 16, y + ch - 48, cw - 32, body, size=9.6,
                       color=MUTED, leading=12.6)
        self.footer()
        self.newpage()

    def slide_contact(self):
        self.n = 12
        self._bg()
        self.c.setFillColor(PANEL2)
        self.c.rect(0, PAGE_H - 150, PAGE_W, 150, fill=1, stroke=0)
        self.c.setFillColor(HexColor("#0d1530"))
        self.c.rect(0, 0, PAGE_W, 170, fill=1, stroke=0)

        self.c.drawImage(_img("aegis_logo.png"), PAGE_W / 2 - 70, 350,
                         width=110, height=110, mask="auto")
        self._text(PAGE_W / 2, 320, "PROJECT AEGIS", size=34,
                   color=INK, font=FONT_B, anchor="center")
        self._text(PAGE_W / 2, 296, "Let's govern AI together — provably.",
                   size=14, color=ACCENT2, font=FONT_I, anchor="center")

        self._panel(PAGE_W / 2 - 300, 150, 600, 120, fc=PANEL, ec=ACCENT, r=14, lw=1.6)
        rows = [("Asset", "Engineering", "Engagement"),
                ("Open-source codebase", "Full-stack: K8s + FastAPI + TS SDK + React", "Acquisition / strategic partnership")]
        self._text(PAGE_W / 2 - 280, 242, "Why now", size=11, color=ACCENT, font=FONT_B)
        self._wrap(PAGE_W / 2 - 280, 222, 560,
                   "AI governance is becoming <b>mandatory, not optional</b>. Aegis gives an acquirer a "
                   "production-grade, open, cryptographically-verifiable platform at the moment "
                   "regulation forces every enterprise to buy one.",
                   size=10.5, color=INK, leading=13.6)
        self._panel(PAGE_W / 2 - 280, 160, 560, 50, fc=HexColor("#0f1c3a"), ec=BORDER, r=10)
        self._text(PAGE_W / 2, 188, "github.com  ·  Project-Aegis", size=12,
                   color=ACCENT2, font=FONT_B, anchor="center")
        self._text(PAGE_W / 2, 172, "Live demo · Helm chart · Swagger docs · compliance reports",
                   size=9.5, color=MUTED, font=FONT, anchor="center")

        self._text(PAGE_W / 2, 110, "Value Proposition Deck", size=12,
                   color=MUTED, font=FONT, anchor="center")
        self._text(PAGE_W / 2, 90, "© 2026 Hxeleon  ·  Apache-2.0  ·  CONFIDENTIAL",
                   size=9.5, color=FAINT, font=FONT, anchor="center")
        self._text(PAGE_W / 2, 60, "ML-BOM Provenance   ·   HMAC Audit Chain   ·   OPA Policy-as-Code   ·   Kubernetes-Native",
                   size=9, color=ACCENT, font=FONT_B, anchor="center")
        self.newpage()


def main():
    d = Deck(OUT)
    d.slide_cover()
    d.slide_problem()
    d.slide_solution()
    d.slide_how_it_works()
    d.slide_tech_stack()
    d.slide_usp()
    d.slide_market()
    d.slide_competitors()
    d.slide_dashboard()
    d.slide_traction()
    d.slide_acquisition()
    d.slide_contact()
    d.save()
    print(f"Wrote {OUT}  ({OUT.stat().st_size/1024:.1f} KB, 12 slides)")


if __name__ == "__main__":
    main()
