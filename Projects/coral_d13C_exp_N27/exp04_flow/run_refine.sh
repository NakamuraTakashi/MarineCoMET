#!/bin/bash
# exp04 addendum: refine the U = 1.25 - 3.25 range, where the sweep showed a
# small non-monotonic feature (minimum at 2.0, local maximum at 3.0, amplitude
# 0.08 permil).  Only the new points are computed; the summary is then rebuilt
# over every case in cases/ so the refined and original points sit in one table.
set -e
cd "$(dirname "$0")"
. ../bin/lib.sh

JOBS=${JOBS:-5}
VALUES="1.25 1.75 2.25 2.75 3.25"
CASES=()

for v in $VALUES; do
    c=$(printf "cases/U%05.2f" "$v")
    mkcase "$c"
    steady_forcing "$c"
    nml_set "$c" Tmax "30.0d0"
    nml_set "$c" U_0  "${v}d0"
    CASES+=("$c")
done

if [ -n "${DRYRUN:-}" ]; then
    echo "DRYRUN: ${#CASES[@]} cases prepared, not built"
    exit 0
fi

sweep "$JOBS" "${CASES[@]}" || true
# Rebuild the whole table, refined points included.
analyze --steady 10 cases/* -o results/summary.tsv --json results/summary.json
