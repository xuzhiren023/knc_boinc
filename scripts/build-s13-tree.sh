#!/usr/bin/env bash
# Both sides use the release packet walk. Proof builds also check the serial tree.
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p build/tmp
export TMPDIR="$PWD/build/tmp" TMP="$PWD/build/tmp" TEMP="$PWD/build/tmp"
shared=/c/Users/xuzhi/Documents/gcc_knc/.work/_shared
export PATH="$shared/toolchain/cygwin/bin:$PATH"
unset WALK_ORDER WALK_HUGEPAGES WALK_MEMORY_PROOF WALK_HOT WALK_PREFETCH WALK_SCHEDULE
unset GEN_PIPELINE GEN_PROFILE WALK_PROFILE WALK_PROOF
source config/release.env
target=${1:?x86 or card}
case $target in
    x86) program=milkyway_nbody.exe ;;
    card) program=milkyway_nbody.mic ;;
    *) exit 2 ;;
esac
for variant in ${VARIANTS:-release-timers tree-timers release tree}; do
    out="build/s13-tree/$target-$variant"
    options=(WALK_PACKET=1)
    goals=(program)
    case $variant in
        release|tree)
            if [[ $target == x86 ]]; then options+=(WALK_PROOF=1 TREE_IDENTITY=1); fi ;;
        release-timers|tree-timers) options+=(PHASE_TIMERS=1) ;;
        *) exit 2 ;;
    esac
    if [[ $variant == tree* ]]; then options+=(TREE_VARIANT=5); fi
    if [[ $target/$variant == x86/tree ]]; then
        goals+=(-f Makefile -f ../tests/s13-stock.mk "../$out/walk-stock-proof.exe")
    fi
    mkdir -p "$out"
    make -C mk -j8 TARGET="$target" OUT="../$out" "${options[@]}" "${goals[@]}" > "$out/build.log" 2>&1
    test -s "$out/$program"
done
