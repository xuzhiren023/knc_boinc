#!/usr/bin/env bash
# S13-19 PGO plumbing, end to end on the host (x86 Cygwin build; the card flow is the same with card_run):
# a PGO=generate build writes its counters through GCOV_PREFIX/GCOV_PREFIX_STRIP from scripts/s13-19-compare.py
# gcov-env (as the card training job does), and a PGO=use build in ANOTHER OUT directory reads them with
# -Werror=coverage-mismatch and no missing profile (--param=profile-func-internal-id=1 finds static functions too).
# The use build's likelihood must equal the plain build's bit for bit on small and medium.
#   bash tests/s13-19-pgo-x86.sh   (OMP_NUM_THREADS=8; release options that exist on x86, scalar walk)
set -euo pipefail
cd "$(dirname "$0")/.."
export PATH="/c/Users/xuzhi/Documents/gcc_knc/.work/_shared/toolchain/cygwin/bin:$PATH" MSYS2_ARG_CONV_EXCL='*'
# GCOV_PREFIX reaches the Cygwin program as written (/cygdrive/...), not rewritten by Git Bash.
export MSYS2_ENV_CONV_EXCL='GCOV_PREFIX'
JOBS=${JOBS:-12}
mkdir -p build/tmp
export TMPDIR="$PWD/build/tmp" TMP="$PWD/build/tmp" TEMP="$PWD/build/tmp" OMP_NUM_THREADS=8 OMP_DYNAMIC=FALSE
base=build/s13-19/pgo-x86
mkdir -p "$base"
fail() { echo "FAIL $*"; exit 1; }
build() {  # build NAME [VAR=VALUE...]
    local name=$1
    shift
    (source config/release.env && make -C mk -j"$JOBS" TARGET=x86 OUT="../$base/$name" WALK_PACKET=0 "$@" program) \
        > "$base/$name.log" 2>&1 || { tail -30 "$base/$name.log"; fail "$name build"; }
}
run() {  # run NAME CASE -> likelihood line
    local name=$1 case=$2 dir=$base/runs/$1-$2
    rm -rf -- "$dir"
    mkdir -p "$dir"
    (cd "$dir" && "../../$name/milkyway_nbody.exe" -f ../../../../../workunits/$case/params.lua \
        -h ../../../../../workunits/$case/input.hist --print-histogram --nthreads 8 --ignore-checkpoint \
        --checkpoint-interval=-1 --seed 670828913 "$([[ $case == small ]] && echo 64 || echo 1024)" \
        > stdout.txt 2> stderr.txt) || { cat "$dir/stderr.txt"; fail "$name $case run"; }
    grep -h '<search_likelihood>' "$dir/stdout.txt" "$dir/stderr.txt" || fail "$name $case: no likelihood"
}
rm -rf -- "$base/train" "$base/use" "$base/profile"
build plain
build train PGO=generate
# Counters relocated as on the card: GCOV_PREFIX + the strip count computed from the program's .gcda names.
python scripts/s13-19-compare.py gcov-env "$base/train/milkyway_nbody.exe" "$base/train" > "$base/pgo-path.env"
cat "$base/pgo-path.env"
(
    export GCOV_PREFIX
    GCOV_PREFIX=$(cygpath -u -a "$base/profile")
    source "$base/pgo-path.env"
    for dir in $GCOV_DIRS; do mkdir -p "$GCOV_PREFIX/$dir"; done
    run train small > /dev/null
)
count=$(find "$base/profile" -name '*.gcda' | wc -l)
# Units with code (the program's .gcda names); data-only units (e.g. nbody_defaults.c) have no counters.
objects=$(sed -n 's/^# Generated .*: \([0-9]*\) units under .*/\1/p' "$base/pgo-path.env")
(( count == objects )) || fail "training wrote $count .gcda files for the program's $objects instrumented units"
[[ -z $(find "$base/train" -name '*.gcda') ]] || fail 'counters written into the build tree, not under GCOV_PREFIX'
echo "PASS training: $count .gcda files under GCOV_PREFIX for $objects instrumented units, none in the build tree"
build use PGO=use "PGO_PROFILE=$base/profile"
grep -q 'coverage mismatch\|coverage-mismatch]' "$base/use.log" && fail 'use build reported a coverage mismatch'
missing=$(grep -c 'profile count data file not found\|not found in profile data' "$base/use.log" || true)
(( missing == 0 )) || { grep 'not found' "$base/use.log" | head; fail "use build: $missing missing profiles"; }
grep -q -- '-fprofile-use' "$base/use.log" || fail 'use build did not compile with -fprofile-use'
echo 'PASS use build in another OUT: -fprofile-use -Werror=coverage-mismatch, no mismatch, no missing profile'
for case in small medium; do
    a=$(run plain $case)
    b=$(run use $case)
    [[ $a == "$b" ]] || fail "$case: plain $a, PGO $b"
    echo "PASS $case: PGO build likelihood identical to the plain build: $a"
done
echo 'PASS S13-19 PGO plumbing (x86)'
