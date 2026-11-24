#!/bin/bash
# Addendum to exp02: can a_surf buy back the calcification lost to a small
# k_leak?  If the collapse is substrate limitation (DICcal depleted) rather
# than surface limitation, raising a_surf cannot help - it precipitates faster
# from a pool that is already starved.
set -e
cd "$(dirname "$0")"
. ../bin/lib.sh
JOBS=${JOBS:-4}
CASES=()
for kv in "3e-5 3.0d-5" "1e-5 1.0d-5"; do
    read -r lab val <<< "$kv"
    for a in 9.0 18.0; do
        c="cases/eq_kl${lab}_as${a}"
        mkcase "$c"; steady_forcing "$c"
        src_set "$c" mod_coral.F \
          "s|^([[:space:]]*real\(8\), parameter :: Rratio\(2\) =).*|\1 [ 1.00d0, 1.00d0 ]  ! exp02|"
        src_set "$c" mod_coral.F \
          "s|^([[:space:]]*real\(8\), parameter :: k_leak\(2\) =).*|\1 [ ${val}, ${val} ]  ! exp02|"
        src_set "$c" mod_coral.F \
          "s|^([[:space:]]*real\(8\), parameter :: a_surf\(2\) =).*|\1 [ ${a}d0, ${a}d0 ]  ! exp02 addendum|"
        CASES+=("$c")
    done
done
sweep "$JOBS" "${CASES[@]}" || true
analyze --steady 30 "${CASES[@]}" -o results/summary_asurf.tsv --json results/summary_asurf.json
