#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.9"
# dependencies = ["matplotlib"]
# ///
"""Diel time series over the last two days of a pair of steady-forcing cases.

    uv run figs/make_diel.py                     # every figure in FIGURES
    uv run figs/make_diel.py --which exp02_kl1e-5

Fourteen panels (7 rows x 2 columns) from the 5-minute history files of an
equilibrium case (solid) and its kinetic counterpart (dashed), overlaid.  Within
a panel the three compartments - ambient seawater, coelenteron and calcifying
fluid - are separated by colour.  The panel set is fixed; only the experiment
and the case pair change between figures (see FIGURES).

Two things about the history output that the plot has to handle:

  * Ambient CO2* concentration is not an output column.  It is exact all the
    same: CO2aq/fCO2 is the solubility K0, which the model holds constant to
    1e-18 over this window because T and S are constant, so ambient CO2* is
    K0 * fCO2amb.  It is drawn as a derived reference line, not as model output.

  * d13C of the ambient carbonate SPECIES carries a -1000 fill value wherever it
    is not computed.  On the equilibrium branch the ambient speciation is never
    carried, so d13C_CO2amb is -1000 throughout; on the kinetic branch ambient
    CO2* is an explicit tracer and the column is real (-8.87 permil).  Anything
    at or below -999 is masked rather than plotted, which is why panel (l) shows
    an ambient line for the dashed case only.
"""
import argparse
import csv
import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D

HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import make_figures as mf  # noqa: E402  (style constants)

SOLID, DASHED = "-", (0, (4, 2))

# name -> (experiment directory, [(case, legend label, line style)], file stem)
FIGURES = {
    "exp01_R0.70": (
        "exp01_rratio_steady",
        [("R0.70", "equilibrium", SOLID),
         ("noneq_R0.70", "kinetic (CORAL_NONE_CO2_EQ)", DASHED)],
        "diel_R0.70_eq_vs_noneq"),
    "exp02_kl1e-5": (
        "exp02_hydration",
        [("eq_kl1e-5", "equilibrium", SOLID),
         ("noneq_kl1e-5", "kinetic (CORAL_NONE_CO2_EQ)", DASHED)],
        "diel_kl1e-5_eq_vs_noneq"),
}

DAY0, DAY1 = 178.0, 180.0      # the 179th and 180th days of the 180-day run
FILL_MIN = -999.0              # values at or below this are fill, not data

# --- geometry (mm) --------------------------------------------------------
CELL_W_MM, CELL_H_MM = 62.0, 20.0
GAP_W_MM, GAP_H_MM = 17.0, 4.0
MARGIN_L_MM, MARGIN_R_MM = 20.0, 4.0
MARGIN_T_MM, MARGIN_B_MM = 6.0, 11.0
LEGEND_H_MM = 15.0
FONT_SIZE = 7.0
LINE_WIDTH = 0.9

# --- compartment colours (validated all-pairs: normal dE 29.4, CVD 11.6) ---
C_AMB = mf.PALETTE_4_ALLPAIRS[0]     # #2a78d6
C_COE = mf.PALETTE_4_ALLPAIRS[3]     # #006400
C_CAL = mf.PALETTE_4_ALLPAIRS[1]     # #eb6834
C_ONE = mf.INK                       # single-series panels
NIGHT = "#eeedea"                    # opaque tint; EPS has no transparency

# --- panels: (label, y-axis label, [(column, colour, name)], opts) ---------
# opts:  "zero"  -> force the lower limit to 0
#        "ylim"  -> fixed (bottom, top); R and G share one so the two rates can
#                   be read against each other directly
#        "share" -> copy the y limits of the named panel
DERIVED_CO2_AMB = "__CO2aqamb__"     # computed in load(), not a file column

PANELS = [
    ("a", "PFD\n($\\mu$mol m$^{-2}$ s$^{-1}$)",
     [("PFD", C_ONE, None)], {"zero": True}),
    ("b", "DO\n($\\mu$mol L$^{-1}$)",
     [("DOamb", C_AMB, "ambient"), ("DOcoe", C_COE, "coelenteron")], {}),
    ("c", "TA\n($\\mu$mol kg$^{-1}$)",
     [("TAamb", C_AMB, "ambient"), ("TAcoe", C_COE, "coelenteron"),
      ("TAcal", C_CAL, "calcifying fluid")], {}),
    ("d", "pH",
     [("pHamb", C_AMB, "ambient"), ("pHcoe", C_COE, "coelenteron"),
      ("pHcal", C_CAL, "calcifying fluid")], {}),
    ("e", "$P_g$\n(nmol cm$^{-2}$ s$^{-1}$)",
     [("Pg", C_ONE, None)], {"zero": True}),
    ("f", "$R$\n(nmol cm$^{-2}$ s$^{-1}$)",
     [("R", C_ONE, None)], {"ylim": (0.0, 0.2)}),
    ("g", "$G$\n(nmol cm$^{-2}$ s$^{-1}$)",
     [("G", C_ONE, None)], {"ylim": (0.0, 0.2)}),
    ("h", "$\\delta^{13}$C of $G$\n(‰ VPDB)",
     [("d13C_G", C_ONE, None)], {}),
    ("i", "DIC\n($\\mu$mol kg$^{-1}$)",
     [("DICamb", C_AMB, "ambient"), ("DICcoe", C_COE, "coelenteron"),
      ("DICcal", C_CAL, "calcifying fluid")], {}),
    ("j", "$\\delta^{13}$C of DIC\n(‰ VPDB)",
     [("d13C_DICamb", C_AMB, "ambient"), ("d13C_DICcoe", C_COE, "coelenteron"),
      ("d13C_DICcal", C_CAL, "calcifying fluid")], {}),
    ("k", "CO$_2$*\n($\\mu$mol L$^{-1}$)",
     [(DERIVED_CO2_AMB, C_AMB, "ambient"), ("CO2aqcoe", C_COE, "coelenteron"),
      ("CO2aqcal", C_CAL, "calcifying fluid")], {}),
    ("l", "$\\delta^{13}$C of CO$_2$*\n(‰ VPDB)",
     [("d13C_CO2amb", C_AMB, "ambient"), ("d13C_CO2coe", C_COE, "coelenteron"),
      ("d13C_CO2cal", C_CAL, "calcifying fluid")], {}),
    ("m", "$Q_{Ce}$\n($\\mu$mol C cm$^{-2}$)",
     [("QCe", C_ONE, None)], {}),
    ("n", "$\\delta^{13}$C of $Q_{Ce}$\n(‰ VPDB)",
     [("d13C_QCe", C_ONE, None)], {}),
]


def load(exp, case):
    """Return {column: [values]} over the evaluation window, plus hours."""
    path = os.path.join(PROJECT_ROOT, exp, "cases", case, "output",
                        "run-crl01_his.csv")
    with open(path) as f:
        rows = list(csv.DictReader(f))
    key = {k.strip(): k for k in rows[0]}
    sel = [r for r in rows
           if DAY0 - 1e-9 <= float(r[key["time"]]) <= DAY1 + 1e-9]
    out = {c: [float(r[key[c]]) for r in sel] for c in key}
    out["hours"] = [(float(r[key["time"]]) - DAY0) * 24.0 for r in sel]

    # Ambient CO2* is not an output column.  K0 = CO2aq/fCO2 is constant here
    # (T and S fixed), so take it from the model's own coelenteron pair and
    # apply it to the ambient fugacity.
    k0 = out["CO2aqcoe"][0] / out["fCO2coe"][0]
    out[DERIVED_CO2_AMB] = [k0 * v for v in out["fCO2amb"]]
    return out


def mask_fill(xs, ys):
    """Split into runs of real data, dropping -1000 fill values."""
    runs, cx, cy = [], [], []
    for x, y in zip(xs, ys):
        if y <= FILL_MIN:
            if cx:
                runs.append((cx, cy))
            cx, cy = [], []
        else:
            cx.append(x)
            cy.append(y)
    if cx:
        runs.append((cx, cy))
    return runs


def night_spans(hours, pfd):
    """Intervals where PFD is zero, for the background shading."""
    spans, start = [], None
    for h, p in zip(hours, pfd):
        if p <= 0.0 and start is None:
            start = h
        elif p > 0.0 and start is not None:
            spans.append((start, h))
            start = None
    if start is not None:
        spans.append((start, hours[-1]))
    return spans


def build(data, cases):
    mf.apply_style()
    plt.rcParams.update({"font.size": FONT_SIZE,
                         "xtick.labelsize": FONT_SIZE - 1,
                         "ytick.labelsize": FONT_SIZE - 1})

    nrow, ncol = 7, 2
    fig_w = MARGIN_L_MM + ncol * CELL_W_MM + (ncol - 1) * GAP_W_MM + MARGIN_R_MM
    fig_h = (MARGIN_T_MM + nrow * CELL_H_MM + (nrow - 1) * GAP_H_MM
             + MARGIN_B_MM + LEGEND_H_MM)
    fig = plt.figure(figsize=(fig_w * mf.MM, fig_h * mf.MM))

    ref = data[cases[0][0]]
    nights = night_spans(ref["hours"], ref["PFD"])

    axes = {}
    for idx, (tag, ylabel, series, opts) in enumerate(PANELS):
        r, c = divmod(idx, ncol)
        x = MARGIN_L_MM + c * (CELL_W_MM + GAP_W_MM)
        y = (LEGEND_H_MM + MARGIN_B_MM
             + (nrow - 1 - r) * (CELL_H_MM + GAP_H_MM))
        ax = fig.add_axes([x / fig_w, y / fig_h,
                           CELL_W_MM / fig_w, CELL_H_MM / fig_h])

        for h0, h1 in nights:
            ax.axvspan(h0, h1, color=NIGHT, lw=0, zorder=0)
        ax.axvline(24.0, color=mf.YEAR_RULE, lw=0.5, zorder=1)

        for case, _, style in cases:
            d = data[case]
            for col, colour, _name in series:
                if col not in d:
                    continue
                for cx, cy in mask_fill(d["hours"], d[col]):
                    ax.plot(cx, cy, color=colour, lw=LINE_WIDTH, ls=style,
                            solid_capstyle="round", zorder=3)

        ax.set_xlim(0, 48)
        ax.set_xticks([0, 12, 24, 36, 48])
        ax.set_ylabel(ylabel, fontsize=FONT_SIZE - 0.5)
        ax.grid(axis="y", color=mf.GRID, lw=0.4, zorder=0)
        ax.set_axisbelow(True)
        ax.margins(y=0.10)
        ax.text(0.015, 0.94, "(%s)" % tag, transform=ax.transAxes,
                ha="left", va="top", fontsize=FONT_SIZE, fontweight="bold",
                color=mf.INK, zorder=6)

        if r == nrow - 1:
            ax.set_xlabel("Time (h from the start of day 179)")
        else:
            ax.set_xticklabels([])
        axes[tag] = ax

    # Explicit and zero-anchored limits first, so a panel sharing another's
    # limits picks up the final range rather than the autoscaled one.
    for tag, _yl, _s, opts in PANELS:
        if "ylim" in opts:
            axes[tag].set_ylim(*opts["ylim"])
        elif opts.get("zero"):
            axes[tag].set_ylim(0.0, axes[tag].get_ylim()[1])
    for tag, _yl, _s, opts in PANELS:
        if "share" in opts:
            axes[tag].set_ylim(axes[opts["share"]].get_ylim())

    # --- legend -----------------------------------------------------------
    comp = [Line2D([], [], color=col, lw=1.4, label=lab)
            for col, lab in ((C_AMB, "ambient seawater"),
                             (C_COE, "coelenteron"),
                             (C_CAL, "calcifying fluid"),
                             (C_ONE, "single series (a, e–h, m, n)"))]
    branch = [Line2D([], [], color=mf.INK, lw=1.4, ls=st, label=lab)
              for _, lab, st in cases]

    fig.legend(handles=comp, loc="lower left", frameon=False, ncol=4,
               bbox_to_anchor=(MARGIN_L_MM / fig_w, 8.0 / fig_h),
               handlelength=2.0, columnspacing=1.6, fontsize=FONT_SIZE - 0.5)
    fig.legend(handles=branch, loc="lower left", frameon=False, ncol=2,
               bbox_to_anchor=(MARGIN_L_MM / fig_w, 2.5 / fig_h),
               handlelength=2.6, columnspacing=1.6, fontsize=FONT_SIZE - 0.5)
    return fig


def write_csv(path, data, cases):
    cols = []
    for _tag, _yl, series, _o in PANELS:
        for col, _c, _n in series:
            cols.append(col)
    with open(path, "w", newline="") as f:
        w = csv.writer(f)
        head = ["hours"]
        for case, _, _ in cases:
            head += ["%s:%s" % (case, c) for c in cols if c in data[case]]
        w.writerow(head)
        hours = data[cases[0][0]]["hours"]
        for k in range(len(hours)):
            row = ["%.5f" % hours[k]]
            for case, _, _ in cases:
                d = data[case]
                row += ["%.6g" % d[c][k] for c in cols if c in d]
            w.writerow(row)


def make(name):
    exp, cases, stem_name = FIGURES[name]
    data = {case: load(exp, case) for case, _, _ in cases}
    fig = build(data, cases)

    out_dir = os.path.join(mf.OUT_ROOT, exp)
    os.makedirs(out_dir, exist_ok=True)
    stem = os.path.join(out_dir, stem_name)
    for fmt in ("png", "eps"):
        path = "%s.%s" % (stem, fmt)
        fig.savefig(path, format=fmt,
                    dpi=mf.DPI_PNG if fmt == "png" else None)
        print("wrote", path)
    plt.close(fig)
    write_csv(stem + ".csv", data, cases)
    print("wrote", stem + ".csv")

    n = len(data[cases[0][0]]["hours"])
    print("  %d samples per case over %g-%g d (5 min step)" % (n, DAY0, DAY1))
    for case, _, _ in cases:
        d = data[case]
        masked = sum(1 for v in d["d13C_CO2amb"] if v <= FILL_MIN)
        print("  %-14s d13C_CO2amb masked %d/%d" % (case, masked, n))


def main():
    ap = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--which", action="append", choices=list(FIGURES),
                    help="figure to build; repeatable, default all")
    a = ap.parse_args()
    for name in (a.which or list(FIGURES)):
        print("[%s]" % name)
        make(name)


if __name__ == "__main__":
    main()
