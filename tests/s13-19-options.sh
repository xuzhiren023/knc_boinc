#!/usr/bin/env bash
# S13-19 item 1 (option plumbing): each build option reaches the compile command and .build-options (so changing it
# rebuilds), PGO=use copies its profile into OUT and records the profile's hash, bad values are refused, and
# going back to the defaults restores the default .build-options byte for byte.
#   bash tests/s13-19-options.sh            (MAKEFILE=<other Makefile> for the red run)
# One card object (nbody_util.c) in build/s13-19/options; needs build/s13-19/base.env (scripts/build-s13-19.sh).
set -euo pipefail
cd "$(dirname "$0")/.."
export PATH="/c/Users/xuzhi/Documents/gcc_knc/.work/_shared/toolchain/cygwin/bin:$PATH" MSYS2_ARG_CONV_EXCL='*'
mkdir -p build/tmp
export TMPDIR="$PWD/build/tmp" TMP="$PWD/build/tmp" TEMP="$PWD/build/tmp"
source build/s13-19/base.env
makefile=${MAKEFILE:-Makefile}
[[ $makefile == /* || $makefile == Makefile ]] || makefile=../$makefile
out=build/s13-19/options
object=nbody/src/nbody_util.c.o
rm -rf -- "$out"
mkdir -p "$out"
fail() { echo "FAIL $*"; exit 1; }
build() {  # build NAME [VAR=VALUE...]: compile the object, keep the log and .build-options
    local name=$1
    shift
    make -C mk -f "$makefile" TARGET=card KNC_ROOT="$KNC_ROOT" OUT="../$out" "$@" "../$out/$object" \
        > "$out/$name.log" 2>&1 || { cat "$out/$name.log"; fail "$name: make failed"; }
    cp "$out/.build-options" "$out/$name.build-options"
}
compiled() { grep -Fq "k1om-mpss-linux-gcc" "$out/$1.log"; }
build default
compiled default || fail 'default: object not compiled'
grep -q -- '-mphinix\|-flto\|-fprofile' "$out/default.log" && fail 'default build carries an S13-19 flag'
# One unrelated unit exercises copying and invalidation without a card training job.
profile=build/s13-19/options-profile
rm -rf -- "$profile"
mkdir -p "$profile/nbody/src"
printf 'fake counters\n' > "$profile/nbody/src/nbody_mixeddwarf.c.gcda"
check() {  # check NAME "VAR=VALUE..." FLAG...: rebuilt with every FLAG, options recorded
    local name=$1 vars=$2
    shift 2
    # shellcheck disable=SC2086
    build "$name" $vars
    compiled "$name" || fail "$name: object not rebuilt after the option changed"
    for flag in "$@"; do
        grep -Fq -- " $flag" "$out/$name.log" || fail "$name: compile command lacks $flag"
        grep -Fq -- "$flag" "$out/$name.build-options" || fail "$name: .build-options lacks $flag"
    done
    cmp -s "$out/default.build-options" "$out/$name.build-options" && fail "$name: .build-options unchanged"
    echo "PASS $name ($vars): rebuilt with $*"
}
check phinix 'PHINIX=1' -mphinix -mknc-card=generic
check phinix-noautopar 'PHINIX=1 PHINIX_AUTOPAR=0' -mphinix -fno-tree-parallelize-loops
check lto 'LTO=1' -flto -ffat-lto-objects
check pgo-generate 'PGO=generate' -fprofile-generate -fprofile-update=atomic --param=profile-func-internal-id=1
stage_profile() {
    make -C mk -f "$makefile" TARGET=card KNC_ROOT="$KNC_ROOT" OUT="../$out" PGO=use PGO_PROFILE="$profile" \
        "../$out/.pgo-profile" > "$out/$1.log" 2>&1 || { cat "$out/$1.log"; fail "$1"; }
    cp "$out/.build-options" "$out/$1.build-options"
}
stage_profile pgo-use
for flag in -fprofile-use -Werror=coverage-mismatch -Werror=missing-profile --param=profile-func-internal-id=1; do
    grep -Fq -- "$flag" "$out/pgo-use.build-options" || fail "use flags lack $flag"
done
if make -C mk -f "$makefile" TARGET=card KNC_ROOT="$KNC_ROOT" OUT="../$out" PGO=use PGO_PROFILE="$profile" \
    "../$out/$object" > "$out/missing.log" 2>&1; then fail 'compiled a science unit with missing feedback'; fi
grep -q -- 'Werror=missing-profile' "$out/missing.log" && grep -q -- 'profile count data file not found' "$out/missing.log" \
    || { cat "$out/missing.log"; fail 'unexpected missing-profile diagnostic'; }
check no-builtin 'NO_BUILTIN=exp' -fno-builtin-exp
# PGO=use: the profile is copied into OUT and its content hash is a build option (new counters rebuild).
cmp -s "$profile/nbody/src/nbody_mixeddwarf.c.gcda" "$out/nbody/src/nbody_mixeddwarf.c.gcda" \
    || fail 'pgo-use: profile not copied into OUT'
grep -q '^pgo-profile [0-9a-f]\{64\}' "$out/pgo-use.build-options" || fail 'pgo-use: no profile hash in .build-options'
printf 'other counters\n' > "$profile/nbody/src/nbody_mixeddwarf.c.gcda"
stage_profile pgo-use-new
cmp -s "$out/pgo-use.build-options" "$out/pgo-use-new.build-options" && fail 'pgo-use: new counters, same options'
echo 'PASS pgo-use: profile copied into OUT, its hash recorded, new counters rebuild'
# A training build in the same OUT starts without the copied counters (libgcov would merge into them).
check pgo-generate-after-use 'PGO=generate' -fprofile-generate
[[ -z $(find "$out" -name '*.gcda') ]] || fail 'stale .gcda files left in OUT for a PGO=generate build'
echo 'PASS pgo-generate after pgo-use: no counters left in OUT'
build back-to-default
compiled back-to-default || fail 'back-to-default: object not rebuilt'
cmp "$out/default.build-options" "$out/back-to-default.build-options" || fail 'defaults do not restore .build-options'
echo 'PASS back to defaults: rebuilt, .build-options byte-identical to the first default build'
refuse() {  # refuse NAME MESSAGE VAR=VALUE...
    local name=$1 message=$2
    shift 2
    if make -C mk -f "$makefile" KNC_ROOT="$KNC_ROOT" OUT="../$out" "$@" "../$out/$object" > "$out/$name.log" 2>&1; then
        fail "$name: make accepted $*"
    fi
    grep -Fq "$message" "$out/$name.log" || { cat "$out/$name.log"; fail "$name: no '$message'"; }
    echo "PASS $name refused: $message"
}
refuse phinix-x86 'PHINIX=1 is the card build only' TARGET=x86 PHINIX=1
refuse pgo-bad 'PGO must be empty, generate or use' TARGET=card PGO=yes
refuse pgo-no-profile 'PGO=use needs PGO_PROFILE' TARGET=card PGO=use
refuse pgo-empty-profile 'holds no .gcda files' TARGET=card PGO=use PGO_PROFILE=build/s13-19/options
refuse lto-bad 'LTO must be 0 or 1' TARGET=card LTO=2
echo 'PASS S13-19 option plumbing'
