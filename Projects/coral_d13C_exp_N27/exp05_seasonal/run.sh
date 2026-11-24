#!/bin/bash
# exp05_seasonal -- see NOTES.md
#
# The first SEASONAL experiment: light follows the analytic annual cycle
# (short_radi mode 1, the unmodified source), so steady_forcing is NOT applied.
# Only SST_mean / SST_amp are patched.
#
# 3-year runs; the last 2 years are analysed (--spinup 365).  Per-year rows are
# emitted as well: if year 2 and year 3 disagree, the spin-up was too short.
#
#   DRYRUN=1 ./run.sh
set -e
cd "$(dirname "$0")"
. ../bin/lib.sh

JOBS=${JOBS:-4}
# label      SST_mean  SST_amp   what it is
CONFIGS=(
    "L_only    25.0  0.0"    # (1) light seasonal, SST constant 25 degC
    "T21-29    25.0  4.0"    # (2) + SST 21-29 (the production default)
    "T23-31    27.0  4.0"    # (3) + SST 23-31 (+2 degC)
    "T25-33    29.0  4.0"    # (4) + SST 25-33 (+4 degC)
)
CASES=()

for cf in "${CONFIGS[@]}"; do
    read -r lab mean amp <<< "$cf"
    c="cases/$lab"
    mkcase "$c"
    nml_set "$c" Tmax "1095.0d0"
    src_set "$c" mod_input.F \
      "s|^([[:space:]]*real\(8\), parameter :: SST_mean[[:space:]]*=)[^!]*|\1 ${mean}d0  ! exp05 |"
    src_set "$c" mod_input.F \
      "s|^([[:space:]]*real\(8\), parameter :: SST_amp[[:space:]]*=)[^!]*|\1  ${amp}d0  ! exp05 |"
    CASES+=("$c")
done

if [ -n "${DRYRUN:-}" ]; then
    echo "DRYRUN: ${#CASES[@]} cases prepared, not built"
    exit 0
fi

sweep "$JOBS" "${CASES[@]}" || true
analyze --spinup 365 --yearly "${CASES[@]}" \
        -o results/summary.tsv --json results/summary.json
