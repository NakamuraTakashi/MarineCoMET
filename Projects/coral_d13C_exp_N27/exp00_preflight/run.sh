#!/bin/bash
# exp00_preflight -- see NOTES.md
#
# Two runs of the base configuration under steady forcing: one with the
# equilibrium isotope branch (as shipped) and one with CORAL_NONE_CO2_EQ, the
# explicit CO2 hydration kinetics that exp02 tests.  Everything else identical.
#
#   DRYRUN=1 ./run.sh   prepares the cases and stops before building
set -e
cd "$(dirname "$0")"
. ../bin/lib.sh

JOBS=${JOBS:-2}
CASES=()

for br in eq noneq; do
    c="cases/$br"
    mkcase "$c"
    steady_forcing "$c"
    if [ "$br" = noneq ]; then
        cpp_def "$c" CORAL_NONE_CO2_EQ
    fi
    CASES+=("$c")
done

if [ -n "${DRYRUN:-}" ]; then
    echo "DRYRUN: ${#CASES[@]} cases prepared, not built"
    exit 0
fi

sweep "$JOBS" "${CASES[@]}"
analyze --steady 30 "${CASES[@]}" -o results/summary.tsv --json results/summary.json
