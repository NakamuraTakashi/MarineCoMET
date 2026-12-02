#!/bin/bash
# newexp.sh <NN_short_name> ["one-line description"]
#
# Scaffold a new numerical experiment directory:
#
#     expNN_short_name/
#       run.sh        edit this: defines the cases and what each one changes
#       NOTESjp.md    the question, the design, and the result
#       cases/        one directory per case (created by run.sh, not committed)
#       results/      summary.tsv and figures (not committed; see .gitignore)
set -e
name="$1"
desc="${2:-TODO: one-line description}"
[ -n "$name" ] || { echo "usage: newexp.sh <NN_short_name> [description]" >&2; exit 1; }

root="$(cd "$(dirname "$0")/.." && pwd)"
d="$root/exp$name"
[ -e "$d" ] && { echo "newexp.sh: $d already exists" >&2; exit 1; }
mkdir -p "$d/cases" "$d/results"

cat > "$d/run.sh" <<'TEMPLATE'
#!/bin/bash
# See NOTESjp.md for the question this experiment answers.
set -e
cd "$(dirname "$0")"
. ../bin/lib.sh

JOBS=${JOBS:-4}
VALUES="A B C"          # <- the swept values

CASES=()
for v in $VALUES; do
    c="cases/$v"
    mkcase "$c"
    # --- what this case changes ------------------------------------------
    # nml_set "$c" U_0 "$v"                       # namelist variable
    # src_set "$c" mod_coral.F "s|old|new|"       # Fortran parameter
    # cpp_undef "$c" CORAL_CARBON_ISOTOPE         # compile-time switch
    # ---------------------------------------------------------------------
    CASES+=("$c")
done

sweep "$JOBS" "${CASES[@]}"
analyze "${CASES[@]}" -o results/summary.tsv --json results/summary.json
TEMPLATE
chmod +x "$d/run.sh"

cat > "$d/NOTESjp.md" <<EOF
# exp$name — $desc

## 問い

TODO

## 設計

| 項目 | 内容 |
|---|---|
| 振る量 | TODO |
| 値 | TODO |
| 固定条件 | base/ の既定設定（Projects/coral_d13C の最良版）|
| 実行 | \`./run.sh\` |

## 結果

\`results/summary.tsv\` 参照。

## 解釈

TODO
EOF

echo "created $d"
echo "  edit $d/run.sh and $d/NOTESjp.md, then: (cd $d && ./run.sh)"
