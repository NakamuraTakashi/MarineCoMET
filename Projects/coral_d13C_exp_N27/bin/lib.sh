# lib.sh -- shell library for the coral d13C numerical experiments.
#
# Source it from an experiment script:
#     . "$(dirname "$0")/../bin/lib.sh"
#
# Every case gets its own directory holding a private copy of src/, cppdefs.h
# and coral_01.in, its own a.exe and its own output/.  Nothing is shared, so a
# case may patch any Fortran `parameter` (Rratio, T_A_*, ...) as freely as a
# namelist variable, and cases can be built and run in parallel.
#
# What a case changed is written to <case>/changes.diff on every build_case:
# a unified diff of cppdefs.h, coral_01.in and each patched src/ file against
# the state they had when mkcase copied them (kept under <case>/.orig/), so
# later edits to the shared src/ or base/ never leak into it.
#
# SAFETY: run_case always cd's into the case directory before launching a.exe.
# The executable resolves OUTFILE_prefix relative to its *working directory*,
# so launching it from anywhere else makes it write into that other directory.
# That is not hypothetical -- on 2026-08-14 a run launched without cd
# overwrote and destroyed the output of Projects/coral_d13C.  Do not "simplify"
# the subshell + cd + ./a.exe pattern away.

set -o pipefail

EXP_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PROJ_ROOT="$(cd "$EXP_ROOT/../.." && pwd)"
SRC_DIR="$PROJ_ROOT/src"
BASE_DIR="$EXP_ROOT/base"
POSTPROC="$PROJ_ROOT/postproc/python/plot_csv_timeseries.py"

# Compile order matters (module dependencies).  Same list as Projects/*/run_win.sh.
SRC_FILES="mod_calendar.f90 mod_geochem.F mod_marine_comet_param.F mod_aquaculture.F \
mod_param.F mod_reef_flow.F mod_heat.F mod_decomposition.F mod_foodweb.F \
mod_sedecosys.F mod_deb_model.F mod_bivalve.F mod_coral.F mod_macroalgae.F \
mod_seagrass.F mod_marine_comet.F mod_input.F mod_output.F main.F"

FFLAGS="${FFLAGS:--fbounds-check -ffree-form -O3}"

# ---------------------------------------------------------------- case set-up

# mkcase <casedir>
#   Fresh case directory: base config + a private snapshot of src/.
mkcase() {
    local d="$1"
    [ -n "$d" ] || { echo "mkcase: no directory given" >&2; return 1; }
    rm -rf "$d"
    mkdir -p "$d/src" "$d/output" "$d/.orig/src"
    cp "$BASE_DIR/cppdefs.h" "$BASE_DIR/coral_01.in" "$d/"
    cp "$BASE_DIR/cppdefs.h" "$BASE_DIR/coral_01.in" "$d/.orig/"
    cp "$SRC_DIR"/*.F "$SRC_DIR"/*.f90 "$d/src/"
    # Force the output inside the case directory, whatever base/ says.
    sed -i -E "s|^([[:space:]]*OUTFILE_prefix[[:space:]]*=).*|\1 'output/run'|" \
        "$d/coral_01.in"
    # Provenance: which src/ this snapshot came from.  A dirty tree is fine
    # while developing but must be resolved before a run goes into the paper.
    {
        printf 'case      %s\n' "$d"
        printf 'created   %s\n' "$(date -Iseconds)"
        printf 'src_head  %s\n' "$(git -C "$SRC_DIR" rev-parse --short HEAD 2>/dev/null)"
        printf 'src_dirty %s\n' \
            "$(git -C "$SRC_DIR" status --porcelain -- "$SRC_DIR" 2>/dev/null | wc -l)"
    } > "$d/CASE"
}

# nml_set <casedir> <variable> <value>
#   Rewrite a namelist assignment, keeping any trailing ! comment.
nml_set() {
    local d="$1" v="$2" val="$3" f
    f="$d/coral_01.in"
    grep -qE "^[[:space:]]*$v[[:space:]]*=" "$f" || {
        echo "nml_set: '$v' not found in $f" >&2; return 1; }
    sed -i -E "s|^([[:space:]]*$v[[:space:]]*=)[^!]*|\1 $val  |" "$f"
}

# src_set <casedir> <srcfile> <sed -E expression>
#   Patch the case's private copy of a source file.  Fails loudly if the
#   expression matched nothing -- a silent no-op sweep is worse than no sweep.
src_set() {
    local d="$1" f="$2"; shift 2
    local p="$d/src/$f" a b
    [ -f "$p" ] || { echo "src_set: no such file $p" >&2; return 1; }
    # Keep the snapshot as mkcase left it, for changes.diff.
    [ -f "$d/.orig/src/$f" ] || cp -p "$p" "$d/.orig/src/$f" || return 1
    a=$(md5sum "$p" | cut -d' ' -f1)
    sed -i -E "$@" "$p" || return 1
    b=$(md5sum "$p" | cut -d' ' -f1)
    [ "$a" = "$b" ] && { echo "src_set: expression matched nothing in $f: $*" >&2
                         return 1; }
    return 0
}

# cpp_def / cpp_undef <casedir> <MACRO>
#   cppdefs.h writes its macros as '#  define NAME' (loose spacing) and disables
#   them by wrapping the whole line in a C comment: '/*#  define NAME*/'.
#   Both forms are handled, and both functions verify the result.
cpp_def() {
    local d="$1" v="$2"
    # /*# define X*/ -> # define X
    sed -i -E "s|^([[:space:]]*)/\*([[:space:]]*#[[:space:]]*define[[:space:]]+$v[[:space:]]*)\*/|\1\2|" \
        "$d/cppdefs.h"
    # # undef X -> # define X
    sed -i -E "s|^([[:space:]]*)#([[:space:]]*)undef([[:space:]]+)$v\b|\1#\2define\3$v|" \
        "$d/cppdefs.h"
    grep -qE "^[[:space:]]*#[[:space:]]*define[[:space:]]+$v\b" "$d/cppdefs.h" || {
        echo "cpp_def: $v is not defined after patching $d/cppdefs.h" >&2; return 1; }
}
cpp_undef() {
    local d="$1" v="$2"
    # Only a bare '# define X' line is wrapped.  A macro whose line carries a
    # trailing /* ... */ comment (ANA_WTEMP_SEASONAL spans three) would nest
    # comments and break the file, so leave it alone and fail loudly instead.
    sed -i -E "s|^([[:space:]]*)(#[[:space:]]*define[[:space:]]+$v[[:space:]]*)$|\1/*\2*/|" \
        "$d/cppdefs.h"
    grep -qE "^[[:space:]]*#[[:space:]]*define[[:space:]]+$v\b" "$d/cppdefs.h" && {
        echo "cpp_undef: $v is still defined in $d/cppdefs.h (commented macro?)" >&2
        return 1; }
    return 0
}

# steady_forcing <casedir>
#   The forcing used by the steady-state experiments: constant 25 degC and the
#   diel light curve of the spring equinox repeated every day.
#
#   Temperature is frozen by setting SST_amp = 0 rather than by undefining
#   ANA_WTEMP_SEASONAL.  The #else branch of that switch sets the local wtemp
#   but not t(:,:,:,:,iTemp), which under nSetting = 1 nothing else updates -
#   it happens to work only because T0 is also 25.  SST_amp = 0 keeps the
#   tracer array written and leaves the switch alone.
#
#   short_radi(time, start_time, start_day, lat, temp, Hum, mode):
#   start_day = 80 is the spring equinox, mode = 2 repeats that same day, and
#   temp is the AIR temperature of the Zillman vapour-pressure term (kept at 25
#   to match the water).
#   The two halves are separately callable, so an experiment can freeze the
#   light while leaving the temperature cycle on (or vice versa) and measure
#   each driver's contribution to the annual signal on its own.

# freeze_light <casedir> -- the spring-equinox diel curve repeated every day.
freeze_light() {
    src_set "$1" mod_input.F \
      "s|^([[:space:]]*)swrad=short_radi\(time, 0\.0d0, 1\.0d0, 24\.0d0, 25\.0d0, 50\.0d0, 1\).*|\1swrad=short_radi(time, 0.0d0, 80.0d0, 24.0d0, 25.0d0, 50.0d0, 2) !FROZEN: spring equinox (day 80), same day repeated|"
}

# freeze_temp <casedir> -- constant SST_mean.
freeze_temp() {
    src_set "$1" mod_input.F \
      "s|^([[:space:]]*real\(8\), parameter :: SST_amp[[:space:]]*=)[^!]*|\1  0.0d0     ! FROZEN: constant SST_mean  |"
}

steady_forcing() {
    local d="$1"
    freeze_temp  "$d" || return 1
    freeze_light "$d" || return 1
    nml_set "$d" Tmax "180.0d0"
}

# ------------------------------------------------------------- build & run

# case_diff <casedir>
#   Write <casedir>/changes.diff: everything this case changed relative to the
#   base/ + src/ snapshot taken by mkcase.  build_case calls it; it can also be
#   run by hand after editing a case.
case_diff() {
    local d="$1" f r out
    out="$d/changes.diff"
    [ -d "$d/.orig" ] || { echo "case_diff: no $d/.orig (case predates changes.diff)" >&2
                           return 1; }
    : > "$out"
    for f in cppdefs.h coral_01.in; do
        diff -u --label "a/$f" --label "b/$f" "$d/.orig/$f" "$d/$f" >> "$out"
        r=$?; [ $r -gt 1 ] && return 1
    done
    for f in "$d"/.orig/src/*; do
        [ -f "$f" ] || continue
        f=${f##*/}
        diff -u --label "a/src/$f" --label "b/src/$f" "$d/.orig/src/$f" "$d/src/$f" >> "$out"
        r=$?; [ $r -gt 1 ] && return 1
    done
    return 0
}

# build_case <casedir>
build_case() {
    local d; d=$(cd "$1" && pwd) || return 1
    local objs="" f
    for f in $SRC_FILES; do objs="$objs src/$f"; done
    case_diff "$d" || echo "build_case: could not write $d/changes.diff" >&2
    (
        cd "$d" || exit 1
        # shellcheck disable=SC2086
        gfortran $FFLAGS $objs -I"$d" -I/usr/include -L/usr/lib -lnetcdff -o a.exe
    ) > "$d/build.log" 2>&1
    local r=$?
    rm -f "$d"/*.mod
    [ $r -ne 0 ] && { echo "BUILD FAIL $d"; tail -20 "$d/build.log"; }
    return $r
}

# run_case <casedir>
run_case() {
    local d; d=$(cd "$1" && pwd) || return 1
    [ -x "$d/a.exe" ] || { echo "run_case: no a.exe in $d" >&2; return 1; }
    ( cd "$d" || exit 1; ./a.exe < coral_01.in ) > "$d/run.log" 2>&1
    local r=$?
    [ $r -ne 0 ] && { echo "RUN FAIL $d"; tail -20 "$d/run.log"; }
    return $r
}

# sweep <njobs> <casedir>...
#   Build and run every case, at most <njobs> at a time.
sweep() {
    local n="$1"; shift
    local d
    for d in "$@"; do
        while [ "$(jobs -rp | wc -l)" -ge "$n" ]; do wait -n; done
        ( build_case "$d" && run_case "$d" && echo "OK   $d" || echo "FAIL $d" ) &
    done
    wait
}

# analyze <casedir>...   -> metrics table on stdout
analyze() { python3 "$EXP_ROOT/bin/analyze.py" "$@"; }

# plot_case <casedir> [zoom_start] [zoom_days]
plot_case() {
    local d; d=$(cd "$1" && pwd) || return 1
    local s="${2:-180}" n="${3:-3}"
    ( cd "$d" || exit 1
      uv run "$POSTPROC" -o output -p output/plots
      uv run "$POSTPROC" -o output --no-full -s "$s" -d "$n" -z output/plots_diel )
}
