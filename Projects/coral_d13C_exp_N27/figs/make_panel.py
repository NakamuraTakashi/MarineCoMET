#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.9"
# dependencies = ["matplotlib"]
# ///
"""One combined multi-panel figure: every variable against every experiment.

    cd Projects/coral_d13C_exp/exp05_seasonal
    uv run figs/make_panel.py                # 8 rows (variables) x 3 columns
    uv run figs/make_panel.py --transpose    # 3 rows x 8 columns

    # the reduced main-text figure: PFD / SST / skeletal d13C only
    uv run figs/make_panel.py --name panel_main --row-height 34 \
        --row PFD --row Temp --row d13C_arg

Configuration - colours, fonts, axis style, group membership, variable labels -
is imported from make_figures.py, so the panels match the single figures and
there is only one place to edit.

LAYOUT
    Variables run down the page and experiments across it.  That way the month
    axis is shared down each column and, more importantly, every row shares one
    y-scale, so the three experiments really are comparable at a glance for
    that variable.  --transpose gives the other arrangement; it is much wider
    than a page and each panel gets small, so it is not the default.

    Where several cases share an identical series - the six SST bands all have
    the same light curve - they are collapsed to a single line drawn in black.
    Plotting them on top of each other instead would show whichever colour was
    drawn last, and the legend would then appear to attribute a shared forcing
    to one band.  Black means "common to every case in this column".
"""
import argparse
import csv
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

# Rows: variable key -> (how to load it, short y-axis label)
#   "var:<name>"  a key of make_figures.VARIABLES
#   "forcing:<n>" an entry of make_figures.FORCING (PFD / Temp)
ROWS = [
    ("PFD",      "forcing:PFD",  "PFD\n($\\mu$mol m$^{-2}$ s$^{-1}$)"),
    ("Temp",     "forcing:Temp", "SST\n($\\degree$C)"),
    ("d13C_arg", "var:d13C_arg", "Skeletal $\\delta^{13}$C\n(‰ VPDB)"),
    ("d13C_QCe", "var:d13C_QCe", "Reserve $\\delta^{13}$C\n(‰ VPDB)"),
    ("QCe",      "var:QCe",      "QCe\n($\\mu$mol C cm$^{-2}$)"),
    ("Pg",       "var:Pg",       "$P_g$\n($\\mu$mol C cm$^{-2}$ d$^{-1}$)"),
    ("R",        "var:R",        "$R$\n($\\mu$mol C cm$^{-2}$ d$^{-1}$)"),
    ("G",        "var:G",        "$G$\n($\\mu$mol C cm$^{-2}$ d$^{-1}$)"),
]

# Columns, left to right.
COLS = ["exp05_factorial", "exp05_sst_fixed_light",
        "exp05_sst_seasonal_light"]

# Groups whose series are an ordered continuum rather than distinct
# identities.  They get a discrete colour bar instead of a legend: ten steps of
# one perceptual ramp cannot clear the categorical separation floor (adjacent
# normal-vision dE 7.2-10.2 against a floor of 15) and are not meant to - the
# reader reads the gradient and takes the mapping from the bar.
SCALEBAR = {"exp06_flow": "$U_0$ (cm s$^{-1}$)"}

COL_TITLE = {
    "exp06_flow":         "Flow speed sweep",
    "exp05_factorial":          "(a) Light x temperature factorial",
    "exp05_sst_fixed_light":    "(b) SST bands, light fixed",
    "exp05_sst_seasonal_light": "(c) SST bands, seasonal light",
}

# Geometry, in millimetres.  ONE PANEL has a fixed size, and the figure grows
# with the grid - so a one-column figure has panels of exactly the same shape
# as an eight-column one.  Sizing the figure instead and letting the panels
# divide it up would stretch them whenever the column count changed.
CELL_W_MM    = 51.0     # one panel, drawing area
CELL_H_MM    = 22.0
GAP_W_MM     = 3.0
GAP_H_MM     = 4.0
MARGIN_L_MM  = 19.0     # room for the y-axis labels
MARGIN_R_MM  = 1.5
MARGIN_T_MM  = 8.0      # column titles
MARGIN_B_MM  = 11.0     # x-axis label
LEGEND_H_MM  = 18.0     # strip under the grid for legends / colour bars
FONT_SIZE    = 7.0
LINE_WIDTH   = 0.9
MONTH_STRIDE = 3        # label every Nth month tick (all are ticked)
VGRID_MONTHS = 3        # vertical hairline every N months, aligned with the
                        # labelled ticks; None falls back to a year rule only
SCALEBAR_W_MM = 34.0    # right-hand strip reserved for the colour bar
SCALEBAR_H_MM = 46.0    # height of the bar itself
OUT_DIR      = mf.OUT_ROOT

# tau conversion lives in make_figures so every figure uses one definition.
TAU_COEF = mf.TAU_COEF

# =========================================================================

def load_row(case, spec):
    kind, name = spec.split(":", 1)
    if kind == "var":
        return mf.load(case, name)
    for key, stem, column, _, _, scale in mf.FORCING:
        if key != name:
            continue
        days, vals = (mf.read_ave(case, column) if stem == "ave"
                      else mf.read_his_daily(case, column, stem))
        return days, ([v * scale for v in vals] if scale != 1.0 else vals)
    raise KeyError(spec)


def collect(rows, cols):
    """{(row key, group) -> [(label, days, values), ...]}"""
    out = {}
    for key, spec, _ in rows:
        for g in cols:
            series = []
            for case, label in mf.group_cases(g):
                try:
                    days, vals = load_row(case, spec)
                except (FileNotFoundError, KeyError) as e:
                    print("  skip %s/%s/%s: %s" % (g, case, key, e),
                          file=sys.stderr)
                    continue
                series.append((label, days, vals))
            out[(key, g)] = series
    return out


def row_limits(data, rows, cols, pad_frac=0.06):
    """One y-range per ROW, so the experiments in that row are comparable."""
    lims = {}
    for key, _, _ in rows:
        lo = hi = None
        for g in cols:
            for _, _, vals in data.get((key, g), []):
                a, b = min(vals), max(vals)
                lo = a if lo is None else min(lo, a)
                hi = b if hi is None else max(hi, b)
        if lo is None:
            continue
        pad = max((hi - lo) * pad_frac, abs(0.5 * (lo + hi)) * 0.02, 1e-9)
        lims[key] = (lo - pad, hi + pad)
    return lims


def colours_for(group, series):
    scheme = mf.GROUP_CMAP.get(group, mf.CMAP_DEFAULT)
    return mf.apply_overrides([lab for lab, _, _ in series],
                              mf.palette_for(max(len(series), 1), scheme))


def build(rows, cols, transpose):
    data = collect(rows, cols)
    lims = row_limits(data, rows, cols)

    nr, nc = (len(cols), len(rows)) if transpose else (len(rows), len(cols))
    # A scale bar needs its own strip; putting it under the grid would collide
    # with the x-axis label on a narrow figure.
    bar_strip = SCALEBAR_W_MM if any(g in SCALEBAR for g in cols) else 0.0
    fig_w = (MARGIN_L_MM + nc * CELL_W_MM + (nc - 1) * GAP_W_MM
             + bar_strip + MARGIN_R_MM)
    fig_h = (MARGIN_T_MM + nr * CELL_H_MM + (nr - 1) * GAP_H_MM
             + MARGIN_B_MM + LEGEND_H_MM)
    fig = plt.figure(figsize=(fig_w * mf.MM, fig_h * mf.MM))

    def cell(r, c):
        """Axes rectangle for grid position (row, col), in figure fractions."""
        x = MARGIN_L_MM + c * (CELL_W_MM + GAP_W_MM)
        y = LEGEND_H_MM + MARGIN_B_MM + (nr - 1 - r) * (CELL_H_MM + GAP_H_MM)
        return [x / fig_w, y / fig_h, CELL_W_MM / fig_w, CELL_H_MM / fig_h]

    axes = [[fig.add_axes(cell(r, c)) for c in range(nc)] for r in range(nr)]

    for i, (key, _, ylabel) in enumerate(rows):
        for j, g in enumerate(cols):
            ax = axes[j][i] if transpose else axes[i][j]
            series = data.get((key, g), [])
            cols_ = colours_for(g, series)
            merged = mf.dedup_series(series)
            if len(merged) == 1 and len(series) > 1:
                # One curve shared by every case in this column.
                _, days, vals = merged[0]
                ax.plot(days, vals, color=mf.INK, linewidth=LINE_WIDTH,
                        solid_capstyle="round")
            else:
                for (label, days, vals), colour in zip(series, cols_):
                    ax.plot(days, vals, color=colour, linewidth=LINE_WIDTH,
                            label=label, solid_capstyle="round")
            mf.style_axes(ax, "", lims.get(key), month_stride=MONTH_STRIDE,
                          vgrid_months=VGRID_MONTHS)

            first_col = (j == 0) if not transpose else (i == 0)
            last_row = (i == len(rows) - 1) if not transpose \
                else (j == len(cols) - 1)
            if first_col:
                ax.set_ylabel(ylabel, fontsize=FONT_SIZE)
            else:
                ax.set_yticklabels([])
            if last_row:
                ax.set_xlabel("Month", fontsize=FONT_SIZE)
            else:
                ax.set_xticklabels([])
            top_row = (i == 0) if not transpose else (j == 0)
            if top_row:
                ax.set_title(COL_TITLE.get(g, g), loc="left",
                             fontsize=FONT_SIZE, pad=3)

    for j, g in enumerate(cols):
        if g in SCALEBAR:
            grid_r = MARGIN_L_MM + nc * CELL_W_MM + (nc - 1) * GAP_W_MM
            draw_scalebar(fig, g, fig_w, fig_h, grid_r)
            continue
        handles, labels = [], []
        for i in range(len(rows)):
            ref = axes[j][i] if transpose else axes[i][j]
            h, l = ref.get_legend_handles_labels()
            if len(h) > len(handles):
                handles, labels = h, l
        if not handles:
            continue
        x0 = MARGIN_L_MM + j * (CELL_W_MM + GAP_W_MM)
        fig.legend(handles, labels, loc="lower center",
                   bbox_to_anchor=((x0 + CELL_W_MM / 2) / fig_w, 0.0),
                   ncol=2 if len(handles) > 3 else 1,
                   fontsize=FONT_SIZE - 0.5, handlelength=2.2,
                   columnspacing=1.0, frameon=False)
    return fig, data


def draw_scalebar(fig, group, fig_w, fig_h, grid_right_mm):
    """A discrete colour bar naming each step, used instead of a legend.

    Vertical and set in the bottom-right corner, which leaves room to label
    both quantities: the nominal current speed on one side and the bottom
    shear stress the model derives from it on the other.
    """
    from matplotlib.colors import ListedColormap, BoundaryNorm
    from matplotlib.cm import ScalarMappable

    labels = [lab for _, lab in mf.group_cases(group)]
    n = len(labels)
    colours = colours_for(group, [(l, None, None) for l in labels])

    # Bottom of the right-hand strip: the "bottom right" of the figure, clear
    # of the x-axis label and of the panels.
    bar_w, bar_h = 3.5, SCALEBAR_H_MM
    x = grid_right_mm + (SCALEBAR_W_MM - bar_w) / 2.0
    y = LEGEND_H_MM + MARGIN_B_MM
    cax = fig.add_axes([x / fig_w, y / fig_h, bar_w / fig_w, bar_h / fig_h])
    cb = fig.colorbar(
        ScalarMappable(norm=BoundaryNorm(range(n + 1), n),
                       cmap=ListedColormap(colours)),
        cax=cax, orientation="vertical",
        boundaries=range(n + 1), ticks=[i + 0.5 for i in range(n)])
    cb.ax.set_yticklabels(labels, fontsize=FONT_SIZE - 1.5)
    cb.outline.set_edgecolor(mf.AXIS)
    cb.outline.set_linewidth(mf.AXIS_LW)
    cb.ax.tick_params(length=0, pad=1.5)
    cb.set_label(SCALEBAR[group], fontsize=FONT_SIZE - 0.5, labelpad=2)

    # tau on the opposite side of the bar.
    left = cb.ax.secondary_yaxis("left")
    left.set_yticks([i + 0.5 for i in range(n)])
    left.set_yticklabels([fmt_tau(float(l)) for l in labels],
                         fontsize=FONT_SIZE - 1.5)
    left.tick_params(length=0, pad=1.5)
    for side in left.spines.values():
        side.set_visible(False)
    left.set_ylabel("$\\tau$ (N m$^{-2}$)", fontsize=FONT_SIZE - 0.5,
                    labelpad=2)


def fmt_tau(u_cms):
    t = TAU_COEF * u_cms ** 2
    if t == 0.0:
        return "0"
    e = int(("%.1e" % t).split("e")[1])
    m = t / 10.0 ** e
    return "$%.1f{\\times}10^{%d}$" % (m, e)


def write_csv(path, rows, cols, data):
    key = lambda d: int(round(d))
    columns, days = [], set()
    for k, _, _ in rows:
        for g in cols:
            for label, ds, vs in data.get((k, g), []):
                m = dict(zip((key(d) for d in ds), vs))
                columns.append(("%s|%s|%s" % (g, k, label), m))
                days |= set(m)
    days = sorted(days)
    with open(path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["day"] + [c[0] for c in columns])
        for d in days:
            w.writerow([d] + ["" if d not in m else "%.6g" % m[d]
                              for _, m in columns])


def main():
    global CELL_H_MM, CELL_W_MM
    ap = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--row", action="append",
                    choices=[r[0] for r in ROWS], help="restrict rows")
    ap.add_argument("--col", action="append", choices=list(mf.GROUPS),
                    help="columns to draw, in the order given "
                         "(default: %s)" % ", ".join(COLS))
    ap.add_argument("--transpose", action="store_true",
                    help="experiments down the page, variables across")
    ap.add_argument("--name", default="panel_all",
                    help="output file stem (default panel_all); use a distinct "
                         "name when producing a reduced main-text figure so it "
                         "does not overwrite the full supplementary one")
    ap.add_argument("--cell-height", type=float, default=CELL_H_MM,
                    help="height of ONE panel in mm (default %g); the figure "
                         "size follows from the grid" % CELL_H_MM)
    ap.add_argument("--cell-width", type=float, default=CELL_W_MM,
                    help="width of ONE panel in mm (default %g)" % CELL_W_MM)
    ap.add_argument("--out", default=OUT_DIR)
    ap.add_argument("--formats", default="png,eps")
    a = ap.parse_args()

    rows = [r for r in ROWS if not a.row or r[0] in a.row]
    # An explicit --col list is used in the order given, so a single-column
    # figure for another experiment needs no change to COLS.
    cols = a.col if a.col else list(COLS)

    mf.apply_style()
    plt.rcParams.update({
        "font.size": FONT_SIZE,
        "axes.labelsize": FONT_SIZE,
        "xtick.labelsize": FONT_SIZE - 1,
        "ytick.labelsize": FONT_SIZE - 1,
    })

    CELL_H_MM, CELL_W_MM = a.cell_height, a.cell_width

    exps = sorted({mf.group_exp(c) for c in cols})
    sub = exps[0] if len(exps) == 1 else "combined"
    outdir = os.path.join(a.out, sub)
    os.makedirs(outdir, exist_ok=True)

    fig, data = build(rows, cols, a.transpose)
    stem = os.path.join(outdir, a.name)
    if a.transpose:
        stem += "_transposed"
    for fmt in [x.strip() for x in a.formats.split(",") if x.strip()]:
        path = "%s.%s" % (stem, fmt)
        fig.savefig(path, format=fmt,
                    dpi=mf.DPI_PNG if fmt == "png" else None)
        print("wrote %s  (%d rows x %d cols)" % (path, len(rows), len(cols)))
    plt.close(fig)
    write_csv(stem + ".csv", rows, cols, data)
    print("wrote %s.csv" % stem)


if __name__ == "__main__":
    main()
