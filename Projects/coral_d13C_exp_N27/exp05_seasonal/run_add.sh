#!/bin/bash
# exp05 addendum -- see NOTES.md
#
# Completes a 2x2 factorial on the two seasonal drivers, and extends the SST
# band downward.
#
#   light seasonal?  SST seasonal?   case
#   no               no              ctrl      (1) the control: no annual forcing
#   no               yes             T_only    (2) temperature cycle alone
#   yes              no              L_only    (already in run.sh)
#   yes              yes             T21-29    (already in run.sh)
#
# plus SST_mean 23 / 21 / 19 with the light cycle on, extending the existing
# 25 / 27 / 29 downward to a full 19-29 degC sweep in 2 degC steps.
set -e
cd "$(dirname "$0")"
. ../bin/lib.sh

JOBS=${JOBS:-5}
# label   SST_mean  SST_amp  light
CONFIGS=(
    "ctrl     25.0  0.0  frozen"     # (1) 25 degC constant, 3/21 light repeated
    "T_only   25.0  4.0  frozen"     # (2) SST 21-29, 3/21 light repeated
    "T19-27   23.0  4.0  seasonal"   # (3)
    "T17-25   21.0  4.0  seasonal"   # (4)
    "T15-23   19.0  4.0  seasonal"   # (5)
)
CASES=()

for cf in "${CONFIGS[@]}"; do
    read -r lab mean amp light <<< "$cf"
    c="cases/$lab"
    mkcase "$c"
    nml_set "$c" Tmax "1095.0d0"
    src_set "$c" mod_input.F \
      "s|^([[:space:]]*real\(8\), parameter :: SST_mean[[:space:]]*=)[^!]*|\1 ${mean}d0  ! exp05 |"
    src_set "$c" mod_input.F \
      "s|^([[:space:]]*real\(8\), parameter :: SST_amp[[:space:]]*=)[^!]*|\1  ${amp}d0  ! exp05 |"
    if [ "$light" = frozen ]; then
        freeze_light "$c"
    fi
    CASES+=("$c")
done

if [ -n "${DRYRUN:-}" ]; then
    echo "DRYRUN: ${#CASES[@]} cases prepared, not built"
    exit 0
fi

sweep "$JOBS" "${CASES[@]}" || true
# Rebuild the whole table over every case in cases/.
analyze --spinup 365 --yearly cases/* \
        -o results/summary.tsv --json results/summary.json
