#!/bin/bash
# exp04_flow -- see NOTES.md
#
# U_0 sweep under the exp00 steady forcing, equilibrium isotope branch only.
# U_0 is a namelist variable, so no source patch is needed: it drives the
# bottom stress tau = 0.5*rho*Cd_tau*(U_0*0.01)^2, which sets the coral-seawater
# mass transfer coefficient S_i (Falter et al. 2016 eq. 8).  U_0 = 0 falls back
# to the molecular-diffusion floor of the 1 mm ciliary boundary layer.
#
# 30 days is enough: exp00 showed the skeleton is at equilibrium by day 5.
# The last 10 days are evaluated, leaving 20 days of spin-up.
#
#   DRYRUN=1 ./run.sh
set -e
cd "$(dirname "$0")"
. ../bin/lib.sh

JOBS=${JOBS:-8}
VALUES="0.0 0.05 0.1 0.2 0.3 0.4 0.5 0.7 1.0 1.5 2.0 2.5 3.0 3.5 4.0 5.0 7.0 10.0 20.0"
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
analyze --steady 10 "${CASES[@]}" -o results/summary.tsv --json results/summary.json
