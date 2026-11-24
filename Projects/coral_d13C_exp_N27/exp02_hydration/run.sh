#!/bin/bash
# exp02_hydration -- see NOTES.md
#
# Rratio = 1 shuts off the direct respiratory-CO2 supply to the calcifying
# fluid, leaving the paracellular leak (k_leak) and membrane CO2 permeation as
# the only carbon sources.  Cutting k_leak is what the CO2-hydration hypothesis
# needs in order to lighten the skeleton; the sweep asks what that costs.
#
# Run under BOTH isotope branches: the difference between them is the
# contribution of isotopic disequilibrium in the hydration step.
#
#   DRYRUN=1 ./run.sh   prepares the cases and stops before building
set -e
cd "$(dirname "$0")"
. ../bin/lib.sh

JOBS=${JOBS:-6}
# label  value
KLEAK=(
    "3e-4 3.0d-4"     # base
    "1e-4 1.0d-4"
    "3e-5 3.0d-5"
    "1e-5 1.0d-5"
    "3e-6 3.0d-6"
    "1e-6 1.0d-6"
)
CASES=()

for br in eq noneq; do
    for kv in "${KLEAK[@]}"; do
        read -r lab val <<< "$kv"
        c="cases/${br}_kl${lab}"
        mkcase "$c"
        steady_forcing "$c"
        src_set "$c" mod_coral.F \
          "s|^([[:space:]]*real\(8\), parameter :: Rratio\(2\) =).*|\1 [ 1.00d0, 1.00d0 ]  ! exp02|"
        src_set "$c" mod_coral.F \
          "s|^([[:space:]]*real\(8\), parameter :: k_leak\(2\) =).*|\1 [ ${val}, ${val} ]  ! exp02|"
        if [ "$br" = noneq ]; then
            cpp_def "$c" CORAL_NONE_CO2_EQ
        fi
        CASES+=("$c")
    done
done

if [ -n "${DRYRUN:-}" ]; then
    echo "DRYRUN: ${#CASES[@]} cases prepared, not built"
    exit 0
fi

# Low k_leak may starve the calcifying fluid until the model stops; sweep
# tolerates that and analyze reports the case as an error row.
sweep "$JOBS" "${CASES[@]}" || true
analyze --steady 30 "${CASES[@]}" -o results/summary.tsv --json results/summary.json

# A run that stopped early is a result, not a bug -- record where it stopped.
{
    echo -e "case\tlast_line"
    for c in "${CASES[@]}"; do
        printf '%s\t%s\n' "$(basename "$c")" "$(tail -1 "$c/run.log" 2>/dev/null)"
    done
} > results/run_status.tsv
