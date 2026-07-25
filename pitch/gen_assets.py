"""Generate brand assets for the Project Aegis pitch deck.

Produces (into pitch/assets/):
  - aegis_logo.png        : shield mark + wordmark
  - market_chart.png      : AI governance market growth (TAM/SAM/SOM)
  - solution_diagram.png  : end-to-end governance data-flow diagram
  - dashboard_thumb.png   : downscaled dashboard screenshot for the deck
"""

from __future__ import annotations

import os
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch, Polygon, Circle
from matplotlib.lines import Line2D
import matplotlib.font_manager as fm
from PIL import Image

# --- brand palette (matches dashboard-ui/tailwind.config.js) ---
BG = "#0b1020"
PANEL = "#121a33"
BORDER = "#243049"
ACCENT = "#3b82f6"
ACCENT2 = "#60a5fa"
OK = "#22c55e"
WARN = "#f59e0b"
BAD = "#ef4444"
INK = "#e8edf7"
MUTED = "#8a97b4"

ASSETS = Path(__file__).resolve().parent / "assets"
ASSETS.mkdir(parents=True, exist_ok=True)

# prefer a clean sans
for cand in ("Liberation Sans", "DejaVu Sans"):
    fps = fm.findSystemFonts(fontpaths=None)
    for fp in fps:
        try:
            fm.fontManager.addfont(fp)
        except Exception:
            pass
plt.rcParams["font.family"] = "sans-serif"
plt.rcParams["font.sans-serif"] = ["Liberation Sans", "DejaVu Sans"]
plt.rcParams["axes.edgecolor"] = BORDER


# --------------------------------------------------------------------------- #
# 1. LOGO
# --------------------------------------------------------------------------- #
def make_logo() -> None:
    fig, ax = plt.subplots(figsize=(4.6, 4.6), dpi=300)
    fig.patch.set_facecolor("none")
    ax.set_facecolor("none")
    ax.set_xlim(0, 10)
    ax.set_ylim(0, 10)
    ax.set_aspect("equal")
    ax.axis("off")

    # shield silhouette
    sx = [5, 9.1, 9.1, 5, 0.9, 0.9, 5]
    sy = [9.5, 7.7, 4.0, 0.55, 4.0, 7.7, 9.5]
    shield = Polygon(list(zip(sx, sy)), closed=True, facecolor=PANEL,
                     edgecolor=ACCENT, linewidth=4.0, joinstyle="round", zorder=2)
    ax.add_patch(shield)
    # inner subtle border
    inner = Polygon([(x * 0.86 + 5 * 0.14, y * 0.86 + 5 * 0.14)
                     for x, y in zip(sx, sy)], closed=True,
                    facecolor="none", edgecolor="#1d2c52", linewidth=1.5,
                    joinstyle="round", zorder=3)
    ax.add_patch(inner)

    # "A" mark built from a node graph (governance chain)
    # left leg
    ax.add_line(Line2D([5, 3.0], [2.2, 7.4], color=ACCENT2, lw=9,
                       solid_capstyle="round", zorder=5))
    # right leg
    ax.add_line(Line2D([5, 7.0], [2.2, 7.4], color=ACCENT2, lw=9,
                       solid_capstyle="round", zorder=5))
    # crossbar
    ax.add_line(Line2D([3.75, 6.25], [4.55, 4.55], color=INK, lw=4.5,
                       solid_capstyle="round", zorder=6))
    # nodes along the chain
    for nx, ny in [(3.0, 7.4), (5.0, 2.2), (7.0, 7.4), (5.0, 7.4)]:
        ax.add_patch(Circle((nx, ny), 0.46, facecolor=INK,
                            edgecolor=ACCENT, linewidth=2.0, zorder=7))

    plt.savefig(ASSETS / "aegis_logo.png", transparent=True,
                bbox_inches="tight", pad_inches=0.05)
    plt.close(fig)


# --------------------------------------------------------------------------- #
# 2. MARKET CHART
# --------------------------------------------------------------------------- #
def make_market_chart() -> None:
    years = list(range(2024, 2031))
    # AI Governance / AI TRISM market — blended analyst figures (CAGR ~ 35-45%)
    tam = [0.85, 1.20, 1.72, 2.45, 3.45, 4.80, 6.60]      # global TAM ($B)
    sam = [0.22, 0.32, 0.47, 0.69, 1.00, 1.42, 2.00]      # addressable SAM ($B)
    som = [0.012, 0.020, 0.034, 0.058, 0.095, 0.150, 0.230]  # obtainable SOM ($B)

    fig, ax = plt.subplots(figsize=(11.6, 5.0), dpi=200)
    fig.patch.set_facecolor(BG)
    ax.set_facecolor(BG)

    x = list(range(len(years)))
    width = 0.26
    b1 = ax.bar([i - width for i in x], tam, width, label="Global TAM",
                color=ACCENT, zorder=3)
    b2 = ax.bar(x, sam, width, label="Serviceable SAM",
                color=ACCENT2, zorder=3)
    b3 = ax.bar([i + width for i in x], som, width, label="Obtainable SOM",
                color=OK, zorder=3)

    for bars in (b1, b2, b3):
        for r in bars:
            h = r.get_height()
            ax.text(r.get_x() + r.get_width() / 2, h + 0.07, f"${h:g}B",
                    ha="center", va="bottom", fontsize=7.6,
                    color=INK, fontweight="bold")

    # growth trend line (TAM CAGR arrow)
    ax.plot(x, tam, color=INK, lw=1.4, ls=(0, (4, 3)), alpha=0.45, zorder=4)

    ax.set_xticks(x)
    ax.set_xticklabels(years, color=INK, fontsize=11)
    ax.tick_params(axis="y", colors=MUTED, labelsize=9)
    ax.set_ylabel("Market size (US$ billions)", color=MUTED, fontsize=10.5)
    ax.set_ylim(0, 7.6)
    ax.set_axisbelow(True)
    ax.yaxis.grid(True, color=BORDER, lw=0.8, alpha=0.7)
    for spine in ax.spines.values():
        spine.set_color(BORDER)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)

    leg = ax.legend(loc="upper left", frameon=False, fontsize=10.5,
                    labelcolor=INK)
    ax.set_title("AI Governance Market  ·  ~40% CAGR through 2030",
                 color=INK, fontsize=13.5, fontweight="bold", loc="left", pad=12)
    fig.text(0.013, 0.02,
             "Sources: Gartner AI TRISM, MarketsandMarkets, Grand View Research (blended estimates)",
             color=MUTED, fontsize=7.6)
    plt.tight_layout(rect=[0, 0.03, 1, 1])
    plt.savefig(ASSETS / "market_chart.png", facecolor=BG,
                bbox_inches="tight", pad_inches=0.12)
    plt.close(fig)


# --------------------------------------------------------------------------- #
# 3. SOLUTION DIAGRAM
# --------------------------------------------------------------------------- #
def _box(ax, x, y, w, h, title, sub, fc=PANEL, ec=ACCENT, tc=INK, sc=MUTED):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.12",
                                facecolor=fc, edgecolor=ec, linewidth=2.0, zorder=3))
    ax.text(x + w / 2, y + h * 0.66, title, ha="center", va="center",
            color=tc, fontsize=12.5, fontweight="bold", zorder=4)
    if sub:
        ax.text(x + w / 2, y + h * 0.30, sub, ha="center", va="center",
                color=sc, fontsize=9.2, zorder=4)


def _arrow(ax, p1, p2, color=ACCENT2, label=None, lcolor=INK):
    ax.add_patch(FancyArrowPatch(p1, p2, arrowstyle="-|>", mutation_scale=18,
                                 color=color, lw=2.6, zorder=2,
                                 connectionstyle="arc3,rad=0.0"))
    if label:
        mx, my = (p1[0] + p2[0]) / 2, (p1[1] + p2[1]) / 2
        ax.text(mx, my + 0.22, label, ha="center", va="bottom",
                color=lcolor, fontsize=8.8, fontweight="bold",
                bbox=dict(boxstyle="round,pad=0.25", fc=BG, ec="none"))


def make_solution_diagram() -> None:
    fig, ax = plt.subplots(figsize=(12.4, 5.7), dpi=200)
    fig.patch.set_facecolor(BG)
    ax.set_facecolor(BG)
    ax.set_xlim(0, 16)
    ax.set_ylim(0, 8)
    ax.axis("off")

    bw, bh = 2.55, 1.5

    # cluster boundary
    ax.add_patch(FancyBboxPatch((4.6, 0.5), 8.9, 7.0,
                                boxstyle="round,pad=0.02,rounding_size=0.18",
                                facecolor="#0d1530", edgecolor=BORDER,
                                linewidth=1.6, zorder=1))
    ax.text(9.05, 7.15, "Kubernetes Cluster", ha="center", color=MUTED,
            fontsize=10, fontweight="bold", zorder=2)

    # row 1: discovery -> backend
    _box(ax, 5.0, 4.7, bw, bh, "k8s-aibom", "workload discovery", fc="#16224a")
    _box(ax, 8.25, 4.7, bw, bh, "FastAPI Backend", "policy + scan engine", fc="#16224a")
    _box(ax, 11.5, 4.7, bw, bh, "PostgreSQL", "ML-BOM + scan store", fc="#16224a")

    # row 2: governance plane
    _box(ax, 5.0, 2.2, bw, bh, "OPA / Rego", "GitOps policy rules", ec=OK, fc="#102c1e")
    _box(ax, 8.25, 2.2, bw, bh, "Audit Chain", "HMAC-SHA256 logs", ec=ACCENT, fc="#16224a")
    _box(ax, 11.5, 2.2, bw, bh, "Alerting", "Slack + Email", ec=WARN, fc="#2a2008")

    # left input: AI workloads
    _box(ax, 0.9, 4.7, 3.0, bh, "AI Workloads", "Pods / Deployments", fc="#1a1f3a", ec=MUTED)
    # bottom output: governed agents + dashboard
    _box(ax, 0.9, 2.2, 3.0, bh, "Governed Agents", "LangChain + SDK", fc="#1a1f3a", ec=MUTED)
    _box(ax, 6.7, 0.75, 5.4, 1.15, "React Governance Dashboard  +  Compliance Reports (PDF/HTML)",
         "", fc="#10182f", ec=ACCENT2)

    # arrows
    _arrow(ax, (3.9, 5.45), (5.0, 5.45), color=MUTED, label="discover")
    _arrow(ax, (7.55, 5.45), (8.25, 5.45), color=ACCENT2, label="ML-BOM")
    _arrow(ax, (10.8, 5.45), (11.5, 5.45), color=ACCENT2, label="store")
    _arrow(ax, (9.52, 4.7), (9.52, 3.7), color=ACCENT, label="scan")
    _arrow(ax, (6.27, 4.7), (6.27, 3.7), color=OK, label="evaluate")
    _arrow(ax, (8.25, 2.95), (7.2, 2.95), color=ACCENT, label="verify")
    _arrow(ax, (9.52, 2.2), (9.52, 1.9), color=WARN, label="alert")
    _arrow(ax, (0.9 + 3.0, 2.95), (0.9 + 0.0, 4.0), color=MUTED)  # agents up
    _arrow(ax, (5.0, 2.95), (3.9, 2.95), color=OK, label="policy sync (WS)")

    plt.savefig(ASSETS / "solution_diagram.png", facecolor=BG,
                bbox_inches="tight", pad_inches=0.1)
    plt.close(fig)


# --------------------------------------------------------------------------- #
# 4. dashboard thumbnail (downscale for embedding)
# --------------------------------------------------------------------------- #
def make_dashboard_thumb() -> None:
    src = Path("/workspaces/Project-Aegis/screenshots/dashboard.png")
    if not src.exists():
        return
    im = Image.open(src).convert("RGB")
    w, h = im.size
    target_w = 1700
    if w > target_w:
        im = im.resize((target_w, int(h * target_w / w)), Image.LANCZOS)
    im.save(ASSETS / "dashboard_thumb.png", "PNG", optimize=True)


if __name__ == "__main__":
    make_logo()
    make_market_chart()
    make_solution_diagram()
    make_dashboard_thumb()
    print("Assets generated in", ASSETS)
    for p in sorted(ASSETS.glob("*.png")):
        print(f"  {p.name:24s} {p.stat().st_size/1024:8.1f} KB")
