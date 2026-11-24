#!/bin/bash
# exp03_ca_enhancement -- see NOTES.md
#
# Carbonic anhydrase is a catalyst: it speeds the CO2* <-> HCO3- interconversion
# in BOTH directions by the same factor and cannot move the equilibrium.  So it
# is represented by scaling kp1, km1, kp4, km4 together, right after the
# Johnson (1982) uncatalysed rates are set and before the 13C versions are
# derived from them (mod_coral.F:2036-2056) - the isotope lines take ratios, so
# they inherit the scaling and the implied equilibrium fractionation is
# untouched.
#
# f = 1 is the CORAL_NONE_CO2_EQ branch as shipped (no CA);
# f -> infinity must converge on the equilibrium branch.  The sweep asks
# whether the path between the two limits stays inside them.
#
#   DRYRUN=1 ./run.sh
set -e
cd "$(dirname "$0")"
. ../bin/lib.sh

JOBS=${JOBS:-8}
# label  factor
FACTORS=("f1 1.0d0" "f10 1.0d1" "f1e2 1.0d2" "f1e3 1.0d3" "f1e4 1.0d4")
# label     Rratio  k_leak    what it anchors
SERIES=(
    "A 0.70d0 3.0d-4"    # exp00 configuration: respiratory CO2 enters the
                         # calcifying fluid, where the 45x CO2* supersaturation
                         # appeared.  The most CA-sensitive point in the model.
    "B 1.00d0 1.0d-5"    # exp02 configuration: the leak-throttled point where
                         # the hydration hypothesis reaches -4 permil.
)
CASES=()

for sv in "${SERIES[@]}"; do
    read -r s rr kl <<< "$sv"
    for fv in "${FACTORS[@]}"; do
        read -r flab f <<< "$fv"
        c="cases/${s}_${flab}"
        mkcase "$c"; steady_forcing "$c"
        cpp_def "$c" CORAL_NONE_CO2_EQ
        src_set "$c" mod_coral.F \
          "s|^([[:space:]]*real\(8\), parameter :: Rratio\(2\) =).*|\1 [ ${rr}, ${rr} ]  ! exp03|"
        src_set "$c" mod_coral.F \
          "s|^([[:space:]]*real\(8\), parameter :: k_leak\(2\) =).*|\1 [ ${kl}, ${kl} ]  ! exp03|"
        # The matched line is written out again explicitly rather than with
        # sed's '&': in a double-quoted shell string an escaped \& reaches sed
        # as a LITERAL ampersand, which silently deletes the km4_Johnson1982
        # call and leaves km4 uninitialised.
        src_set "$c" mod_coral.F \
          "s|^([[:space:]]*)km4\(:\)=km4_Johnson1982\(TKamb, Samb\)|\1km4(:)=km4_Johnson1982(TKamb, Samb)\n\1kp1(:)=kp1(:)*${f}\n\1km1(:)=km1(:)*${f}\n\1kp4(:)=kp4(:)*${f}\n\1km4(:)=km4(:)*${f}   ! CA enhancement (exp03)|"
        CASES+=("$c")
    done
done

if [ -n "${DRYRUN:-}" ]; then
    echo "DRYRUN: ${#CASES[@]} cases prepared, not built"
    exit 0
fi

sweep "$JOBS" "${CASES[@]}" || true
analyze --steady 30 "${CASES[@]}" -o results/summary.tsv --json results/summary.json
