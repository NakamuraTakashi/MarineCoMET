#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.9"
# dependencies = ["matplotlib"]
# ///
"""Model schematic for the manuscript: carbon pools and fluxes of the coral
polyp model, with the pathways swept in the experiments picked out in colour.

    uv run figs/make_schematic.py   ->  figs/out/model/schematic_polyp_carbon.{png,eps}

Typography and ink follow make_figures.py so the schematic sits beside the
result figures without a visible style break.  Nothing here reads model output;
the diagram is a statement about the equations, not about a run.

Sub- and superscripts go through mathtext rather than Unicode: Nimbus Sans (the
Arial fallback on Linux) has no glyph for U+2082, and matplotlib silently
substitutes a box in the EPS.
"""
import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import make_figures as mf  # noqa: E402  (style constants only)

OUT_DIR = os.path.join(HERE, "out", "model")
STEM = "schematic_polyp_carbon"

FIG_W_MM, FIG_H_MM = 170.0, 120.0
MM = 1.0 / 25.4

# Compartment fills are pale tints, so the boxes read as background and the
# arrows (full-strength ink) read as the content.
C_SW = "#e8f0fa"
C_COE = "#e6f4ee"
C_CAL = "#fdf1e4"
C_ORG = "#f0ece4"
C_SKL = "#e6e6e4"

BLUE = mf.PALETTE_4_ALLPAIRS[0]     # inorganic carbon transport
ORANGE = mf.PALETTE_4_ALLPAIRS[1]   # the respiratory routing pathway
AMBER = mf.PALETTE_4_ALLPAIRS[2]    # the paracellular leak pathway
GREEN = mf.PALETTE_4_ALLPAIRS[3]    # organic carbon
INK = mf.INK
MUTED = mf.INK_MUTED

# --- layout (axes fraction).  Left column is the inorganic carbon stack, right
# column the organic pools, and the gap between them carries the P/R exchange.
L_X, L_W = 0.030, 0.490          # left column
R_X, R_W = 0.680, 0.290          # right column
GAP_MID = 0.600                  # respiration junction, in the gap
Y_SW, H_SW = 0.855, 0.115
Y_COE, H_COE = 0.500, 0.245
Y_CAL, H_CAL = 0.195, 0.125
Y_SKL, H_SKL = 0.055, 0.062
Y_QCE, H_QC = 0.615, 0.105
Y_QCV = 0.435


def box(ax, x, y, w, h, label, fc, *, sub=None, fs=8.5):
    ax.add_patch(FancyBboxPatch(
        (x, y), w, h, boxstyle="round,pad=0.005,rounding_size=0.010",
        linewidth=0.8, edgecolor=INK, facecolor=fc, zorder=2))
    ax.text(x + w / 2, y + h / 2 + (0.020 if sub else 0), label,
            ha="center", va="center", fontsize=fs, color=INK, zorder=3)
    if sub:
        ax.text(x + w / 2, y + h / 2 - 0.024, sub,
                ha="center", va="center", fontsize=fs - 1.6, color=MUTED, zorder=3)


def arrow(ax, p0, p1, color, *, lw=1.3, style="-|>", ls="-"):
    ax.add_patch(FancyArrowPatch(
        p0, p1, arrowstyle=style, mutation_scale=9, linewidth=lw,
        linestyle=ls, color=color, zorder=4, shrinkA=0.5, shrinkB=0.5))


def tag(ax, x, y, text, color=INK, fs=7.0, ha="center", boxed=True):
    kw = dict(ha=ha, va="center", fontsize=fs, color=color, zorder=6,
              linespacing=1.35)
    if boxed:
        kw["bbox"] = dict(boxstyle="round,pad=0.18", facecolor=mf.SURFACE,
                          edgecolor="none")
    ax.text(x, y, text, **kw)


def build():
    mf.apply_style()
    fig = plt.figure(figsize=(FIG_W_MM * MM, FIG_H_MM * MM))
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")

    # ---- compartments ----------------------------------------------------
    box(ax, L_X, Y_SW, 0.940, H_SW, "Ambient seawater", C_SW,
        sub="DIC, TA, DO — infinite reservoir;  $\\delta^{13}$C$_{\\rm DIC}$ = 0 ‰")
    box(ax, L_X, Y_COE, L_W, H_COE, "Coelenteron", C_COE,
        sub="DIC, TA, DO;   $h_{\\rm coe}$ = 3 mm")
    box(ax, L_X, Y_CAL, L_W, H_CAL, "Calcifying fluid", C_CAL,
        sub="DIC, TA;   $h_{\\rm cal}$ = 5 μm")
    box(ax, L_X, Y_SKL, L_W, H_SKL, "Skeleton (aragonite)", C_SKL, fs=8.0)
    box(ax, R_X, Y_QCE, R_W, H_QC, "Reserve  $Q_{\\rm Ce}$", C_ORG,
        sub="photosynthate; days")
    box(ax, R_X, Y_QCV, R_W, H_QC, "Structure  $Q_{\\rm Cv}$", C_ORG,
        sub="tissue C; 259 d turnover")

    # ---- seawater <-> coelenteron ---------------------------------------
    arrow(ax, (0.130, Y_SW), (0.130, Y_COE + H_COE), BLUE, style="<|-|>")
    tag(ax, 0.330, 0.800,
        "mass transfer  $S_i(\\tau)$ :   "
        "$S = a_k E_{\\rm osc}\\,\\tau^{0.4} Sc^{-0.6}$,   floor $D/\\delta_{\\rm DBL}$",
        color=BLUE, fs=7.0)

    # ---- photosynthesis --------------------------------------------------
    arrow(ax, (L_X + L_W, 0.690), (R_X, 0.690), GREEN)
    tag(ax, GAP_MID, 0.722, "$P_g$  (−17 ‰)", color=GREEN, fs=6.8)

    # ---- respiration and its two destinations ----------------------------
    # Respiration draws on the reserve and splits at the junction: a fraction
    # R_ratio to the coelenteron, the rest straight into the calcifying fluid.
    arrow(ax, (R_X, 0.645), (GAP_MID + 0.012, 0.645), ORANGE)
    tag(ax, 0.648, 0.617, "$R$", color=ORANGE, fs=7.5, boxed=False)
    ax.plot([GAP_MID], [0.645], marker="o", markersize=3.0, color=ORANGE,
            zorder=5)

    arrow(ax, (GAP_MID - 0.012, 0.645), (L_X + L_W, 0.645), ORANGE)
    tag(ax, 0.556, 0.617, "$R_{\\rm ratio}$", color=ORANGE, fs=6.8, boxed=False)

    ax.plot([GAP_MID, GAP_MID], [0.645, 0.2575], color=ORANGE, lw=1.7,
            zorder=4, solid_capstyle="butt")
    arrow(ax, (GAP_MID, 0.2575), (L_X + L_W, 0.2575), ORANGE, lw=1.7)
    tag(ax, 0.620, 0.385,
        "$(1 - R_{\\rm ratio})$ of respired CO$_2$\n"
        "enters the calcifying fluid\ndirectly, bypassing the coelenteron",
        color=ORANGE, fs=7.0, ha="left", boxed=False)

    # ---- reserve <-> structure ------------------------------------------
    arrow(ax, (0.825, Y_QCE), (0.825, Y_QCV + H_QC), GREEN, style="<|-|>")
    tag(ax, 0.825, 0.578, "biosynthesis / mobilisation", color=GREEN, fs=6.5)

    # ---- coelenteron <-> calcifying fluid --------------------------------
    for x, colour, ls, style, lw, text in (
            (0.095, BLUE, "-", "<|-|>", 1.3,
             "$k_{\\rm CO2i}$\nCO$_2$* diffusion\n(−0.7 ‰)"),
            (0.235, AMBER, "-", "<|-|>", 1.7,
             "$k_{\\rm leak}$\nparacellular\nDIC + TA"),
            (0.375, INK, (0, (3, 2)), "-|>", 1.1,
             "Ca-ATPase\n$\\rm H^+$ ($E_{\\rm ca}$)")):
        arrow(ax, (x, Y_COE), (x, Y_CAL + H_CAL), colour, style=style, lw=lw,
              ls=ls)
        tag(ax, x, 0.410, text, color=colour, fs=6.6)

    # ---- calcification ---------------------------------------------------
    arrow(ax, (0.150, Y_CAL), (0.150, Y_SKL + H_SKL), INK, lw=1.6)
    tag(ax, 0.190, 0.157,
        "$G = a_{\\rm surf}\\,k\\,(\\Omega_{\\rm arag} - 1)^{1.63}$;   "
        "aragonite–DIC $+2.7$ ‰",
        color=INK, fs=7.0, ha="left", boxed=False)

    # ---- energy note -----------------------------------------------------
    tag(ax, 0.620, 0.205,
        "Respiration energy is split between\n"
        "biosynthesis ($E_g$) and proton pumping\n"
        "($E_{\\rm ca}$); $E_{\\rm ca}$ alone drives the Ca-ATPase",
        color=MUTED, fs=6.8, ha="left", boxed=False)

    # ---- legend of the swept pathways ------------------------------------
    ax.add_patch(FancyBboxPatch(
        (0.615, 0.020), 0.355, 0.115,
        boxstyle="round,pad=0.006,rounding_size=0.010",
        linewidth=0.7, edgecolor=MUTED, facecolor=mf.SURFACE, zorder=2))
    ax.text(0.7925, 0.115, "Pathways swept in the experiments",
            ha="center", va="center", fontsize=7.2, color=INK, zorder=3)
    for y, colour, lw, text in (
            (0.088, ORANGE, 1.7, "respiratory routing  $R_{\\rm ratio}$  (Exp. 1)"),
            (0.062, AMBER, 1.7, "paracellular leak  $k_{\\rm leak}$  (Exp. 2)"),
            (0.036, BLUE, 1.3, "mass transfer  $\\tau$  (Exp. 4, 6)")):
        ax.plot([0.640, 0.678], [y, y], color=colour, lw=lw, zorder=3)
        ax.text(0.688, y, text, ha="left", va="center", fontsize=6.9,
                color=INK, zorder=3)

    os.makedirs(OUT_DIR, exist_ok=True)
    for fmt, dpi in (("png", mf.DPI_PNG), ("eps", None)):
        path = os.path.join(OUT_DIR, f"{STEM}.{fmt}")
        fig.savefig(path, format=fmt, dpi=dpi, facecolor=mf.SURFACE)
        print("wrote", path)
    plt.close(fig)


if __name__ == "__main__":
    build()
