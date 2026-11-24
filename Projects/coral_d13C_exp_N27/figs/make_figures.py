#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.9"
# dependencies = ["matplotlib"]
# ///
"""Publication figures for exp05_seasonal — overlaid time series of the
evaluation window (the last two of the three simulated years).

    cd Projects/coral_d13C_exp/exp05_seasonal
    uv run figs/make_figures.py                 # everything
    uv run figs/make_figures.py --group factorial --var d13C_arg
    uv run figs/make_figures.py --style multiples   # small multiples instead

Writes <OUT_DIR>/<group>_<var>.{png,eps} plus a .csv holding exactly the plotted
numbers — the companion table that lets a reader recover a series without
relying on colour (and the "relief rule" mitigation for the low-contrast slots).

--------------------------------------------------------------------------
EDITING THIS SCRIPT
--------------------------------------------------------------------------
Everything meant to be tweaked lives in the CONFIG block below: figure size,
fonts, colours, which cases go in which group, and the label/limits of each
variable.  The plotting code underneath is generic and should not need edits
for cosmetic changes.

Colour choices are NOT arbitrary — they were checked with

    python3 ../bin/validate_palette.py "<comma-separated hex>"

against the gates in the dataviz skill (normal-vision OKLab dE >= 15 between
adjacent series, colour-vision-deficient dE >= 8, contrast >= 3:1 against the
surface).  If you change a colour, re-run that check.  The 6-series order below
is the skill's default categorical order with slots 5 and 6 swapped: the
documented order puts yellow next to magenta, which failed the tritanopia gate
(dE 4.9); swapping green in between gives worst-pair normal dE 22.9 / CVD 9.5.

EPS carries no transparency, so nothing here uses alpha.  Identity is carried by
colour *and* line style *and* a direct end-label, so the figures survive
greyscale printing.
"""
import argparse
import csv
import math
import os
import sys
from collections import defaultdict

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager
from matplotlib.ticker import FixedLocator

# =========================================================================
# CONFIG
# =========================================================================

# This script lives in <project>/figs/, so the project root is its parent.
# Everything below is resolved against that, which makes the script runnable
# from anywhere and lets one config span every experiment directory.
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_ROOT     = os.path.join(PROJECT_ROOT, "figs", "out")

# Evaluation window: the last two years of the 3-year run.
DAY_MIN, DAY_MAX = 365, 1095

# First day-of-year of each month in a non-leap year (the model's calendar).
MONTH_START_DOY = [1, 32, 60, 91, 121, 152, 182, 213, 244, 274, 305, 335]

# --- figure geometry (millimetres; journals specify columns in mm) --------
FIG_W_MM   = 180.0      # 180 = double column, 89 = single column
FIG_H_MM   = 85.0
DPI_PNG    = 600
MARGIN_R_MM = 26.0      # room on the right for the direct end-labels
LEGEND_Y    = -0.22     # legend anchor, axes fraction below the x-axis
FORCING_H_SCALE = 1.15  # forcing figures are two stacked panels

# --- typography ----------------------------------------------------------
# Arial first; the rest are metric-compatible fallbacks for machines that do
# not have it (Arial is itself metrically compatible with Helvetica, so line
# breaks and widths carry over).
#
# Every entry must be a glyf-flavoured TrueType.  "ps.fonttype": 42 below
# embeds the font's raw sfnt bytes in the EPS, and PostScript Type 42 accepts
# only TrueType outlines.  Handing it a CFF-flavoured OpenType (.otf, sfnt tag
# "OTTO") writes a file that dies with /invalidfont in definefont, which is
# why the URW Helvetica clone Nimbus Sans -- shipped as .otf on Debian and
# Ubuntu -- is deliberately absent here.  _assert_eps_safe_font() enforces it.
FONT_STACK = ["Arial", "Liberation Sans", "DejaVu Sans"]
FONT_SIZE   = 8.0       # base; ticks are one step smaller
LINE_WIDTH  = 1.2

# --- ink (dataviz skill, light surface) ----------------------------------
SURFACE   = "#fcfcfb"
INK       = "#0b0b0b"
INK_MUTED = "#898781"
GRID      = "#e1e0d9"
AXIS      = "#000000"   # main axes and the frame
AXIS_LW   = 0.8         # frame / axis line width
TICK_DIR  = "out"       # "in" is the other common journal convention
YEAR_RULE = "#c3c2b7"   # the hairline separating the two years

# --- series colours ------------------------------------------------------
# 4 series, skill default categorical slots 1-4.  Validated: PASS.
PALETTE_4 = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100"]
# The same four slots re-stepped so they clear the ALL-PAIRS list, not just the
# adjacent one.  PALETTE_4 is fine for lines that are read in legend order, but
# in a small-multiple or a response curve every pair is on screen at once, and
# there slot 2 (vermilion) against slot 4 (amber) measures normal dE 13.7 -
# below the floor of 15.  Substituting #ffb700 and #006400 gives worst-pair
# normal dE 19.4 / CVD 11.6 over all six pairs.
PALETTE_4_ALLPAIRS = ["#2a78d6", "#eb6834", "#ffb700", "#006400"]

# 6 series, slots 1-4 + green + magenta (5 and 6 swapped, see docstring).
PALETTE_6 = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#008300", "#e87ba4"]

# All lines are solid.  That is legal here because the palettes clear the CVD
# gate on their own (worst-pair CVD dE 9.5 categorical, 12.9 jet, against a
# target of 8), so line style is not needed as a second channel.  Identity is
# still carried off-colour by the direct end-labels and the companion CSV.
DASHES = [(None, None)] * 8

# Per-group colour scheme.
#   "categorical" - the validated identity palette (PALETTE_4 / PALETTE_6)
#   "<cmap name>" - any matplotlib colormap, sampled at len(series) points;
#                   used for the SST bands so the ordering reads cold -> warm.
#
# jet was checked with bin/validate_palette.py and PASSES at six discrete
# samples: worst-pair normal dE 17.1 (floor 15), CVD dE 12.9 (target 8).  Its
# bad reputation is about CONTINUOUS fields, where its non-uniform lightness
# invents boundaries; as six well-separated line colours it outperforms the
# smoother alternatives, whose pale middles fail (coolwarm 9.9, RdYlBu_r 12.4).
#
# The cost is contrast on a light surface: the cyan and yellow-green middle
# steps sit at 1.26:1 and 1.14:1, so those lines print faint.  The relief rule
# therefore applies - hence the direct end-labels, which are not optional here.
GROUP_CMAP = {
    "exp05_factorial":          "categorical",
    "exp05_sst_seasonal_light": "jet",
    "exp05_sst_fixed_light":    "jet",
    "exp06_flow":               "parula",
}
CMAP_DEFAULT = "categorical"

# Per-series colour overrides, applied on top of the group scheme.
# Keyed by the series label, so one entry covers both SST groups.
#
# The upper three bands are pinned to green / yellow / red so the warm end
# reads as a conventional temperature ramp.  Each substitution was measured
# with bin/validate_palette.py before being adopted - re-run it if you edit
# this table.
#
#   21-29 green.  jet's yellow-green here is the palette's weakest colour on a
#     light surface (contrast 1.14:1, nearly invisible in print).  A normal
#     green, though, lands next to the orange band: the classic red-green
#     confusion (#008300 measured CVD dE 3.1, #00a000 6.1, #2e8b57 6.3, all
#     short of the target 8).  Darkening restores the separation by lightness
#     instead of hue - #006400 gives CVD dE 13.2 and contrast 7.25:1.
#
#   23-31 yellow / 25-33 red.  Yellow trades the two gates against each other:
#     brighter separates better from its neighbours, darker prints better.
#     #ffd700 with #cc0000 measured CVD dE 25.0 but contrast 1.37:1; #eda100
#     keeps CVD dE 17.3 - still far above the target - and lifts contrast to
#     2.11:1, so it is the one adopted.
#
# Whole set: worst pair normal dE 26.0 (floor 15), CVD dE 17.3 (target 8).
# Cyan and yellow remain below 3:1, so the direct end-labels are not optional.
COLOR_OVERRIDE = {
    "21-29 $\\degree$C": "#006400",   # dark green
    "23-31 $\\degree$C": "#eda100",   # amber
    "25-33 $\\degree$C": "#cc0000",   # red
    # The factorial group's T21-29 is the same 21-29 band as the SST columns,
    # so it takes the same green - identity should not change between figures.
    # That green sat too close to the aqua T_only had, so T_only moves to
    # orange.  The obvious orange, though, is next to L_only's vermilion:
    # #eda100 measured normal dE 13.7 (floor 15) against it, #ffa500 only 15.1,
    # #e07b00 5.5.  #ffb700 is the one with margin - normal dE 19.4, CVD 11.6,
    # and the whole four-colour set passes on the ALL-pairs list.
    "T_only (temperature only)": "#ffb700",   # amber-orange
    "T21-29 (both)":             "#006400",   # dark green, matches 21-29 band
}


def apply_overrides(labels, colours):
    return [COLOR_OVERRIDE.get(lab, c) for lab, c in zip(labels, colours)]

# tau = 0.5 * densSW_tau * Cd_tau * (U_0*0.01)^2   (mod_input.F:1024)
#     = 1.024e-3 * U_0^2   N m-2, with U_0 in cm s-1.
# The bottom shear stress is what the model actually uses (it drives S_i,
# Falter et al. 2016 eq. 8) and what compares with other field measurements;
# U_0 is the intuitive quantity.  Figures that sweep flow show both.
# Update this if Cd_tau or densSW_tau change in mod_input.F.
TAU_COEF = 0.5 * 1024.0 * 0.02 * 1.0e-4


def tau_of_u(u_cms):
    return TAU_COEF * u_cms ** 2


def u_of_tau(tau):
    """Inverse of tau_of_u.  Negative tau has no physical U, so it clamps to
    zero rather than folding to a positive speed - a secondary axis built on
    abs() would put U = 4.4 where tau = -0.02, and misalign the whole axis.

    Works on arrays: matplotlib hands secondary-axis transforms the whole
    limit array, not one value at a time.
    """
    import numpy as np
    return (np.clip(np.asarray(tau, dtype=float), 0.0, None) / TAU_COEF) ** 0.5


# --- what to plot --------------------------------------------------------
def _cases(exp, items):
    """Case paths relative to the project root."""
    return [(os.path.join(exp, "cases", name), label) for name, label in items]


# group key -> (experiment directory, subtitle, [(case path, legend label)]).
# The group key is prefixed with the experiment so a figure name always says
# where it came from; the experiment field also routes the output.
GROUPS = {
    "exp05_factorial": (
        "exp05_seasonal",
        "Light x temperature factorial (SST 21-29 $\\degree$C)",
        _cases("exp05_seasonal", [
            ("ctrl",   "ctrl (no annual forcing)"),
            ("L_only", "L_only (light only)"),
            ("T_only", "T_only (temperature only)"),
            ("T21-29", "T21-29 (both)")]),
    ),
    "exp05_sst_seasonal_light": (
        "exp05_seasonal",
        "SST bands, seasonal light",
        _cases("exp05_seasonal", [
            ("T15-23", "15-23 $\\degree$C"), ("T17-25", "17-25 $\\degree$C"),
            ("T19-27", "19-27 $\\degree$C"), ("T21-29", "21-29 $\\degree$C"),
            ("T23-31", "23-31 $\\degree$C"), ("T25-33", "25-33 $\\degree$C")]),
    ),
    "exp05_sst_fixed_light": (
        "exp05_seasonal",
        "SST bands, light fixed at the spring equinox",
        _cases("exp05_seasonal", [
            ("Lfix_T15-23", "15-23 $\\degree$C"), ("Lfix_T17-25", "17-25 $\\degree$C"),
            ("Lfix_T19-27", "19-27 $\\degree$C"), ("Lfix_T21-29", "21-29 $\\degree$C"),
            ("Lfix_T23-31", "23-31 $\\degree$C"), ("Lfix_T25-33", "25-33 $\\degree$C")]),
    ),
    "exp06_flow": (
        "exp06_seasonal_flow",
        "Flow speed sweep",
        _cases("exp06_seasonal_flow", [
            ("U00.00", "0.0"), ("U00.20", "0.2"), ("U00.50", "0.5"),
            ("U01.00", "1.0"), ("U02.00", "2.0"), ("U03.00", "3.0"),
            ("U04.00", "4.0"), ("U05.00", "5.0"), ("U10.00", "10.0"),
            ("U20.00", "20.0")]),
    ),
}


def group_exp(g):    return GROUPS[g][0]
def group_title(g):  return GROUPS[g][1]
def group_cases(g):  return GROUPS[g][2]


# variable key -> (source file, column, y-axis label, y limits or None)
#   "ave" = the daily file; its d13Carg is the calcification-flux-weighted
#           composition, which is what a skeletal sample records.  Do NOT
#           substitute the history file's d13C_arg column: that one is the
#           running accumulation since midnight and is reset every day.
#   "his" = hourly history, averaged to daily means here.
VARIABLES = {
    "d13C_arg":  ("ave", "d13Carg",
                  "Skeletal $\\delta^{13}$C (‰ VPDB)", None),
    "d13C_QCe":  ("his", "d13C_QCe",
                  "Reserve $\\delta^{13}$C (‰ VPDB)", None),
    "QCe":       ("his", "QCe",
                  "Reserve carbon QCe ($\\mu$mol C cm$^{-2}$)", None),
    # Daily rates, taken straight from the daily file: mod_coral.F accumulates
    # them over the averaging interval and writes umol C cm-2 d-1 (:2272-2295),
    # so no conversion is needed - unlike PFD, whose native daily quantity is a
    # dose rather than a mean flux.
    "Pg":        ("ave", "S_Pg_dt",
                  "Gross photosynthesis\n($\\mu$mol C cm$^{-2}$ d$^{-1}$)", None),
    "G":         ("ave", "S_Gn_dt",
                  "Calcification\n($\\mu$mol C cm$^{-2}$ d$^{-1}$)", None),
    "R":         ("ave", "S_R_dt",
                  "Respiration\n($\\mu$mol C cm$^{-2}$ d$^{-1}$)", None),
    # Internal carbonate pools.  Only in the history file, so these are
    # 5-minute values averaged to daily means here - which is the right
    # operation for a concentration or a pool composition, unlike d13C_arg
    # (see the note above).
    "DICcal":       ("his", "DICcal",
                     "Calcifying fluid DIC\n($\\mu$mol kg$^{-1}$)", None),
    "d13C_DICcal":  ("his", "d13C_DICcal",
                     "Calcifying fluid DIC\n$\\delta^{13}$C (‰ VPDB)", None),
    "DICcoe":       ("his", "DICcoe",
                     "Coelenteron DIC\n($\\mu$mol kg$^{-1}$)", None),
    "d13C_DICcoe":  ("his", "d13C_DICcoe",
                     "Coelenteron DIC\n$\\delta^{13}$C (‰ VPDB)", None),
    # Also available in the same file if wanted:
    #   "Pn": ("ave", "S_Pn_dt", "Net photosynthesis ...", None),
}

# --- forcing figures (one per case) --------------------------------------
# The two imposed drivers: the photon flux the coral actually sees (bottom PFD,
# not the surface value) and the imposed SST.
#
# PFD comes from the DAILY file, not from averaging the history file.
# mod_coral.F accumulates S_PFD_dt = sum(PFD*dt) over the averaging interval
# and writes it as mol m-2 d-1 (:2169, :2285) - a daily integral taken at the
# model time step.  Averaging the 5-minute history instead loses 0.05 %
# (438.96 against the correct 438.76 umol m-2 s-1 for T21-29), and reads a
# 210k-row file per case to do it.
#
# PFD_UNITS: "mean" -> daily mean, umol m-2 s-1   (S_PFD_dt * 1e6 / 86400)
#            "dose" -> daily integral, mol m-2 d-1 (S_PFD_dt as written)
PFD_UNITS = "mean"

_PFD_LABEL = {
    "mean": "Daily-mean PFD\n($\\mu$mol m$^{-2}$ s$^{-1}$)",
    "dose": "Daily photon dose\n(mol m$^{-2}$ d$^{-1}$)",
}
_PFD_SCALE = {"mean": 1.0e6 / 86400.0, "dose": 1.0}

FORCING = [
    ("PFD",  "ave", "S_PFD_dt", _PFD_LABEL[PFD_UNITS], PALETTE_4[0],
     _PFD_SCALE[PFD_UNITS]),
    ("Temp", "env_his", "Temp", "Water temperature\n($\\degree$C)",
     PALETTE_4[1], 1.0),
]

# =========================================================================
# DATA
# =========================================================================

def case_dir(case):
    """Absolute directory of a case, from its project-root-relative path."""
    return case if os.path.isabs(case) else os.path.join(PROJECT_ROOT, case)


def read_ave(case, column):
    """Daily file -> (days, values) inside the evaluation window."""
    path = os.path.join(case_dir(case), "output", "run-crl01_ave.csv")
    with open(path) as f:
        hdr = [h.strip() for h in f.readline().split(",")]
        ix = {h: i for i, h in enumerate(hdr)}
        if column not in ix:
            raise KeyError("%s has no column %r" % (path, column))
        days, vals = [], []
        for line in f:
            v = line.split(",")
            try:
                t = float(v[0]); x = float(v[ix[column]])
            except (ValueError, IndexError):
                continue
            if DAY_MIN <= t <= DAY_MAX:
                days.append(t); vals.append(x)
    return days, vals


# One entry per (case, stem): {column -> daily means} plus the day axis.  A
# three-year history file is ~300k rows, and a twelve-panel figure asks for six
# columns from it; scanning once per column made that six full passes per case.
# Caching every column from a single pass costs about 0.4 MB per case.
_HIS_CACHE = {}


def read_his_daily_all(case, stem="crl01_his"):
    """All columns of one history file, averaged to daily means. Cached."""
    key = (os.path.abspath(case_dir(case)), stem)
    if key in _HIS_CACHE:
        return _HIS_CACHE[key]
    path = os.path.join(case_dir(case), "output", "run-%s.csv" % stem)
    with open(path) as f:
        hdr = [h.strip() for h in f.readline().split(",")]
        ti = hdr.index("time")
        acc = defaultdict(lambda: [[] for _ in hdr])
        for line in f:
            v = line.split(",")
            try:
                t = float(v[ti])
            except (ValueError, IndexError):
                continue
            if not (DAY_MIN <= t <= DAY_MAX):
                continue
            bucket = acc[int(t)]
            for i, x in enumerate(v):
                try:
                    bucket[i].append(float(x))
                except ValueError:
                    pass
    days = sorted(acc)
    out = {}
    for i, h in enumerate(hdr):
        if h == "time":
            continue
        col = [acc[d][i] for d in days]
        if all(col):
            out[h] = [sum(c) / len(c) for c in col]
    res = ([float(d) for d in days], out)
    _HIS_CACHE[key] = res
    return res


def read_his_daily(case, column, stem="crl01_his"):
    """History file averaged to daily means inside the evaluation window."""
    days, cols = read_his_daily_all(case, stem)
    if column not in cols:
        raise KeyError("run-%s.csv of %s has no usable column %r"
                       % (stem, case, column))
    return days, cols[column]


def load(case, var):
    src, column, _, _ = VARIABLES[var]
    return (read_ave if src == "ave" else read_his_daily)(case, column)


# =========================================================================
# STYLE
# =========================================================================

MM = 1.0 / 25.4

def _assert_eps_safe_font():
    """Fail loudly if FONT_STACK resolves to a font Type 42 cannot carry.

    Both failure modes below leave the PNGs perfect -- Agg never touches this
    code path -- so nothing warns you until someone opens the EPS.  Check the
    font up front instead.

    1. A CFF-flavoured OpenType (.otf, sfnt tag "OTTO") has no glyf/loca, and
       Type 42 takes TrueType outlines only.  The EPS dies outright with
       /invalidfont in definefont.
    2. A font whose "post" table is format 3.0 carries no glyph names.  The
       PostScript backend then names glyphs inconsistently -- CharStrings
       gets fontTools' names off the subset ("zero"), while glyphshow gets
       FreeType's synthetic names off the original ("uni00000013") -- and
       every glyphshow silently misses.  The EPS opens to a figure with all
       its curves and no text at all.  Windows Arial is format 3.0; see
       bin/install_arial_for_eps.py, which rewrites it to format 2.0.
    """
    path = font_manager.findfont(font_manager.FontProperties(family=FONT_STACK))
    with open(path, "rb") as fh:
        tag = fh.read(4)
    if tag == b"OTTO":
        raise RuntimeError(
            f"{path} is a CFF-flavoured OpenType font.  Embedding it with "
            "ps.fonttype 42 produces EPS files that fail with /invalidfont "
            "in definefont.  Install a TrueType from FONT_STACK "
            f"({', '.join(FONT_STACK)}) or drop the offending family."
        )
    from fontTools.ttLib import TTFont
    with TTFont(path, checkChecksums=0, lazy=True) as tt:
        fmt = tt["post"].formatType
    if fmt == 3.0:
        raise RuntimeError(
            f"{path} has a format 3.0 post table, so it carries no glyph "
            "names.  Embedding it with ps.fonttype 42 produces EPS files "
            "whose text is silently invisible.  Run "
            "bin/install_arial_for_eps.py to rewrite it to format 2.0, or "
            "pick another family from FONT_STACK "
            f"({', '.join(FONT_STACK)})."
        )
    return path


def apply_style():
    _assert_eps_safe_font()
    plt.rcParams.update({
        "font.family": "sans-serif",
        "font.sans-serif": FONT_STACK,
        "font.size": FONT_SIZE,
        "axes.titlesize": FONT_SIZE,
        "axes.labelsize": FONT_SIZE,
        "xtick.labelsize": FONT_SIZE - 1,
        "ytick.labelsize": FONT_SIZE - 1,
        "legend.fontsize": FONT_SIZE - 1,
        "axes.linewidth": AXIS_LW,
        "xtick.major.width": AXIS_LW,
        "ytick.major.width": AXIS_LW,
        "xtick.direction": TICK_DIR,
        "ytick.direction": TICK_DIR,
        "axes.facecolor": SURFACE,
        "figure.facecolor": SURFACE,
        "savefig.facecolor": SURFACE,
        "text.color": INK,
        "axes.labelcolor": INK,
        "xtick.color": AXIS,
        "ytick.color": AXIS,
        "xtick.labelcolor": INK,
        "ytick.labelcolor": INK,
        "axes.edgecolor": AXIS,
        "legend.frameon": False,
        # EPS: embed TrueType rather than rasterising; keep vectors clean.
        # Requires a glyf-flavoured TrueType -- see FONT_STACK.
        "ps.fonttype": 42,
        "pdf.fonttype": 42,
        "ps.useafm": False,
        # Maths runs through the text font too, so a label like
        # "$\\delta^{13}$C (per mil)" is set in one typeface rather than
        # mixing Arial with mathtext's default DejaVu.
        "mathtext.fontset": "custom",
        "mathtext.rm": FONT_STACK[0],
        "mathtext.it": FONT_STACK[0] + ":italic",
        "mathtext.bf": FONT_STACK[0] + ":bold",
        "mathtext.sf": FONT_STACK[0],
        "mathtext.cal": FONT_STACK[0] + ":italic",
        "mathtext.tt": FONT_STACK[0],
        # An offset like "1e-9 + 4.54e2" turns a constant series into a
        # spurious trend; never acceptable in a published figure.
        "axes.formatter.useoffset": False,
        "axes.formatter.use_mathtext": True,
    })


def style_axes(ax, ylabel, ylim=None, month_stride=1, vgrid_months=None):
    """Recessive grid and axes; only the left and bottom spines survive."""
    ax.set_facecolor(SURFACE)
    for side in ("top", "right", "left", "bottom"):
        ax.spines[side].set_visible(True)
        ax.spines[side].set_color(AXIS)
        ax.spines[side].set_linewidth(AXIS_LW)
    ax.grid(True, axis="y", color=GRID, linewidth=0.5, linestyle="-")
    ax.set_axisbelow(True)
    ax.set_ylabel(ylabel)
    if ylim:
        ax.set_ylim(*ylim)

    # One tick per month, labelled 01..12 and repeated for the second year.
    # A vertical hairline marks either the year boundary alone (default) or
    # every vgrid_months months, which is easier to read a phase against.
    ticks, labels = [], []
    for year_start in (DAY_MIN, DAY_MIN + 365):
        for m, doy in enumerate(MONTH_START_DOY, start=1):
            t = year_start + doy - 1
            if DAY_MIN <= t <= DAY_MAX:
                ticks.append(t)
                # Every month is ticked; only every month_stride-th is
                # labelled, so narrow panels do not run their labels together.
                labels.append("%02d" % m if (m - 1) % month_stride == 0 else "")
    ax.xaxis.set_major_locator(FixedLocator(ticks))
    ax.set_xticklabels(labels)
    ax.set_xlim(DAY_MIN, DAY_MAX)
    if vgrid_months:
        for k, t in enumerate(ticks):
            if k % vgrid_months == 0 and DAY_MIN < t < DAY_MAX:
                ax.axvline(t, color=GRID, linewidth=0.5, zorder=0)
    else:
        ax.axvline(DAY_MIN + 365, color=YEAR_RULE, linewidth=AXIS_LW, zorder=0)


# =========================================================================
# PLOTTING
# =========================================================================

# MATLAB's parula, which matplotlib does not ship, rebuilt from its published
# anchor colours.  Used for the flow sweep because the series are an ordered
# continuum rather than distinct identities.
PARULA_ANCHORS = ["#352a87", "#0363e1", "#1485d4", "#06a7c6", "#38b99e",
                  "#92bf73", "#d9ba56", "#fcce2e", "#f9fb0e"]


def get_cmap(name):
    if name == "parula":
        from matplotlib.colors import LinearSegmentedColormap
        return LinearSegmentedColormap.from_list("parula", PARULA_ANCHORS)
    return plt.get_cmap(name)


def palette_for(n, scheme=CMAP_DEFAULT):
    """n colours for a series set, under the named scheme."""
    if scheme != "categorical":
        from matplotlib.colors import to_hex
        cm = get_cmap(scheme)
        if n == 1:
            return [to_hex(cm(0.0))]
        return [to_hex(cm(i / float(n - 1))) for i in range(n)]
    if n <= len(PALETTE_4):
        return PALETTE_4[:n]
    if n <= len(PALETTE_6):
        return PALETTE_6[:n]
    raise SystemExit("no validated palette for %d series - facet instead" % n)


def draw_overlay(group, var, series, subtitle):
    scheme = GROUP_CMAP.get(group, CMAP_DEFAULT)
    fig_w = FIG_W_MM * MM
    fig_h = FIG_H_MM * MM
    fig, ax = plt.subplots(figsize=(fig_w, fig_h))
    fig.subplots_adjust(left=0.085, right=1.0 - MARGIN_R_MM / FIG_W_MM,
                        top=0.90, bottom=0.16)

    colours = apply_overrides([lab for lab, _, _ in series],
                              palette_for(len(series), scheme))
    _, _, ylabel, ylim = VARIABLES[var]

    ends = []
    for i, (label, days, vals) in enumerate(series):
        dash = DASHES[i % len(DASHES)]
        kw = dict(color=colours[i], linewidth=LINE_WIDTH, solid_capstyle="round")
        if dash[0] is not None:
            kw["dashes"] = list(dash)
        ax.plot(days, vals, label=label, **kw)
        ends.append((vals[-1], label, colours[i]))

    style_axes(ax, ylabel, ylim)
    ax.set_xlabel("Month")
    ax.set_title(subtitle, loc="left", color=INK, pad=6)

    # Direct end labels, de-collided.
    lo, hi = ax.get_ylim()
    gap = (hi - lo) * 0.055
    ends.sort(key=lambda e: e[0])
    ys = [e[0] for e in ends]
    for i in range(1, len(ys)):
        if ys[i] - ys[i-1] < gap:
            ys[i] = ys[i-1] + gap
    for y, (_, label, colour) in zip(ys, ends):
        ax.annotate(label.split(" (")[0], xy=(DAY_MAX, y),
                    xytext=(4, 0), textcoords="offset points",
                    va="center", ha="left", fontsize=FONT_SIZE - 1.5,
                    color=INK, annotation_clip=False)

    # One legend row where it fits; the end-labels carry identity either way.
    ncol = len(series) if len(series) <= 4 else 3
    nrow_leg = int(math.ceil(len(series) / ncol))
    ax.legend(loc="upper left", bbox_to_anchor=(0.0, LEGEND_Y), ncol=ncol,
              handlelength=2.6, columnspacing=1.4, borderaxespad=0.0)
    fig.subplots_adjust(bottom=0.20 + 0.055 * nrow_leg)
    return fig


def draw_multiples(group, var, series, subtitle):
    """One panel per case, shared axes.  Position carries identity, so the
    colour gates stop being the binding constraint - use this when a group has
    more series than a validated palette can separate."""
    n = len(series)
    ncol = 3 if n > 4 else 2
    nrow = int(math.ceil(n / ncol))
    fig, axes = plt.subplots(nrow, ncol, sharex=True, sharey=True,
                             figsize=(FIG_W_MM * MM, FIG_H_MM * MM * nrow * 0.62))
    axes = axes.ravel() if n > 1 else [axes]
    _, _, ylabel, ylim = VARIABLES[var]
    accent = PALETTE_4[0]
    for ax, (label, days, vals) in zip(axes, series):
        ax.plot(days, vals, color=accent, linewidth=LINE_WIDTH)
        style_axes(ax, "", ylim)
        ax.set_title(label, loc="left", fontsize=FONT_SIZE - 1, pad=3)
    for ax in axes[len(series):]:
        ax.set_visible(False)
    fig.supylabel(ylabel, fontsize=FONT_SIZE)
    fig.supxlabel("Month", fontsize=FONT_SIZE)
    fig.suptitle(subtitle, x=0.01, ha="left", fontsize=FONT_SIZE)
    fig.tight_layout()
    return fig


def load_forcing(case):
    """Both drivers of one case -> {key: (days, values)}."""
    out = {}
    for key, stem, column, _, _, scale in FORCING:
        if stem == "ave":
            days, vals = read_ave(case, column)
        else:
            days, vals = read_his_daily(case, column, stem)
        out[key] = (days, [v * scale for v in vals] if scale != 1.0 else vals)
    return out


def global_forcing_limits(cases, pad_frac=0.06):
    """One y-range per driver, shared by every forcing figure.

    Figures are only comparable at a glance if the axes are; and a driver that
    is constant in one case still has to sit on the same scale as the case
    where it varies, which also stops autoscale from zooming into round-off.
    """
    span = {}
    for case in cases:
        try:
            data = load_forcing(case)
        except (FileNotFoundError, KeyError):
            continue
        for key, (_, vals) in data.items():
            lo, hi = min(vals), max(vals)
            if key in span:
                lo = min(lo, span[key][0]); hi = max(hi, span[key][1])
            span[key] = (lo, hi)
    out = {}
    for key, (lo, hi) in span.items():
        pad = max((hi - lo) * pad_frac, abs(0.5 * (lo + hi)) * 0.02, 0.5)
        out[key] = (lo - pad, hi + pad)
    return out


def dedup_series(entries, ndigits=4):
    """Collapse cases whose series are identical.

    Within a SST-band group every case shares one light curve, so plotting six
    identical lines would be six times the ink for one piece of information.
    The merged label stays short: spelling out six band names overflows the
    figure, and "all cases" is what the reader needs to know anyway.
    """
    groups, order = {}, []
    for label, days, vals in entries:
        sig = tuple(round(v, ndigits) for v in vals)
        if sig not in groups:
            groups[sig] = [[label], days, vals]
            order.append(sig)
        else:
            groups[sig][0].append(label)
    out = []
    for sig in order:
        members, days, vals = groups[sig]
        if len(members) == len(entries) and len(members) > 1:
            label = "all cases"
        elif len(members) <= 2:
            label = ", ".join(members)
        else:
            label = "%d cases" % len(members)
        out.append((label, days, vals))
    return out


def end_labels(ax, ends, x_at):
    """Direct labels at the right edge, nudged apart so none collide."""
    lo, hi = ax.get_ylim()
    gap = (hi - lo) * 0.075
    ends = sorted(ends, key=lambda e: e[0])
    ys = [e[0] for e in ends]
    for i in range(1, len(ys)):
        if ys[i] - ys[i-1] < gap:
            ys[i] = ys[i-1] + gap
    for y, (_, text) in zip(ys, ends):
        ax.annotate(text, xy=(x_at, y), xytext=(4, 0),
                    textcoords="offset points", va="center", ha="left",
                    fontsize=FONT_SIZE - 1.5, color=INK, annotation_clip=False)


def flat_ylim(vals, rel_tol=1e-6, pad_frac=0.06):
    """Sensible limits for a series that is constant to within round-off.

    A frozen forcing varies only by floating-point noise (order 1e-9 on a value
    of 454).  Autoscaling would zoom into that noise and draw a trend that does
    not exist, so give the axis a real range around the constant instead.
    """
    lo, hi = min(vals), max(vals)
    mid = 0.5 * (lo + hi)
    if hi - lo > rel_tol * max(1.0, abs(mid)):
        return None                      # genuinely varies: let autoscale work
    pad = max(abs(mid) * pad_frac, 0.5)
    return (mid - pad, mid + pad)


def draw_group_forcing(group, subtitle, entries, limits, dual_axis=False):
    """One forcing figure for a whole group.

    entries: {driver key -> [(label, days, values), ...]} already deduplicated.
    Colours follow the entity: a band keeps the colour it has in the series
    figures, so the reader can carry identity between figures.
    """
    keys = [f[0] for f in FORCING]
    ylabels = {f[0]: f[3] for f in FORCING}

    if dual_axis:
        fig, ax1 = plt.subplots(figsize=(FIG_W_MM * MM, FIG_H_MM * MM))
        fig.subplots_adjust(left=0.13, right=0.87, top=0.90, bottom=0.30)
        axes = {keys[0]: ax1, keys[1]: ax1.twinx()}
    else:
        fig, axs = plt.subplots(2, 1, sharex=True,
                                figsize=(FIG_W_MM * MM,
                                         FIG_H_MM * MM * FORCING_H_SCALE))
        fig.subplots_adjust(left=0.13, right=1.0 - MARGIN_R_MM / FIG_W_MM,
                            top=0.92, bottom=0.13, hspace=0.20)
        axes = dict(zip(keys, axs))

    scheme = GROUP_CMAP.get(group, CMAP_DEFAULT)
    for key in keys:
        ax = axes[key]
        series = entries.get(key, [])
        # Only the temperature panel carries the band ordering; the light panel
        # is one or two curves that are not an ordered sweep.
        sch = scheme if (key == "Temp" and len(series) > 2) else CMAP_DEFAULT
        colours = apply_overrides([lab for lab, _, _ in series],
                                  palette_for(max(len(series), 1), sch))
        for i, (label, days, vals) in enumerate(series):
            dash = DASHES[i % len(DASHES)]
            kw = dict(color=colours[i], linewidth=LINE_WIDTH,
                      solid_capstyle="round", label=label)
            if dash[0] is not None:
                kw["dashes"] = list(dash)
            ax.plot(days, vals, **kw)
        if not dual_axis:
            style_axes(ax, ylabels[key], limits.get(key))
        # Direct end-labels rather than a legend: each panel groups the cases
        # differently (the light panel collapses cases that share a light
        # curve, the temperature panel those that share an SST band), so two
        # legends would have to coexist and would collide.  Labels at the line
        # ends also keep identity off colour entirely.
        if not dual_axis and series:
            end_labels(ax, [(v[-1], lab) for lab, _, v in series], DAY_MAX)

    if dual_axis:
        style_axes(axes[keys[0]], ylabels[keys[0]], limits.get(keys[0]))
        ax2 = axes[keys[1]]
        ax2.set_ylim(*limits[keys[1]])
        ax2.set_ylabel(ylabels[keys[1]])
        ax2.spines["right"].set_visible(True)
        ax2.spines["top"].set_visible(False)
        ax2.grid(False)
        axes[keys[0]].set_xlabel("Month")
        axes[keys[0]].set_title(subtitle, loc="left", color=INK, pad=6)
    else:
        axes[keys[0]].set_title(subtitle, loc="left", color=INK, pad=6)
        axes[keys[1]].set_xlabel("Month")
    return fig


def draw_forcing(case, panels, dual_axis=False, limits=None):
    """The imposed forcing of one case: daily-mean PFD and water temperature.

    Default is two stacked panels sharing the x-axis.  A dual-axis version is
    available behind --dual-axis, but two y-scales on one frame invite the
    reader to read a crossing as a coincidence when it only reflects the two
    arbitrary scalings - which is why the stacked form is the default.  Here it
    also shows the ~55 day lag between the light maximum (day 172) and the SST
    maximum (SST_pday = 227) far more honestly.
    """
    if dual_axis:
        fig, ax1 = plt.subplots(figsize=(FIG_W_MM * MM, FIG_H_MM * MM))
        fig.subplots_adjust(left=0.13, right=0.87, top=0.90, bottom=0.20)
        ax2 = ax1.twinx()
        axes = [ax1, ax2]
        for ax, (label, days, vals, ylabel, colour) in zip(axes, panels):
            ax.plot(days, vals, color=colour, linewidth=LINE_WIDTH,
                    label=label, solid_capstyle="round")
            ax.set_ylabel(ylabel, color=colour)
            ax.tick_params(axis="y", colors=colour)
            lim = (limits or {}).get(label) or flat_ylim(vals)
            if lim:
                ax.set_ylim(*lim)
        style_axes(ax1, panels[0][3])
        ax1.set_ylabel(panels[0][3], color=panels[0][4])
        ax1.tick_params(axis="y", colors=panels[0][4])
        ax2.spines["right"].set_visible(True)
        ax2.spines["right"].set_color(panels[1][4])
        ax2.spines["top"].set_visible(False)
        ax2.grid(False)
        ax1.set_xlabel("Month")
        ax1.set_title(case, loc="left", color=INK, pad=6)
        return fig

    fig, axes = plt.subplots(2, 1, sharex=True,
                             figsize=(FIG_W_MM * MM, FIG_H_MM * MM * FORCING_H_SCALE))
    fig.subplots_adjust(left=0.13, right=0.985, top=0.92, bottom=0.13, hspace=0.20)
    for ax, (label, days, vals, ylabel, colour) in zip(axes, panels):
        ax.plot(days, vals, color=colour, linewidth=LINE_WIDTH,
                solid_capstyle="round")
        style_axes(ax, ylabel, (limits or {}).get(label) or flat_ylim(vals))
    axes[0].set_title(case, loc="left", color=INK, pad=6)
    axes[1].set_xlabel("Month")
    return fig


def write_csv(path, series):
    """The table view: exactly the plotted numbers.

    Rows are keyed by the rounded day.  The daily file stamps its day as
    365.0000004481183 while a history file averaged per day gives 365.0, so
    matching on the raw float silently drops every second column.
    """
    key = lambda d: int(round(d))
    cols = [dict(zip((key(d) for d in s[1]), s[2])) for s in series]
    days = sorted(set().union(*(set(c) for c in cols)))
    with open(path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["day"] + [s[0] for s in series])
        for d in days:
            w.writerow([d] + ["" if d not in c else "%.6g" % c[d] for c in cols])


# =========================================================================
# MAIN
# =========================================================================

def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--group", action="append", choices=list(GROUPS),
                    help="restrict to these groups (default: all)")
    ap.add_argument("--var", action="append", choices=list(VARIABLES),
                    help="restrict to these variables (default: all)")
    ap.add_argument("--style", default="overlay", choices=["overlay", "multiples"])
    ap.add_argument("--forcing", action="store_true",
                    help="instead of the series figures, emit one forcing "
                         "figure per case (daily-mean PFD and water temperature)")
    ap.add_argument("--per-case", action="store_true",
                    help="forcing mode: one figure per case instead of one "
                         "per group")
    ap.add_argument("--dual-axis", action="store_true",
                    help="forcing mode: put the two on one frame with two "
                         "y-scales instead of two stacked panels")
    ap.add_argument("--out", default=OUT_ROOT,
                    help="output root; each figure lands in <root>/<experiment>/")
    ap.add_argument("--formats", default="png,eps")
    a = ap.parse_args()

    groups = a.group or list(GROUPS)

    def dest(group, stem):
        """<out>/<experiment>/<stem> - the directory names the experiment."""
        d = os.path.join(a.out, group_exp(group))
        os.makedirs(d, exist_ok=True)
        return os.path.join(d, stem)
    variables = a.var or list(VARIABLES)
    formats = [x.strip() for x in a.formats.split(",") if x.strip()]
    apply_style()

    if a.forcing:
        # Axis ranges are shared by every forcing figure so they can be
        # compared at a glance, and so a constant driver still sits on the
        # scale of the case where it varies.
        all_cases = []
        for g in GROUPS:
            for case, _ in group_cases(g):
                if case not in all_cases:
                    all_cases.append(case)
        limits = global_forcing_limits(all_cases)
        print("shared ranges: " + "  ".join(
            "%s %.4g..%.4g" % (k, v[0], v[1]) for k, v in limits.items()))

        if a.per_case:
            seen, g_of = [], {}
            for g in groups:
                for case, _ in group_cases(g):
                    if case not in seen:
                        seen.append(case); g_of[case] = g
            for case in seen:
                panels = []
                for key, stem, column, ylabel, colour, scale in FORCING:
                    try:
                        days, vals = (read_ave(case, column) if stem == "ave"
                                      else read_his_daily(case, column, stem))
                    except (FileNotFoundError, KeyError) as e:
                        print("  skip %s/%s: %s" % (case, key, e), file=sys.stderr)
                        continue
                    if scale != 1.0:
                        vals = [v * scale for v in vals]
                    panels.append((key, days, vals, ylabel, colour))
                if len(panels) < 2:
                    continue
                fig = draw_forcing(case, panels, a.dual_axis, limits)
                stem_out = dest(g_of[case], "forcing_%s" % os.path.basename(case))
                if a.dual_axis:
                    stem_out += "_dualaxis"
                for fmt in formats:
                    path = "%s.%s" % (stem_out, fmt)
                    fig.savefig(path, format=fmt,
                                dpi=DPI_PNG if fmt == "png" else None)
                    print("wrote %s" % path)
                plt.close(fig)
                write_csv(stem_out + ".csv", [(p[0], p[1], p[2]) for p in panels])
                print("wrote %s.csv" % stem_out)
            return

        for g in groups:
            subtitle, cases = group_title(g), group_cases(g)
            entries, flat = {}, []
            for key, _, _, _, _, _ in FORCING:
                raw = []
                for case, label in cases:
                    try:
                        days, vals = load_forcing(case)[key]
                    except (FileNotFoundError, KeyError) as e:
                        print("  skip %s/%s: %s" % (case, key, e), file=sys.stderr)
                        continue
                    raw.append((label.split(" (")[0], days, vals))
                if not raw:
                    continue
                entries[key] = dedup_series(raw)
                for lab, d, v in entries[key]:
                    flat.append(("%s: %s" % (key, lab), d, v))
            if not entries:
                continue
            fig = draw_group_forcing(g, subtitle, entries, limits, a.dual_axis)
            stem_out = dest(g, "forcing_%s" % g)
            if a.dual_axis:
                stem_out += "_dualaxis"
            for fmt in formats:
                path = "%s.%s" % (stem_out, fmt)
                fig.savefig(path, format=fmt,
                            dpi=DPI_PNG if fmt == "png" else None)
                print("wrote %s" % path)
            plt.close(fig)
            write_csv(stem_out + ".csv", flat)
            print("wrote %s.csv" % stem_out)
        return

    for g in groups:
        subtitle, cases = group_title(g), group_cases(g)
        for var in variables:
            series = []
            for case, label in cases:
                try:
                    days, vals = load(case, var)
                except (FileNotFoundError, KeyError) as e:
                    print("  skip %s/%s: %s" % (case, var, e), file=sys.stderr)
                    continue
                if not days:
                    print("  skip %s/%s: no data in window" % (case, var),
                          file=sys.stderr)
                    continue
                series.append((label, days, vals))
            if not series:
                continue

            draw = draw_overlay if a.style == "overlay" else draw_multiples
            fig = draw(g, var, series, subtitle)
            stem = dest(g, "series_%s_%s" % (g, var))
            if a.style == "multiples":
                stem += "_multiples"
            for fmt in formats:
                path = "%s.%s" % (stem, fmt)
                fig.savefig(path, format=fmt,
                            dpi=DPI_PNG if fmt == "png" else None)
                print("wrote %s" % path)
            plt.close(fig)
            write_csv(stem + ".csv", series)
            print("wrote %s.csv" % stem)


if __name__ == "__main__":
    main()
