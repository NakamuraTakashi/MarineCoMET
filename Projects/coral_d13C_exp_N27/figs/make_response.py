#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.9"
# dependencies = ["matplotlib", "scipy"]
# ///
"""Response curves: a swept parameter on x, one or more metrics on y.

    cd Projects/coral_d13C_exp
    uv run figs/make_response.py                    # every response defined below
    uv run figs/make_response.py --which exp01_rratio_d13C

The steady-state experiments (exp00-exp04) do not produce a time series worth
plotting - each case settles on a fixed point - so what matters is how that
fixed point moves with the swept parameter.  The numbers come straight from the
experiment's results/summary.tsv, which analyze.py already wrote, rather than
from re-reading the case output.

Style (fonts, black framed axes, colours, output layout) is imported from
make_figures.py so these figures sit alongside the time-series ones.
"""
import argparse
import csv
import io
import math
import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import make_figures as mf                                   # noqa: E402

# =========================================================================
# CONFIG
# =========================================================================

# One panel, in millimetres.  Taller than the time-series cell (51 x 22): the
# y range here spans ~16 permil, and a 22 mm panel would compress it to the
# point where the four curves overlap.
CELL_W_MM   = 51.0
CELL_H_MM   = 44.0
MARGIN_L_MM = 19.0
MARGIN_R_MM = 26.0      # room for the direct end-labels
MARGIN_T_MM = 8.0
MARGIN_B_MM = 11.0
LEGEND_H_MM = 14.0
FONT_SIZE   = 7.0
LINE_WIDTH  = 0.9
MARKER_SIZE = 3.0

# Draw a smooth curve through the points instead of straight segments.
# PCHIP, not a natural cubic spline: PCHIP is shape preserving, so it cannot
# overshoot into maxima or minima the runs never produced.  On a log x axis the
# interpolation is done in log(x), or the "smooth" curve would not look smooth
# once the axis is drawn.
SMOOTH = True
SMOOTH_N = 200

# name -> definition of one response figure.
#   exp       experiment directory (also the output folder)
#   table     summary file, relative to the experiment directory
#   x_label   axis label
#   x_of      case name -> x value
#   y_label   axis label
#   series    [(column in the table, legend label)] - colours follow
#             make_figures.PALETTE_4_ALLPAIRS in this order.  One panel.
#   panels    [(y label, [(column, legend label)])] - several stacked panels
#             sharing the x axis, for quantities whose units differ.  Use this
#             rather than a second y-scale on one frame: two scales invite the
#             reader to read a crossing as a coincidence.
#   keep      optional case-name filter (a sweep table may hold several arms)
#   arms      optional [(filter, dash, label)] to overlay several arms of one
#             sweep.  Colour keeps identifying the carbon pool; the dash
#             pattern identifies the arm, so the two encodings stay separate
#             and a reader never has to tell eight colours apart.
#   x_scale   "linear" (default) or "log"
#   invert_x  draw the sweep so it runs left-to-right in the direction that
#             sends more light carbon to the skeleton
#   colour_by "series" (default) or "arm" - use "arm" when the arms ARE the
#             identity and the dash pattern is needed for something else
#   hlines    [(exp, table, case, column, label)] horizontal reference lines,
#             read from another experiment's summary so they cannot go stale
#   x_ticks   explicit tick positions; default is one tick per computed case,
#             which gets crowded once a sweep has 20+ points
#   sec_x     (label, forward, inverse, ticks) - a second x axis on top, for
#             a quantity that is an exact function of the first (flow speed
#             against bottom shear stress).  Not a second data axis.
RESPONSES = {
    "exp01_rratio_d13C": dict(
        exp="exp01_rratio_steady",
        table="results/summary.tsv",
        title="Steady state, spring-equinox light, 25 $\\degree$C",
        x_label="$R_\\mathrm{ratio}$ (fraction of respired CO$_2$"
                " to the coelenteron)",
        # Both isotope branches, matching exp02: solid = kinetic hydration,
        # dashed = instantaneous equilibrium.  The equilibrium cases predate
        # the addendum and carry no prefix.
        arms=[(lambda c: not c.startswith("noneq_"), (None, None),
               "equilibrium"),
              (lambda c: c.startswith("noneq_"), (3.5, 1.8),
               "kinetic (CORAL_NONE_CO2_EQ)")],
        x_of=lambda case: float(case.split("R")[-1]),
        y_label="$\\delta^{13}$C (‰ VPDB)",
        series=[
            ("d13C_DICcoe", "Coelenteron DIC"),
            ("d13C_arg",    "Skeleton"),
            ("d13C_DICcal", "Calcifying fluid DIC"),
            ("d13C_QCe",    "Reserve (QCe)"),
        ],
        invert_x=True,      # Rratio falls as more CO2 reaches the skeleton
    ),

    # exp02 keeps only the equilibrium arm: exp03 showed that a coral with
    # carbonic anhydrase sits at that limit, and the noneq arm is a diagnostic
    # rather than a result.  Swap the filter to plot the other arm.
    "exp02_kleak_d13C": dict(
        exp="exp02_hydration",
        table="results/summary.tsv",
        title="Steady state, $R_\\mathrm{ratio}$ = 1"
              " (no respired CO$_2$ to the calcifying fluid)",
        arms=[(lambda c: c.startswith("eq_"), (None, None),
               "equilibrium"),
              (lambda c: c.startswith("noneq_"), (3.5, 1.8),
               "kinetic (CORAL_NONE_CO2_EQ)")],
        x_of=lambda case: float(case.split("kl")[1]),
        x_label="$k_\\mathrm{leak}$ (cm s$^{-1}$)",
        x_scale="log",
        y_label="$\\delta^{13}$C (‰ VPDB)",
        series=[
            ("d13C_DICcoe", "Coelenteron DIC"),
            ("d13C_arg",    "Skeleton"),
            ("d13C_DICcal", "Calcifying fluid DIC"),
            ("d13C_QCe",    "Reserve (QCe)"),
        ],
        invert_x=True,      # k_leak falls as the leak is throttled
    ),

    # What throttling the leak costs.  Four stacked panels rather than one
    # frame with several y-scales: the units differ, and the point is the
    # chain - starve the substrate, and the precipitation follows even though
    # pH and omega go the other way.
    "exp02_kleak_calcification": dict(
        exp="exp02_hydration",
        table="results/summary.tsv",
        title="Cost of throttling the leak ($R_\\mathrm{ratio}$ = 1)",
        arms=[(lambda c: c.startswith("eq_"), (None, None),
               "equilibrium"),
              (lambda c: c.startswith("noneq_"), (3.5, 1.8),
               "kinetic (CORAL_NONE_CO2_EQ)")],
        x_of=lambda case: float(case.split("kl")[1]),
        x_label="$k_\\mathrm{leak}$ (cm s$^{-1}$)",
        x_scale="log",
        y_label="",
        series=[],
        panels=[
            ("Calcification $G$\n($\\mu$mol C cm$^{-2}$ d$^{-1}$)",
             [("G", "G")]),
            ("Calcifying fluid DIC\n($\\mu$mol L$^{-1}$)",
             [("DICcal", "DICcal")]),
            ("$\\Omega_\\mathrm{arag}$, calcifying fluid",
             [("Wa_cal", "Wa_cal")]),
            ("pH, calcifying fluid",
             [("pH_cal", "pH_cal")]),
        ],
        invert_x=True,
    ),

    # exp03: the two isotope branches are the two ends of one CA-activity
    # axis, so this shows the path between them.  The dashed lines are the
    # f -> infinity limits, read from the equilibrium runs of exp00 and exp02
    # rather than typed in, so they follow those experiments if either is rerun.
    "exp03_ca_convergence": dict(
        exp="exp03_ca_enhancement",
        table="results/summary.tsv",
        title="Convergence on the equilibrium limit as CA activity rises",
        colour_by="arm",
        arms=[(lambda c: c.startswith("A_"), (None, None),
               "A: $R_\\mathrm{ratio}$ 0.70, $k_\\mathrm{leak}$ 3$\\times$10$^{-4}$"),
              (lambda c: c.startswith("B_"), (None, None),
               "B: $R_\\mathrm{ratio}$ 1.00, $k_\\mathrm{leak}$ 1$\\times$10$^{-5}$")],
        x_of=lambda case: float(case.split("_f")[1]),
        x_label="CA enhancement factor $f$ (rate multiplier on"
                " $k_{+1}$, $k_{-1}$, $k_{+4}$, $k_{-4}$)",
        x_scale="log",
        y_label="Skeletal $\\delta^{13}$C (‰ VPDB)",
        series=[("d13C_arg", "Skeleton")],
        hlines=[("exp00_preflight", "results/summary.tsv", "eq",
                 "d13C_arg", "A, $f\\to\\infty$"),
                ("exp02_hydration", "results/summary.tsv", "eq_kl1e-5",
                 "d13C_arg", "B, $f\\to\\infty$")],
    ),
}

# --- exp04: the same four pools against bottom shear stress ---------------
# Two versions of one figure.  tau is the model's own variable and spans five
# decades, so the log version is the one that shows the structure; the linear
# version is included because it is what a reader expects of a stress axis and
# it makes the saturation at high flow obvious.  U = 0 (tau = 0) cannot be
# drawn on a log axis and is dropped there - noted in the caption.
_EXP04_SERIES = [
    ("d13C_DICcoe", "Coelenteron DIC"),
    ("d13C_arg",    "Skeleton"),
    ("d13C_DICcal", "Calcifying fluid DIC"),
    ("d13C_QCe",    "Reserve (QCe)"),
]
_EXP04_BASE = dict(
    exp="exp04_flow",
    table="results/summary.tsv",
    x_of=lambda case: mf.tau_of_u(float(case[1:])),
    x_label="Bottom shear stress $\\tau$ (N m$^{-2}$)",
    y_label="$\\delta^{13}$C (‰ VPDB)",
    series=_EXP04_SERIES,
)

RESPONSES["exp04_tau_d13C_log"] = dict(
    _EXP04_BASE,
    title="Steady state, spring-equinox light, 25 $\\degree$C"
          " ($U_0$ = 0 omitted: $\\tau$ = 0)",
    keep=lambda case: case != "U00.00",
    x_scale="log",
    x_ticks=[1e-6, 1e-5, 1e-4, 1e-3, 1e-2, 1e-1],
    x_lim=(1.5e-6, 6e-1),
    sec_x=("Reference current speed $U_0$ (cm s$^{-1}$)",
           mf.u_of_tau, mf.tau_of_u, [0.05, 0.1, 0.2, 0.5, 1, 2, 5, 10, 20]),
)

RESPONSES["exp04_tau_d13C_linear"] = dict(
    _EXP04_BASE,
    title="Steady state, spring-equinox light, 25 $\\degree$C",
    x_ticks=[0.0, 0.1, 0.2, 0.3, 0.4],
    x_fmt="%.1f",
    # Starts exactly at tau = 0 so the U axis above starts exactly at U = 0;
    # any negative padding would have no valid U to map to.
    x_lim=(0.0, 0.43),
    sec_x=("Reference current speed $U_0$ (cm s$^{-1}$)",
           mf.u_of_tau, mf.tau_of_u, [0, 5, 10, 15, 20]),
)

# =========================================================================

def smooth_xy(xs, ys, log_x):
    """PCHIP through the points; returns a dense curve for drawing."""
    pts = [(x, y) for x, y in zip(xs, ys) if y == y]      # drop NaN
    if len(pts) < 3:
        return xs, ys
    from scipy.interpolate import PchipInterpolator
    px = [math.log10(x) for x, _ in pts] if log_x else [x for x, _ in pts]
    py = [y for _, y in pts]
    f = PchipInterpolator(px, py)
    lo, hi = px[0], px[-1]
    grid = [lo + (hi - lo) * i / (SMOOTH_N - 1) for i in range(SMOOTH_N)]
    gx = [10.0 ** g for g in grid] if log_x else grid
    return gx, [float(f(g)) for g in grid]


def fmt_sci(v):
    """1.0e-04 -> $1{\\times}10^{-4}$, for log-axis tick labels."""
    if v == 0:
        return "0"
    e = int(("%.0e" % v).split("e")[1])
    m = v / 10.0 ** e
    m_s = ("%g" % m)
    return "$%s{\\times}10^{%d}$" % (m_s, e)


def read_table(path):
    with io.open(path) as f:
        rows = [ln.rstrip("\n").split("\t") for ln in f]
    head = rows[0]
    return [dict(zip(head, r)) for r in rows[1:] if r and r[0]]


def build(spec):
    path = os.path.join(mf.PROJECT_ROOT, spec["exp"], spec["table"])
    table = [r for r in read_table(path) if ":" not in r["case"]]
    arms = spec.get("arms") or [(spec.get("keep") or (lambda c: True),
                                 (None, None), None)]

    def arm_rows(flt):
        rr = [r for r in table if flt(r["case"])]
        xx = [spec["x_of"](r["case"]) for r in rr]
        o = sorted(range(len(xx)), key=lambda i: xx[i])
        return [xx[i] for i in o], [rr[i] for i in o]

    xs, rows = arm_rows(arms[0][0])

    panels = spec.get("panels") or [(spec["y_label"], spec["series"])]
    npan = len(panels)
    cell_h = spec.get("cell_h", CELL_H_MM if npan == 1 else 22.0)
    gap_h = 4.0

    fig_w = MARGIN_L_MM + CELL_W_MM + MARGIN_R_MM
    n_style = 0 if spec.get("colour_by") == "arm" else len(arms) - 1
    legend_h = LEGEND_H_MM + n_style * 5.0
    fig_h = (MARGIN_T_MM + npan * cell_h + (npan - 1) * gap_h
             + MARGIN_B_MM + legend_h)
    fig = plt.figure(figsize=(fig_w * mf.MM, fig_h * mf.MM))
    axs = []
    for k in range(npan):
        y = (legend_h + MARGIN_B_MM + (npan - 1 - k) * (cell_h + gap_h))
        axs.append(fig.add_axes([MARGIN_L_MM / fig_w, y / fig_h,
                                 CELL_W_MM / fig_w, cell_h / fig_h]))
    ax = axs[0]

    # All four curves share the frame, so the palette has to clear the
    # all-pairs list, not just the adjacent one.
    colours = mf.PALETTE_4_ALLPAIRS
    plotted, pool_handles, ends_src = [], [], []
    for a_i, (flt, dash, arm_label) in enumerate(arms):
        axx, arows = arm_rows(flt)
        for k, (_, series) in enumerate(panels):
            for i, (col, label) in enumerate(series):
                ys = []
                for r in arows:
                    try:
                        ys.append(float(r[col]))
                    except (KeyError, ValueError):
                        ys.append(float("nan"))
                # With one quantity per panel the y label already names it, so
                # colour would be decoration; keep one accent instead.
                if spec.get("colour_by") == "arm":
                    ci = a_i
                else:
                    ci = i if npan == 1 else 0
                kw = dict(color=colours[ci % len(colours)],
                          linewidth=LINE_WIDTH, marker="o",
                          markersize=MARKER_SIZE, markeredgewidth=0.0,
                          solid_capstyle="round", clip_on=False)
                if dash[0] is not None:
                    kw["dashes"] = list(dash)
                    kw["marker"] = "s"
                marker = kw.pop("marker")
                msz = kw.pop("markersize")
                if SMOOTH and spec.get("smooth", True):
                    sx, sy = smooth_xy(axx, ys, spec.get("x_scale") == "log")
                else:
                    sx, sy = axx, ys
                ln, = axs[k].plot(sx, sy, **kw)
                # Markers sit on the computed cases, so the reader can still
                # see where the model was actually evaluated.
                axs[k].plot(axx, ys, linestyle="none", marker=marker,
                            markersize=msz, markeredgewidth=0.0,
                            color=kw["color"], clip_on=False)
                # Legend proxy carrying both the line style and the marker.
                proxy = dict(color=kw["color"], linewidth=kw["linewidth"],
                             marker=marker, markersize=msz,
                             markeredgewidth=0.0)
                if "dashes" in kw:
                    proxy["dashes"] = kw["dashes"]
                ln = matplotlib.lines.Line2D([], [], **proxy)
                if npan == 1 and (spec.get("colour_by") == "arm"
                                  or a_i == 0):
                    lab_i = arm_label if spec.get("colour_by") == "arm" \
                        else label
                    pool_handles.append((ln, lab_i))
                    ends_src.append((ys, lab_i))
                name = label if arm_label is None else "%s (%s)" % (label,
                                                                    arm_label)
                plotted.append((name, ys))
        if a_i == 0:
            xs = axx

    # Black framed axes, matching the time-series figures.
    for k, (ylab, _) in enumerate(panels):
        a_ = axs[k]
        a_.set_facecolor(mf.SURFACE)
        for side in ("top", "right", "left", "bottom"):
            a_.spines[side].set_visible(True)
            a_.spines[side].set_color(mf.AXIS)
            a_.spines[side].set_linewidth(mf.AXIS_LW)
        a_.grid(True, axis="y", color=mf.GRID, linewidth=0.5)
        a_.set_axisbelow(True)
        a_.set_ylabel(ylab, fontsize=FONT_SIZE)
        ticks = spec.get("x_ticks") or xs
        if spec.get("x_scale") == "log":
            a_.set_xscale("log")
            a_.set_xticks(ticks)
            a_.set_xticklabels([fmt_sci(t) for t in ticks])
            a_.xaxis.set_minor_locator(matplotlib.ticker.NullLocator())
        else:
            a_.set_xticks(ticks)
            a_.set_xticklabels([spec.get("x_fmt", "%.2f") % t for t in ticks])
        if spec.get("x_lim"):
            a_.set_xlim(*spec["x_lim"])
        if spec.get("invert_x"):
            a_.invert_xaxis()
        if k < npan - 1:
            a_.set_xticklabels([])
        else:
            a_.set_xlabel(spec["x_label"], fontsize=FONT_SIZE)
    if spec.get("sec_x"):
        slabel, fwd, inv, sticks = spec["sec_x"]
        sec = axs[0].secondary_xaxis("top", functions=(fwd, inv))
        sec.set_xticks(sticks)
        sec.set_xticklabels([("%g" % t) for t in sticks],
                            fontsize=FONT_SIZE - 1)
        sec.xaxis.set_minor_locator(matplotlib.ticker.NullLocator())
        sec.set_xlabel(slabel, fontsize=FONT_SIZE, labelpad=2)
        sec.spines["top"].set_color(mf.AXIS)
        sec.spines["top"].set_linewidth(mf.AXIS_LW)
    if spec.get("title"):
        axs[0].set_title(spec["title"], loc="left", fontsize=FONT_SIZE,
                         pad=14 if spec.get("sec_x") else 3)

    # Direct end-labels: one of the four slots is below 3:1 contrast, so
    # identity must not rest on colour alone.
    lo, hi = ax.get_ylim()
    gap = (hi - lo) * 0.055
    # With colour_by="arm" the two-entry legend already names every curve, so
    # end labels would just repeat it at the crowded right edge.
    if npan != 1 or spec.get("colour_by") == "arm":
        ends_src = []
    # Label the end the axis actually finishes on: with invert_x the right-hand
    # edge is the FIRST x, so the last y would label the wrong side.
    end_i = 0 if spec.get("invert_x") else -1
    for k, hl in enumerate(spec.get("hlines", [])):
        e, tbl, case, column, hlabel = hl
        ref = {r["case"]: r for r in
               read_table(os.path.join(mf.PROJECT_ROOT, e, tbl))}
        v = float(ref[case][column])
        axs[0].axhline(v, color=colours[k % len(colours)], linewidth=0.8,
                       dashes=[3.5, 1.8], zorder=1)
        axs[0].annotate("%s  %.3f" % (hlabel, v),
                        xy=(1.0, v), xycoords=("axes fraction", "data"),
                        xytext=(5, 0), textcoords="offset points",
                        ha="left", va="center", fontsize=FONT_SIZE - 1.5,
                        color=mf.INK, annotation_clip=False)

    # Pool name only: which arm a curve belongs to is the dash key's job.
    ends = sorted([(ys[end_i], lab) for ys, lab in ends_src],
                  key=lambda e: e[0])
    yy = [e[0] for e in ends]
    for i in range(1, len(yy)):
        if yy[i] - yy[i - 1] < gap:
            yy[i] = yy[i - 1] + gap
    x_end = xs[0] if spec.get("invert_x") else xs[-1]
    for y, (_, lab) in zip(yy, ends):
        ax.annotate(lab, xy=(x_end, y), xytext=(5, 0),
                    textcoords="offset points", va="center", ha="left",
                    fontsize=FONT_SIZE - 1.5, color=mf.INK,
                    annotation_clip=False)

    # Two legends: colour = which carbon pool, dash = which arm of the sweep.
    # Crossing them into eight entries would make the reader decode a matrix.
    handles = [h for h, _ in pool_handles]
    labels = [l for _, l in pool_handles]
    key_h = n_style * 4.0 / fig_h                # room for the dash key
    if handles:
        fig.legend(handles, labels, loc="lower left",
                   bbox_to_anchor=(MARGIN_L_MM / fig_w, key_h), ncol=2,
                   fontsize=FONT_SIZE - 0.5, handlelength=2.2,
                   columnspacing=1.0, frameon=False)
    if len(arms) > 1 and spec.get("colour_by") != "arm":
        # Stacked below the colour legend, not beside it: at this width the
        # two would overlap, and the dash key is a different kind of thing.
        from matplotlib.lines import Line2D
        keys = []
        for _, dash, arm_label in arms:
            kw = dict(color=mf.INK, linewidth=LINE_WIDTH)
            if dash[0] is not None:
                kw["dashes"] = list(dash)
            keys.append(Line2D([], [], label=arm_label, **kw))
        fig.legend(handles=keys, loc="lower left",
                   bbox_to_anchor=(MARGIN_L_MM / fig_w, 0.0), ncol=2,
                   fontsize=FONT_SIZE - 0.5, handlelength=2.6,
                   columnspacing=1.0, frameon=False)
    return fig, xs, plotted


def main():
    ap = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--which", action="append", choices=list(RESPONSES))
    ap.add_argument("--out", default=mf.OUT_ROOT)
    ap.add_argument("--formats", default="png,eps")
    a = ap.parse_args()

    mf.apply_style()
    plt.rcParams.update({"font.size": FONT_SIZE,
                         "xtick.labelsize": FONT_SIZE - 1,
                         "ytick.labelsize": FONT_SIZE - 1})

    for name in (a.which or list(RESPONSES)):
        spec = RESPONSES[name]
        fig, xs, plotted = build(spec)
        d = os.path.join(a.out, spec["exp"])
        os.makedirs(d, exist_ok=True)
        stem = os.path.join(d, "response_%s" % name)
        for fmt in [x.strip() for x in a.formats.split(",") if x.strip()]:
            p = "%s.%s" % (stem, fmt)
            fig.savefig(p, format=fmt,
                        dpi=mf.DPI_PNG if fmt == "png" else None)
            print("wrote %s" % p)
        plt.close(fig)
        with open(stem + ".csv", "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["x"] + [lab for lab, _ in plotted])
            for k, x in enumerate(xs):
                w.writerow([x] + ["%.6g" % ys[k] for _, ys in plotted])
        print("wrote %s.csv" % stem)


if __name__ == "__main__":
    main()
