#!/bin/bash
# exp06 addendum: fill in U = 0.2, 0.5, 2.0, 4.0.
#
# 0.2 and 0.5 resolve the very low flow end, where the amplitude runs away
# (2.602 permil at U = 0) and the mean collapses toward ambient.
# 2.0 and 4.0 resolve the window where the amplitude >= 0.5 and pH_coe >= 7.7
# constraints were interpolated to overlap (U ~ 4.2-4.8).
#
# Only the new points are computed; the summary is then rebuilt over every case.
set -e
cd "$(dirname "$0")"
. ../bin/lib.sh

JOBS=${JOBS:-4}
VALUES="0.2 0.5 2.0 4.0"
CASES=()

for v in $VALUES; do
    c=$(printf "cases/U%05.2f" "$v")
    mkcase "$c"
    nml_set "$c" Tmax "1095.0d0"
    nml_set "$c" U_0  "${v}d0"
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
analyze --spinup 365 --yearly cases/* \
        -o results/summary.tsv --json results/summary.json
