#!/bin/bash
# exp06_seasonal_flow -- see NOTES.md
#
# exp05's case (2) -- seasonal light + SST 21-29 degC -- with the current speed
# varied.  exp04 established the flow response under STEADY forcing; this asks
# what flow does to the ANNUAL CYCLE (amplitude and phase), not just the mean.
#
# U_0 = 5.0 reproduces exp05/T21-29 and is kept as a cross-check between the
# two scripts.
#
#   DRYRUN=1 ./run.sh
set -e
cd "$(dirname "$0")"
. ../bin/lib.sh

JOBS=${JOBS:-6}
VALUES="0.0 1.0 3.0 5.0 10.0 20.0"
CASES=()

for v in $VALUES; do
    c=$(printf "cases/U%05.2f" "$v")
    mkcase "$c"
    nml_set "$c" Tmax "1095.0d0"
    nml_set "$c" U_0  "${v}d0"
    # SST 21-29 degC, seasonal light left untouched (short_radi mode 1).
    src_set "$c" mod_input.F \
      "s|^([[:space:]]*real\(8\), parameter :: SST_mean[[:space:]]*=)[^!]*|\1 25.0d0  ! exp06 |"
    src_set "$c" mod_input.F \
      "s|^([[:space:]]*real\(8\), parameter :: SST_amp[[:space:]]*=)[^!]*|\1  4.0d0  ! exp06 |"
    CASES+=("$c")
done

if [ -n "${DRYRUN:-}" ]; then
    echo "DRYRUN: ${#CASES[@]} cases prepared, not built"
    exit 0
fi

sweep "$JOBS" "${CASES[@]}" || true
analyze --spinup 365 --yearly "${CASES[@]}" \
        -o results/summary.tsv --json results/summary.json
