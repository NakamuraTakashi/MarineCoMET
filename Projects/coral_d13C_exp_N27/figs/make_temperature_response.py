#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.9"
# dependencies = ["matplotlib"]
# ///
"""Temperature-response factors f(T) of the three rate processes, as configured
for this study.

    uv run figs/make_temperature_response.py
        -> figs/out/model/response_temperature_ftemp.{png,eps,csv}

Photosynthesis and respiration use the Sharpe-Schoolfield form (Arrhenius times
deactivation at a low and a high boundary); tissue decay uses the plain
Arrhenius form, so it has no optimum and keeps rising.  Both are transcribed
from tempcorr2 / tempcorr1 in src/mod_deb_model.F, and the parameters from the
coral block of src/mod_coral.F - this script computes them independently rather
than reading model output, so it is a statement about the parameterisation.

The panel geometry matches make_response.py so the figure can sit beside the
response curves without a size break.
"""
import csv
import math
import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import make_figures as mf        # noqa: E402  (style constants)
import make_response as mr       # noqa: E402  (panel geometry)

OUT_DIR = os.path.join(mf.OUT_ROOT, "model")
STEM = "response_temperature_ftemp"

T_MIN, T_MAX, T_N = 0.0, 45.0, 1801
Y_LIM = (0.0, 2.0)   # the decay curve leaves the panel at 36.7 degC (f = 3.16 at 45)

# --- parameters, from src/mod_coral.F ------------------------------------
# Sharpe-Schoolfield: (Tref, T_A, T_H, T_AH, T_L, T_AL), all in K.
PHT = (298.15, 5338.0, 306.28, 72876.0, 288.15, 75000.0)
RSP = (298.15, 5454.0, 308.18, 34582.0, 276.0, 75000.0)
# Arrhenius only: (Tref, T_A).
DEC = (298.15, 5454.0)

# The reference SST band of the production configuration, and the full span
# covered by the SST sweep of Exp. 5.  Drawn because the sign reversal of the
# temperature contribution (Section 3.9) is a statement about where these bands
# fall relative to the deactivation boundaries below.
BAND_REF = (21.0, 29.0)
BAND_SWEEP = (15.0, 33.0)
BAND_FILL_SWEEP = "#f1f0ec"   # tints of mf.GRID over mf.SURFACE
BAND_FILL_REF = "#e4e3dc"


def tempcorr1(T, Tref, T_A):
    """Arrhenius factor; src/mod_deb_model.F."""
    return math.exp(T_A * (1.0 / Tref - 1.0 / T))


def tempcorr2(T, Tref, T_A, T_H, T_AH, T_L, T_AL):
    """Arrhenius x enzyme deactivation at both boundaries; src/mod_deb_model.F."""
    return (math.exp(T_A * (1.0 / Tref - 1.0 / T))
            * (1.0 + math.exp(T_AH * (1.0 / T_H - 1.0 / Tref))
                   + math.exp(T_AL * (1.0 / Tref - 1.0 / T_L)))
            / (1.0 + math.exp(T_AH * (1.0 / T_H - 1.0 / T))
                   + math.exp(T_AL * (1.0 / T - 1.0 / T_L))))


def curves():
    ts = [T_MIN + (T_MAX - T_MIN) * k / (T_N - 1) for k in range(T_N)]
    pht = [tempcorr2(t + 273.15, *PHT) for t in ts]
    rsp = [tempcorr2(t + 273.15, *RSP) for t in ts]
    dec = [tempcorr1(t + 273.15, *DEC) for t in ts]
    return ts, pht, rsp, dec


def argmax_t(ts, ys):
    k = max(range(len(ys)), key=lambda i: ys[i])
    return ts[k], ys[k]


def build():
    ts, pht, rsp, dec = curves()

    # Slots 1, 2 and 4 of the all-pairs palette: every pair is on screen at
    # once here, so the adjacent-only palette is not good enough.
    series = [
        ("Photosynthesis", pht, mf.PALETTE_4_ALLPAIRS[3]),
        ("Respiration", rsp, mf.PALETTE_4_ALLPAIRS[1]),
        ("Tissue decay", dec, mf.PALETTE_4_ALLPAIRS[0]),
    ]

    # Same overall width as the other response figures, but the 26 mm reserved
    # there for end labels goes to the panel here (see the legend note below).
    cell_w = mr.CELL_W_MM + mr.MARGIN_R_MM - 6.0
    fig_w = mr.MARGIN_L_MM + cell_w + 6.0
    legend_h = mr.LEGEND_H_MM + 14.0   # seven key lines, not three
    fig_h = mr.MARGIN_T_MM + mr.CELL_H_MM + mr.MARGIN_B_MM + legend_h
    fig = plt.figure(figsize=(fig_w * mf.MM, fig_h * mf.MM))
    ax = fig.add_axes([mr.MARGIN_L_MM / fig_w,
                       (legend_h + mr.MARGIN_B_MM) / fig_h,
                       cell_w / fig_w, mr.CELL_H_MM / fig_h])

    # --- context bands, drawn first so they stay behind the curves --------
    # Opaque tints rather than alpha: the PostScript backend has no
    # transparency, so an alpha fill renders solid in the EPS and the two
    # figures would not match.
    ax.axvspan(*BAND_SWEEP, color=BAND_FILL_SWEEP, lw=0, zorder=0)
    ax.axvspan(*BAND_REF, color=BAND_FILL_REF, lw=0, zorder=0)

    # --- reference point: f = 1 at Tref = 25 C ----------------------------
    ax.axhline(1.0, color=mf.INK_MUTED, lw=0.5, ls=(0, (4, 3)), zorder=1)
    ax.axvline(25.0, color=mf.INK_MUTED, lw=0.5, ls=(0, (4, 3)), zorder=1)

    for label, ys, colour in series:
        ax.plot(ts, ys, color=colour, lw=mr.LINE_WIDTH + 0.3,
                solid_capstyle="round", zorder=3, label=label)

    # --- optima of the two deactivating curves ----------------------------
    opt_txt = []
    for label, ys, colour in series[:2]:
        t_opt, y_opt = argmax_t(ts, ys)
        ax.plot([t_opt], [y_opt], marker="v", markersize=2.8, color=colour,
                markeredgecolor=mf.SURFACE, markeredgewidth=0.4, zorder=4)
        opt_txt.append("%s %.1f" % (label.lower(), t_opt))

    # --- legend -----------------------------------------------------------
    leg = ax.legend(loc="upper left", frameon=False, borderpad=0.0,
                    handlelength=1.6, handletextpad=0.5, labelspacing=0.45,
                    fontsize=mr.FONT_SIZE - 0.5)
    for t in leg.get_texts():
        t.set_color(mf.INK)

    ax.set_xlim(T_MIN, T_MAX)
    ax.set_ylim(*Y_LIM)
    ax.set_xticks([0, 5, 10, 15, 20, 25, 30, 35, 40, 45])
    ax.set_yticks([0.0, 0.5, 1.0, 1.5, 2.0])
    ax.set_xlabel("Temperature ($\\degree$C)")
    ax.set_ylabel("Temperature factor  $f(T)$")
    ax.set_title("Rate response to temperature, as configured for this study",
                 loc="left", pad=3)
    ax.grid(axis="y", color=mf.GRID, lw=0.5, zorder=0)
    ax.set_axisbelow(True)

    # --- key --------------------------------------------------------------
    key = [
        "Shaded: SST band of the reference run (21–29 $\\degree$C, dark) and",
        "of the Exp. 5 sweep (15–33 $\\degree$C, light).  Dashed: $f$ = 1 at",
        "the reference temperature $T_{\\rm ref}$ = 25 $\\degree$C.",
        "$\\blacktriangledown$ Optima: " + ", ".join(opt_txt) + " $\\degree$C.",
        "Deactivation boundaries — photosynthesis $T_L$ = 15.00, $T_H$ = 33.13;",
        "respiration $T_L$ = 2.85, $T_H$ = 35.03 $\\degree$C.",
        "Tissue decay has no upper bound and leaves the panel at 36.7 $\\degree$C",
        "($f$ = 3.16 at 45 $\\degree$C).",
    ]
    fig.text(mr.MARGIN_L_MM / fig_w, (legend_h - 3.0) / fig_h,
             "\n".join(key), ha="left", va="top",
             fontsize=mr.FONT_SIZE - 1.5, color=mf.INK_MUTED, linespacing=1.5)

    return fig, ts, series


def main():
    mf.apply_style()
    plt.rcParams.update({"font.size": mr.FONT_SIZE,
                         "xtick.labelsize": mr.FONT_SIZE - 1,
                         "ytick.labelsize": mr.FONT_SIZE - 1})

    fig, ts, series = build()
    os.makedirs(OUT_DIR, exist_ok=True)
    stem = os.path.join(OUT_DIR, STEM)
    for fmt in ("png", "eps"):
        path = "%s.%s" % (stem, fmt)
        fig.savefig(path, format=fmt,
                    dpi=mf.DPI_PNG if fmt == "png" else None)
        print("wrote", path)
    plt.close(fig)

    with open(stem + ".csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["temperature_degC"] + [lab for lab, _, _ in series])
        for k, t in enumerate(ts):
            w.writerow(["%.4f" % t] + ["%.6g" % ys[k] for _, ys, _ in series])
    print("wrote", stem + ".csv")

    for lab, ys, _ in series[:2]:
        t_opt, y_opt = argmax_t(ts, ys)
        print("  %-15s optimum %.2f degC, f = %.4f" % (lab, t_opt, y_opt))
    for lab, ys, _ in series:
        print("  %-15s f(10) = %.4f, f(25) = %.4f, f(40) = %.4f"
              % (lab, ys[0], ys[(T_N - 1) // 2], ys[-1]))


if __name__ == "__main__":
    main()
