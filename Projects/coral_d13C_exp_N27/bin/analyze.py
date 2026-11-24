#!/usr/bin/env python3
"""Extract the standard metric set from one or more finished cases.

    python3 bin/analyze.py --steady 30 cases/*      # steady-forcing experiments
    python3 bin/analyze.py --spinup 365 cases/*     # seasonal experiments

A case directory is expected to hold output/run-crl01_{ave,his}.csv (that is
what lib.sh's mkcase forces via OUTFILE_prefix); a bare CSV prefix also works.

STEADY MODE (--steady N)
    Averages over the last N days, which under constant temperature and a
    repeated diel light curve is a diel limit cycle rather than a fixed point.
    Also reports `drift`, the least-squares slope of d13C_arg over that window
    in permil/day: it is the evidence that the run reached equilibrium, and it
    bounds the error left by a finite spin-up.  Columns ending in `_rng` are
    the diel range (max - min) over the window.

SEASONAL MODE (default)
    Fits y = m + C cos(wt) + S sin(wt), w = 2 pi / 365, to the daily means and
    reports mean / peak-to-peak amplitude / peak day / R^2.

A case that crashed or is missing is reported as a row with `error` set rather
than aborting the whole table -- in the k_leak sweep a crash IS a result.
"""
import argparse
import io
import json
import math
import os
import sys
from collections import defaultdict

K_MUCUS = 3.96e-6  # s-1, reserve -> mucus rate constant (mod_coral.F)
OMEGA = 2.0 * math.pi / 365.0

# Columns pulled from the history file.  Parsing only these, and only within
# the evaluation window, keeps a 78 MB per case sweep quick.
HIS_COLS = [
    "time", "PFD", "Pg", "R", "G", "QCe", "QCv",
    "DICcal", "DICcoe", "DICamb", "TAcal", "TAcoe",
    "pHcal", "pHcoe", "Wacal",
    "CO2aqcal", "HCO3cal", "CO2aqcoe", "HCO3coe",
    "d13C_DICamb", "d13C_DICcoe", "d13C_DICcal",
    "d13C_CO2coe", "d13C_CO2cal", "d13C_HCO3cal",
    "d13C_QCe", "d13C_QCv", "d13C_arg",
    "E_ca", "F_H", "F_Cdec", "Si_DIC",
]


def load_his(path, tmin=None):
    """Return {column: [values]} for HIS_COLS, rows with time >= tmin only."""
    out = {}
    with io.open(path) as f:
        header = [h.strip() for h in f.readline().split(",")]
        idx = {h: i for i, h in enumerate(header)}
        want = [(c, idx[c]) for c in HIS_COLS if c in idx]
        ti = idx["time"]
        ncol = len(header)
        cols = {c: [] for c, _ in want}
        for line in f:
            v = line.split(",")
            if len(v) < ncol:
                continue
            try:
                t = float(v[ti])
            except ValueError:
                continue
            if tmin is not None and t < tmin:
                continue
            try:
                vals = [float(v[i]) for _, i in want]
            except ValueError:
                continue
            for (c, _), x in zip(want, vals):
                cols[c].append(x)
        out = cols
    return out


def load_ave(path):
    with io.open(path) as f:
        header = [h.strip() for h in f.readline().split(",")]
        idx = {h: i for i, h in enumerate(header)}
        rows = []
        for line in f:
            v = line.split(",")
            if len(v) < len(header):
                continue
            try:
                rows.append([float(x) for x in v])
            except ValueError:
                pass
    return idx, rows


def slope(x, y):
    """Least-squares slope of y on x."""
    n = len(x)
    if n < 2:
        return float("nan")
    mx = sum(x) / n
    my = sum(y) / n
    sxx = sum((a - mx) ** 2 for a in x)
    return sum((a - mx) * (b - my) for a, b in zip(x, y)) / sxx if sxx else float("nan")


def fit_annual(days, vals):
    """Least-squares annual sinusoid -> (mean, amplitude, peak day, R^2)."""
    n = len(days)
    X = [[1.0, math.cos(OMEGA * d), math.sin(OMEGA * d)] for d in days]
    A = [[sum(X[k][p] * X[k][q] for k in range(n)) for q in range(3)] for p in range(3)]
    b = [sum(X[k][p] * vals[k] for k in range(n)) for p in range(3)]
    M = [A[p][:] + [b[p]] for p in range(3)]
    for c in range(3):
        pv = max(range(c, 3), key=lambda r: abs(M[r][c]))
        M[c], M[pv] = M[pv], M[c]
        for r in range(3):
            if r != c:
                fac = M[r][c] / M[c][c]
                for q in range(c, 4):
                    M[r][q] -= fac * M[c][q]
    m, C, S = [M[p][3] / M[p][p] for p in range(3)]
    ss = sum((vals[k] - (m + C * X[k][1] + S * X[k][2])) ** 2 for k in range(n))
    mu = sum(vals) / n
    st = sum((v - mu) ** 2 for v in vals)
    return m, math.hypot(C, S), (math.atan2(S, C) / OMEGA) % 365.0, \
        (1.0 - ss / st if st > 0 else float("nan"))


def resolve_prefix(arg):
    """Accept a case directory or a bare CSV prefix; return the crl01 prefix."""
    if not os.path.isdir(arg):
        return arg
    pref = os.path.join(arg, "output", "run-crl01")
    if os.path.exists(pref + "_ave.csv"):
        return pref
    for root, _, files in os.walk(arg):
        for fn in sorted(files):
            if fn.endswith("-crl01_ave.csv"):
                return os.path.join(root, fn[: -len("_ave.csv")])
    raise IOError("no crl01 output under %s" % arg)


def r3(x, n=3):
    return round(x, n)


def analyze_steady(label, prefix, window):
    """Mean over the last `window` days of a steady-forcing run.

    Skeletal d13C comes from the DAILY file, not the history file.  The
    skeleton records the calcification-flux-weighted composition: mod_coral.F
    accumulates S_Gn_dt = sum(G * aC_calc * rDICcal * dt) and reports its ratio
    (:2170, :2174), then zeroes the accumulator at the end of every averaging
    interval (:2298).  The history column is therefore a sawtooth - the partial
    accumulation since midnight - and averaging it weights the morning hours
    far too heavily.  The daily file holds the completed interval, which is the
    quantity a skeletal sample would record.
    """
    ave_i, ave_r = load_ave(prefix + "_ave.csv")
    if "d13Carg" not in ave_i:
        raise IOError("no d13Carg column in the daily file")
    tail = load_his(prefix + "_his.csv")            # need tmax first
    if not tail.get("time"):
        raise IOError("empty history file")
    tmax = max(tail["time"])
    t0 = tmax - window
    h = {c: [v for t, v in zip(tail["time"], vs) if t >= t0]
         for c, vs in tail.items()}
    t = h["time"]
    n = len(t)
    if n < 24:
        raise IOError("only %d samples in the last %g days" % (n, window))

    # Daily skeletal d13C over the same window.
    ad = [(r[0], r[ave_i["d13Carg"]]) for r in ave_r if t0 <= r[0] <= tmax]
    if len(ad) < 3:
        raise IOError("only %d daily records in the window" % len(ad))
    a_t = [x for x, _ in ad]
    a_v = [y for _, y in ad]

    m = lambda c: sum(h[c]) / n
    daily = lambda c: m(c) * 86.4                  # rate -> per-day integral

    rec = {
        "case": label,
        "d13C_arg": r3(sum(a_v) / len(a_v)),
        "drift": round(slope(a_t, a_v), 5),
        "arg_rng": r3(max(a_v) - min(a_v)),
        "d13C_DICcal": r3(m("d13C_DICcal")),
        "d13C_DICcoe": r3(m("d13C_DICcoe")),
        "d13C_CO2coe": r3(m("d13C_CO2coe")),
        "d13C_QCe": r3(m("d13C_QCe")),
        "d13C_QCv": r3(m("d13C_QCv")),
        "QCv_drift": round(slope(t, h["d13C_QCv"]), 5),
        "Pg": r3(daily("Pg"), 2),
        "R": r3(daily("R"), 2),
        "P_R": r3(daily("Pg") / daily("R")) if m("R") else None,
        "G": r3(daily("G"), 2),
        "G_min": r3(min(h["G"]) * 86.4, 2),
        "DICcal": r3(m("DICcal"), 1),
        "DICcal_min": r3(min(h["DICcal"]), 1),
        "DICcoe": r3(m("DICcoe"), 1),
        "pH_cal": r3(m("pHcal")),
        "pH_cal_max": r3(max(h["pHcal"])),
        "pH_coe_min": r3(min(h["pHcoe"])),
        "Wa_cal": r3(m("Wacal"), 2),
        "E_ca": r3(m("E_ca"), 4),
        "QCe": r3(m("QCe"), 2),
        "QCe_min": r3(min(h["QCe"]), 2),
        "QCv": r3(m("QCv"), 2),
        "Si": r3(m("Si_DIC"), 6),
        # Coelenteron DIC drawn down relative to ambient: the directly
        # flow-controlled quantity.  Mean and the deepest instantaneous value.
        "DIC_draw": r3((1 - m("DICcoe") / m("DICamb")) * 100, 1),
        "DIC_draw_max": r3((1 - min(h["DICcoe"]) / m("DICamb")) * 100, 1),
        "PFD_max": r3(max(h["PFD"]), 1),
        "window": "%.1f-%.1f" % (t0, tmax),
        "n": n,
    }
    return rec


def analyze_seasonal(label, prefix, spinup, winter, summer, end=None, cache=None):
    if cache is not None and prefix in cache:
        (ia, rows_a), h = cache[prefix]
    else:
        ia, rows_a = load_ave(prefix + "_ave.csv")
        h = load_his(prefix + "_his.csv", tmin=spinup)
        if cache is not None:
            cache[prefix] = ((ia, rows_a), h)
    ave = {int(round(r[0])): r for r in rows_a}
    if not h.get("time"):
        raise IOError("no samples after spin-up")

    by_day = defaultdict(list)
    for k, t in enumerate(h["time"]):
        by_day[int(t)].append(k)
    last = max(by_day)
    days = [d for d in sorted(by_day)
            if spinup <= d < last and d in ave and (end is None or d < end)]
    if not days:
        raise IOError("no complete days after spin-up")
    sel = [k for d in days for k in by_day[d]]
    n = len(sel)

    m = lambda c: sum(h[c][k] for k in sel) / n
    daily = lambda c: m(c) * 86.4

    def win(lo, hi):
        w = [k for d in days if lo <= d % 365 < hi for k in by_day[d]]
        if not w:
            return None
        q = len(w)
        f = lambda c: sum(h[c][k] for k in w) / q
        return dict(Pg=f("Pg") * 86.4, R=f("R") * 86.4, QCe=f("QCe"),
                    rel=f("F_Cdec") * 86.4 + f("QCe") * K_MUCUS * 86.4 * 1e3)

    a, b = win(*winter), win(*summer)
    ratio = lambda k: r3(b[k] / a[k], 2) if a and b and a[k] else None

    arg = [ave[d][ia["d13Carg"]] for d in days]
    qce = [sum(h["QCe"][k] for k in by_day[d]) / len(by_day[d]) for d in days]
    m1, a1, p1, r1 = fit_annual(days, arg)
    m3, _, _, _ = fit_annual(days, qce)

    return {
        "case": label,
        "arg_mean": r3(m1), "arg_amp": r3(2 * a1), "arg_peak": r3(p1, 1),
        "arg_r2": r3(r1),
        "Pg": r3(daily("Pg"), 2), "R": r3(daily("R"), 2),
        "P_R": r3(daily("Pg") / daily("R")), "G": r3(daily("G"), 2),
        "QCe_mean": r3(m3, 2),
        "QCe_min": r3(min(h["QCe"][k] for k in sel), 2),
        "QCe_sw": ratio("QCe"), "rel_sw": ratio("rel"), "Pg_sw": ratio("Pg"),
        "tissue": r3(m("d13C_QCv"), 2),
        "pH_coe_min": r3(min(h["pHcoe"][k] for k in sel)),
        "pH_cal_max": r3(max(h["pHcal"][k] for k in sel)),
        "Si": r3(m("Si_DIC"), 6),
        "PFD_max": r3(max(h["PFD"][k] for k in sel), 1),
        "DIC_draw": r3((1 - min(h["DICcoe"][k] for k in sel) / m("DICamb")) * 100, 1),
        "days": "%d-%d" % (days[0], days[-1]),
    }


STEADY_COLS = ["case", "d13C_arg", "drift", "arg_rng", "d13C_DICcal", "d13C_DICcoe",
               "d13C_CO2coe", "d13C_QCe", "d13C_QCv", "QCv_drift",
               "Pg", "R", "P_R", "G", "G_min",
               "DICcal", "DICcal_min", "DICcoe", "pH_cal", "pH_cal_max",
               "pH_coe_min", "Wa_cal", "E_ca", "QCe", "QCe_min", "QCv", "Si",
               "DIC_draw", "DIC_draw_max", "PFD_max", "window", "n", "error"]

SEASONAL_COLS = ["case", "arg_mean", "arg_amp", "arg_peak", "arg_r2", "Pg", "R",
                 "P_R", "G", "QCe_mean", "QCe_min", "QCe_sw", "rel_sw", "Pg_sw",
                 "tissue", "pH_coe_min", "pH_cal_max", "Si", "PFD_max",
                 "DIC_draw", "days", "error"]


def main():
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cases", nargs="+", help="case directories or CSV prefixes")
    ap.add_argument("--steady", type=float, metavar="DAYS",
                    help="steady mode: average over the last DAYS days")
    ap.add_argument("--spinup", type=int, default=20,
                    help="seasonal mode: days discarded at the start")
    ap.add_argument("--winter", default="30,60", help="winter window, day lo,hi")
    ap.add_argument("--summer", default="210,240", help="summer window, day lo,hi")
    ap.add_argument("--yearly", action="store_true",
                    help="seasonal mode: also emit one row per evaluation year, "
                         "so year-to-year drift shows whether the spin-up sufficed")
    ap.add_argument("--labels", help="comma-separated labels, one per case")
    ap.add_argument("-o", "--out", help="write the TSV table here as well")
    ap.add_argument("--json", help="write the raw records here")
    a = ap.parse_args()

    labels = a.labels.split(",") if a.labels else \
        [os.path.basename(os.path.normpath(c)) for c in a.cases]
    cols = STEADY_COLS if a.steady else SEASONAL_COLS

    win = tuple(int(x) for x in a.winter.split(","))
    smr = tuple(int(x) for x in a.summer.split(","))
    recs = []
    for lab, c in zip(labels, a.cases):
        try:
            if a.steady:
                recs.append(analyze_steady(lab, resolve_prefix(c), a.steady))
                continue
            pref = resolve_prefix(c)
            cache = {}
            recs.append(analyze_seasonal(lab, pref, a.spinup, win, smr, cache=cache))
            if a.yearly:
                # One row per complete 365-day block after the spin-up.  If the
                # blocks disagree, the spin-up was too short - that is the whole
                # point of reporting them.
                last = max(cache[pref][1]["time"])
                y0 = a.spinup
                while y0 + 365 <= last:
                    try:
                        r = analyze_seasonal(
                            "%s:Y%d" % (lab, y0 // 365 + 1), pref, y0, win, smr,
                            end=y0 + 365, cache=cache)
                        recs.append(r)
                    except Exception as e:
                        recs.append({"case": "%s:Y%d" % (lab, y0 // 365 + 1),
                                     "error": "%s: %s" % (type(e).__name__, e)})
                    y0 += 365
        except Exception as e:                       # a crashed case is a result
            recs.append({"case": lab, "error": "%s: %s" % (type(e).__name__, e)})

    lines = ["\t".join(cols)]
    for r in recs:
        lines.append("\t".join("" if r.get(c) is None else str(r[c]) for c in cols))
    table = "\n".join(lines) + "\n"
    sys.stdout.write(table)
    if a.out:
        io.open(a.out, "w").write(table)
    if a.json:
        io.open(a.json, "w").write(json.dumps(recs, indent=1))


if __name__ == "__main__":
    main()
