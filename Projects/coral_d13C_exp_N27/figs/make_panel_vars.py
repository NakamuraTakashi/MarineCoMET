#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.9"
# dependencies = ["matplotlib"]
# ///
"""One figure per experiment group: twelve variables in a 6 x 2 grid.

    uv run figs/make_panel_vars.py                          # all groups
    uv run figs/make_panel_vars.py --group exp05_factorial

    -> figs/out/<experiment>/panel_vars_<group>.{png,eps,csv}

This is the complement of make_panel.py.  There, rows are variables and columns
are experiment groups, so the groups can be compared variable by variable.  Here
one group fills a whole figure and the twelve variables are laid out two per
row, which is the arrangement to use when the question is how the pools of a
single experiment move together rather than how the experiments differ.

Left column: the forcing and the carbon fluxes.  Right column: respiration and
the isotopic composition of each pool the carbon passes through, so that each
delta sits beside the quantity it belongs to (G / d13C_arg, QCe / d13C_QCe,
DICcal / d13C_DICcal, DICcoe / d13C_DICcoe).

Y limits are shared across the groups drawn in one invocation, so the three
exp05 figures can be laid side by side and read against each other.
"""
import argparse
import csv
import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import make_figures as mf   # noqa: E402
import make_panel as mp     # noqa: E402

# (panel letter, row spec understood by make_panel.load_row, y-axis label)
_C = "($\\mu$mol C cm$^{-2}$ d$^{-1}$)"
_D = "$\\delta^{13}$C (‰ VPDB)"
PANELS = [
    ("a", "forcing:PFD",      "Daily-mean PFD\n($\\mu$mol m$^{-2}$ s$^{-1}$)"),
    ("b", "forcing:Temp",     "Water temperature\n($\\degree$C)"),
    ("c", "var:Pg",           "Gross photosynthesis\n" + _C),
    ("d", "var:R",            "Respiration\n" + _C),
    ("e", "var:G",            "Calcification\n" + _C),
    ("f", "var:d13C_arg",     "Skeleton\n" + _D),
    ("g", "var:QCe",          "Reserve $Q_{Ce}$\n($\\mu$mol C cm$^{-2}$)"),
    ("h", "var:d13C_QCe",     "Reserve $Q_{Ce}$\n" + _D),
    ("i", "var:DICcal",       "Calcifying fluid\nDIC ($\\mu$mol kg$^{-1}$)"),
    ("j", "var:d13C_DICcal",  "Calcifying fluid DIC\n" + _D),
    ("k", "var:DICcoe",       "Coelenteron\nDIC ($\\mu$mol kg$^{-1}$)"),
    ("l", "var:d13C_DICcoe",  "Coelenteron DIC\n" + _D),
]

GROUPS = ["exp05_factorial", "exp05_sst_fixed_light", "exp05_sst_seasonal_light",
          "exp06_flow"]

# Y limits are shared within a family, not across all groups: the flow sweep
# spans a far wider range of skeletal d13C than the seasonal runs, and putting
# them on one scale would flatten the seasonal panels to nothing.
FAMILY = {"exp05_factorial": "exp05",
          "exp05_sst_fixed_light": "exp05",
          "exp05_sst_seasonal_light": "exp05",
          "exp06_flow": "exp06"}

# Groups whose series are an ordered sweep get a discrete colour bar instead of
# a legend; the bar names both the swept quantity and the shear stress derived
# from it.  Keyed the same way as make_panel.SCALEBAR.
SCALEBAR = {"exp06_flow": "$U_0$ (cm s$^{-1}$)"}

NROW, NCOL = 6, 2
CELL_W_MM, CELL_H_MM = 60.0, 24.0
GAP_W_MM, GAP_H_MM = 17.0, 4.5
MARGIN_L_MM, MARGIN_R_MM = 21.0, 3.0
MARGIN_T_MM, MARGIN_B_MM = 7.0, 11.0
LEGEND_H_MM = 16.0          # strip under the grid for the legend
LEGEND_H_BAR_MM = 30.0      # taller when a colour bar goes there: the rotated
                            # tau labels above the bar need the room, or they
                            # run into the x-axis labels of the bottom panels
MONTH_STRIDE = 3
VGRID_MONTHS = 3        # vertical hairline every N months


def collect(group):
    """{panel spec -> [(label, days, values), ...]} for one group."""
    out = {}
    for _tag, spec, _lab in PANELS:
        series = []
        for case, label in mf.group_cases(group):
            try:
                days, vals = mp.load_row(case, spec)
            except (FileNotFoundError, KeyError) as e:
                print("  skip %s/%s/%s: %s" % (group, case, spec, e),
                      file=sys.stderr)
                continue
            series.append((label, days, vals))
        out[spec] = series
    return out


def shared_limits(per_group, family, pad_frac=0.06):
    """One y-range per panel, spanning the groups of one family."""
    lims = {}
    members = [g for g in per_group if FAMILY.get(g) == family]
    for _tag, spec, _lab in PANELS:
        lo = hi = None
        for g in members:
            data = per_group[g]
            for _lab, _d, vals in data.get(spec, []):
                a, b = min(vals), max(vals)
                lo = a if lo is None else min(lo, a)
                hi = b if hi is None else max(hi, b)
        if lo is None:
            continue
        pad = max((hi - lo) * pad_frac, abs(0.5 * (lo + hi)) * 0.02, 1e-9)
        lims[spec] = (lo - pad, hi + pad)
    return lims


def build(group, data, lims):
    legend_h = LEGEND_H_BAR_MM if group in SCALEBAR else LEGEND_H_MM
    fig_w = MARGIN_L_MM + NCOL * CELL_W_MM + (NCOL - 1) * GAP_W_MM + MARGIN_R_MM
    fig_h = (MARGIN_T_MM + NROW * CELL_H_MM + (NROW - 1) * GAP_H_MM
             + MARGIN_B_MM + legend_h)
    fig = plt.figure(figsize=(fig_w * mf.MM, fig_h * mf.MM))

    handles = None
    for idx, (tag, spec, ylabel) in enumerate(PANELS):
        r, c = divmod(idx, NCOL)
        x = MARGIN_L_MM + c * (CELL_W_MM + GAP_W_MM)
        y = (legend_h + MARGIN_B_MM
             + (NROW - 1 - r) * (CELL_H_MM + GAP_H_MM))
        ax = fig.add_axes([x / fig_w, y / fig_h,
                           CELL_W_MM / fig_w, CELL_H_MM / fig_h])

        series = data.get(spec, [])
        # Series that coincide to plotting precision are collapsed to one black
        # line, so a panel with no group-to-group difference says so plainly
        # instead of hiding five curves under a sixth.
        merged = mf.dedup_series(series)
        collapsed = len(merged) == 1 and len(series) > 1
        drawn = merged if collapsed else series
        colours = [mf.INK] if collapsed else mp.colours_for(group, drawn)
        for (lab, days, vals), colour in zip(drawn, colours):
            ln, = ax.plot(days, vals, color=colour, lw=mp.LINE_WIDTH,
                          solid_capstyle="round", label=lab)
        if handles is None and not collapsed and len(drawn) > 1:
            handles = list(zip([lab for lab, _, _ in drawn], colours))

        mf.style_axes(ax, ylabel, lims.get(spec),
                      month_stride=MONTH_STRIDE, vgrid_months=VGRID_MONTHS)
        ax.text(0.015, 0.94, "(%s)" % tag, transform=ax.transAxes,
                ha="left", va="top", fontsize=mp.FONT_SIZE,
                fontweight="bold", color=mf.INK, zorder=6)
        if r == NROW - 1:
            ax.set_xlabel("Month")
        else:
            ax.set_xticklabels([])

    fig.text(MARGIN_L_MM / fig_w, 1.0 - 2.5 / fig_h, mf.group_title(group),
             ha="left", va="top", fontsize=mp.FONT_SIZE + 0.5, color=mf.INK)

    if group in SCALEBAR:
        draw_scalebar(fig, group, fig_w, fig_h)
    elif handles:
        from matplotlib.lines import Line2D
        proxies = [Line2D([], [], color=col, lw=1.4, label=lab)
                   for lab, col in handles]
        fig.legend(handles=proxies, loc="lower left", frameon=False,
                   ncol=min(4, len(proxies)),
                   bbox_to_anchor=(MARGIN_L_MM / fig_w, 2.0 / fig_h),
                   handlelength=2.0, columnspacing=1.8,
                   fontsize=mp.FONT_SIZE - 0.5)
    return fig


def draw_scalebar(fig, group, fig_w, fig_h):
    """Discrete colour bar across the legend strip, in place of a legend.

    make_panel puts this bar vertically in a right-hand margin.  There is no
    such margin here, so it runs horizontally along the strip that would
    otherwise hold the legend, with the swept quantity labelled beneath and the
    derived shear stress above.
    """
    from matplotlib.colors import ListedColormap, BoundaryNorm
    from matplotlib.cm import ScalarMappable

    labels = [lab for _, lab in mf.group_cases(group)]
    n = len(labels)
    colours = mp.colours_for(group, [(l, None, None) for l in labels])

    bar_w, bar_h = 112.0, 3.5
    x = MARGIN_L_MM + 2.0
    y = 6.0
    cax = fig.add_axes([x / fig_w, y / fig_h, bar_w / fig_w, bar_h / fig_h])
    cb = fig.colorbar(
        ScalarMappable(norm=BoundaryNorm(range(n + 1), n),
                       cmap=ListedColormap(colours)),
        cax=cax, orientation="horizontal",
        boundaries=range(n + 1), ticks=[i + 0.5 for i in range(n)])
    cb.ax.set_xticklabels(labels, fontsize=mp.FONT_SIZE - 1.5)
    cb.outline.set_edgecolor(mf.AXIS)
    cb.outline.set_linewidth(mf.AXIS_LW)
    cb.ax.tick_params(length=0, pad=1.5)
    cb.set_label(SCALEBAR[group], fontsize=mp.FONT_SIZE - 0.5, labelpad=2)

    top = cb.ax.secondary_xaxis("top")
    top.set_xticks([i + 0.5 for i in range(n)])
    top.set_xticklabels([mp.fmt_tau(float(l)) for l in labels],
                        fontsize=mp.FONT_SIZE - 2.2, rotation=90)
    top.tick_params(length=0, pad=1.5)
    for side in top.spines.values():
        side.set_visible(False)
    top.set_xlabel("$\\tau$ (N m$^{-2}$)", fontsize=mp.FONT_SIZE - 0.5,
                   labelpad=2)


def write_csv(path, data):
    specs = [spec for _t, spec, _l in PANELS]
    days = None
    for spec in specs:
        if data.get(spec):
            days = data[spec][0][1]
            break
    if days is None:
        return
    head, cols = ["day"], []
    for tag, spec, _l in PANELS:
        for lab, _d, vals in data.get(spec, []):
            head.append("%s:%s:%s" % (tag, spec.split(":", 1)[1], lab))
            cols.append(vals)
    with open(path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(head)
        for k, d in enumerate(days):
            w.writerow(["%.4f" % d]
                       + ["%.6g" % c[k] if k < len(c) else "" for c in cols])


def main():
    ap = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--group", action="append", choices=GROUPS,
                    help="group to draw; repeatable, default all")
    ap.add_argument("--formats", default="png,eps")
    a = ap.parse_args()
    groups = a.group or GROUPS

    mf.apply_style()
    plt.rcParams.update({"font.size": mp.FONT_SIZE,
                         "xtick.labelsize": mp.FONT_SIZE - 1,
                         "ytick.labelsize": mp.FONT_SIZE - 1})

    per_group = {}
    for g in groups:
        print("[%s]" % g)
        per_group[g] = collect(g)
    for g in groups:
        lims = shared_limits(per_group, FAMILY.get(g))
        fig = build(g, per_group[g], lims)
        out_dir = os.path.join(mf.OUT_ROOT, mf.group_exp(g))
        os.makedirs(out_dir, exist_ok=True)
        stem = os.path.join(out_dir, "panel_vars_%s" % g)
        for fmt in [x.strip() for x in a.formats.split(",") if x.strip()]:
            path = "%s.%s" % (stem, fmt)
            fig.savefig(path, format=fmt,
                        dpi=mf.DPI_PNG if fmt == "png" else None)
            print("wrote", path)
        plt.close(fig)
        write_csv(stem + ".csv", per_group[g])
        print("wrote %s.csv" % stem)


if __name__ == "__main__":
    main()
