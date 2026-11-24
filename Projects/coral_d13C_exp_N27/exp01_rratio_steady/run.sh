#!/bin/bash
# exp01_rratio_steady -- see NOTES.md
#
# Rratio sweep under steady forcing, equilibrium isotope branch.
# Rratio is the fraction of host respiratory CO2 released into the coelenteron;
# 1 - Rratio goes straight into the calcifying fluid (mod_coral.F:1750-1754).
#
#   DRYRUN=1 ./run.sh   prepares the cases and stops before building
set -e
cd "$(dirname "$0")"
. ../bin/lib.sh

JOBS=${JOBS:-6}
VALUES="1.00 0.90 0.80 0.70 0.60 0.50"
CASES=()

for v in $VALUES; do
    c="cases/R$v"
    mkcase "$c"
    steady_forcing "$c"
    src_set "$c" mod_coral.F \
      "s|^([[:space:]]*real\(8\), parameter :: Rratio\(2\) =).*|\1 [ ${v}d0, ${v}d0 ]  ! exp01|"
    CASES+=("$c")
done

if [ -n "${DRYRUN:-}" ]; then
    echo "DRYRUN: ${#CASES[@]} cases prepared, not built"
    exit 0
fi

sweep "$JOBS" "${CASES[@]}"
analyze --steady 30 "${CASES[@]}" -o results/summary.tsv --json results/summary.json
