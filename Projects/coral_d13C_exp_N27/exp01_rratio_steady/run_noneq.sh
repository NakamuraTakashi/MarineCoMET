#!/bin/bash
# exp01 addendum: the same Rratio sweep with CORAL_NONE_CO2_EQ on.
#
# exp00 measured a 3.8 permil gap between the branches at Rratio = 0.70:
# respiratory CO2 is injected straight into the calcifying fluid's CO2* pool
# (mod_coral.F:1754), uncatalysed hydration cannot keep up, CO2* runs 45x
# supersaturated and the membrane flux reverses - carrying light carbon OUT.
# Rratio is exactly the knob that sets that injection, so this arm should show
# a much weaker Rratio dependence than the equilibrium one.  This run measures
# it across the whole sweep rather than at one point.
#
# The existing equilibrium cases (R1.00 ... R0.50) are left untouched; the new
# ones take a noneq_ prefix so both arms live in one summary table.
set -e
cd "$(dirname "$0")"
. ../bin/lib.sh

JOBS=${JOBS:-6}
VALUES="1.00 0.90 0.80 0.70 0.60 0.50"
CASES=()

for v in $VALUES; do
    c="cases/noneq_R$v"
    mkcase "$c"
    steady_forcing "$c"
    src_set "$c" mod_coral.F \
      "s|^([[:space:]]*real\(8\), parameter :: Rratio\(2\) =).*|\1 [ ${v}d0, ${v}d0 ]  ! exp01|"
    cpp_def "$c" CORAL_NONE_CO2_EQ
    CASES+=("$c")
done

if [ -n "${DRYRUN:-}" ]; then
    echo "DRYRUN: ${#CASES[@]} cases prepared, not built"
    exit 0
fi

sweep "$JOBS" "${CASES[@]}" || true
# Rebuild the whole table so both arms sit in one file.
analyze --steady 30 cases/* -o results/summary.tsv --json results/summary.json
