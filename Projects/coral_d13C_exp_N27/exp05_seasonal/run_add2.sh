#!/bin/bash
# exp05 addendum 2 -- see NOTES.md
#
# The temperature-only response measured DIRECTLY at every SST band, with the
# light cycle frozen at the spring equinox.
#
# NOTES.md section 3 derived the temperature component by subtracting the
# light-only phasor from each seasonal-light run - a difference of two vectors
# of magnitude ~0.5 yielding a result of magnitude ~0.1, which carries the
# error of both.  Measuring it directly removes that.
#
# Lfix_T21-29 duplicates the existing T_only case and is kept as a cross-check.
set -e
cd "$(dirname "$0")"
. ../bin/lib.sh

JOBS=${JOBS:-6}
# label          SST_mean   band
CONFIGS=(
    "Lfix_T15-23  19.0"
    "Lfix_T17-25  21.0"
    "Lfix_T19-27  23.0"
    "Lfix_T21-29  25.0"
    "Lfix_T23-31  27.0"
    "Lfix_T25-33  29.0"
)
CASES=()

for cf in "${CONFIGS[@]}"; do
    read -r lab mean <<< "$cf"
    c="cases/$lab"
    mkcase "$c"
    nml_set "$c" Tmax "1095.0d0"
    src_set "$c" mod_input.F \
      "s|^([[:space:]]*real\(8\), parameter :: SST_mean[[:space:]]*=)[^!]*|\1 ${mean}d0  ! exp05 |"
    src_set "$c" mod_input.F \
      "s|^([[:space:]]*real\(8\), parameter :: SST_amp[[:space:]]*=)[^!]*|\1  4.0d0  ! exp05 |"
    freeze_light "$c"
    CASES+=("$c")
done

if [ -n "${DRYRUN:-}" ]; then
    echo "DRYRUN: ${#CASES[@]} cases prepared, not built"
    exit 0
fi

sweep "$JOBS" "${CASES[@]}" || true
analyze --spinup 365 --yearly cases/* \
        -o results/summary.tsv --json results/summary.json
