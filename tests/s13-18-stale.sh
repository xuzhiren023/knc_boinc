#!/usr/bin/env bash
# S13-18 item 2: changing KNC_ROOT must rebuild objects (no stale reuse across a compiler change).
# Compiles one card object with the release compiler, then asks make for it again with another prefix
# (default the stand-in) and requires a recompilation by that prefix's driver.
set -euo pipefail
cd "$(dirname "$0")/.."
export PATH="/c/Users/xuzhi/Documents/gcc_knc/.work/_shared/toolchain/cygwin/bin:$PATH"
mkdir -p build/tmp
export TMPDIR="$PWD/build/tmp" TMP="$PWD/build/tmp" TEMP="$PWD/build/tmp"
# Cygwin make and grep get /cygdrive paths unchanged from Git Bash.
export MSYS2_ARG_CONV_EXCL="*"
source config/release.env
first=$KNC_ROOT
second=${PREFIX:-/cygdrive/c/Users/xuzhi/Documents/gcc_knc/.work/_shared/gcc-knc-16.2.0-ce1f78844d1}
out=build/s13-18/stale
object=nbody/src/nbody_util.c.o
build() {
    make -C mk TARGET=card OUT="../$out" KNC_ROOT="$1" "../$out/$object" 2>&1
}
mkdir -p "$out"
build "$first" > "$out.first.log" || { cat "$out.first.log"; echo 'FAIL first build'; exit 1; }
build "$second" | tee "$out.second.log"
if grep -Fq "$second/bin/k1om-mpss-linux-gcc" "$out.second.log"; then
    echo "PASS KNC_ROOT change rebuilt $object with $second"
else
    echo "FAIL stale object: $object was reused after KNC_ROOT changed to $second"
    exit 1
fi
# Back to the first compiler: the object must be rebuilt again, not kept from the second.
build "$first" > "$out.third.log"
grep -Fq "$first/bin/k1om-mpss-linux-gcc" "$out.third.log" \
    || { cat "$out.third.log"; echo 'FAIL stale object after switching back'; exit 1; }
echo 'PASS switching back rebuilt it with the first compiler'
# Round 2: a prefix reinstalled in place (same KNC_ROOT path, other compiler) must also rebuild. A junction under
# build/ stands in for the reinstalled prefix; only the junction itself is ever removed (rmdir, never recursive).
junction=build/s13-18/swap-prefix
win_junction=$(pwd -W)/$junction
win_junction=${win_junction//\//\\}
cyg_junction=$(pwd -W)/$junction
cyg_junction=/cygdrive/$(printf %s "${cyg_junction:0:1}" | tr A-Z a-z)${cyg_junction:2}
win_shared='C:\Users\xuzhi\Documents\gcc_knc\.work\_shared'
point() {
    [[ ! -e $junction ]] || cmd.exe /c rmdir "$win_junction" > /dev/null
    cmd.exe /c mklink /J "$win_junction" "$win_shared\\$1" > /dev/null
}
trap '[[ ! -e $junction ]] || cmd.exe /c rmdir "$win_junction" > /dev/null' EXIT
out=build/s13-18/stale-swap
mkdir -p "$out"
point gcc-knc-16.2.0-4
build "$cyg_junction" > "$out.first.log" || { cat "$out.first.log"; echo 'FAIL swap first build'; exit 1; }
point gcc-knc-16.2.0-ce1f78844d1
build "$cyg_junction" > "$out.second.log"
if grep -Fq "$cyg_junction/bin/k1om-mpss-linux-gcc" "$out.second.log"; then
    echo "PASS same-path reinstall (junction swapped to another compiler) rebuilt $object"
else
    cat "$out.second.log"
    echo "FAIL stale object: $object was reused after the compiler at $cyg_junction was replaced in place"
    exit 1
fi
