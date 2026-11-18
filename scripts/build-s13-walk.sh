#!/usr/bin/env bash
# Git Bash, from a checkout prepared with scripts/fetch.sh.
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p build/tmp
export TMPDIR="$PWD/build/tmp" TMP="$PWD/build/tmp" TEMP="$PWD/build/tmp"
shared=/c/Users/xuzhi/Documents/gcc_knc/.work/_shared
export PATH="$shared/toolchain/cygwin/bin:$PATH"
# Experiments absent from release.env use their ordinary make defaults.
unset WALK_ORDER WALK_HUGEPAGES WALK_MEMORY_PROOF WALK_HOT WALK_PREFETCH WALK_SCHEDULE
unset GEN_PIPELINE GEN_PROFILE
source config/release.env
target=${1:?x86 or card}
case $target in
    card) defaults='release walk release-timers walk-timers release-profile walk-profile'; program=milkyway_nbody.mic;;
    x86) defaults='release walk'; program=milkyway_nbody.exe;;
    *) exit 2;;
esac
for variant in ${VARIANTS:-$defaults}; do
    options=(WALK_PACKET=0 WALK_PROFILE=0 WALK_PROOF=0 PHASE_TIMERS=0)
    case $variant in
        release|walk) ;;
        release-timers|walk-timers) options+=(PHASE_TIMERS=1);;
        release-profile|walk-profile) options+=(PHASE_TIMERS=1 WALK_PROFILE=1);;
        *) exit 2;;
    esac
    if [[ $variant == walk* ]]; then options+=(WALK_PACKET=1); fi
    if [[ $target == x86 ]]; then options+=(WALK_PROOF=1); fi
    out="build/s13-walk/$target-$variant"
    # Only the gravity translation unit consumes WALK_PACKET. The make stamp
    # invalidates its object when switching between binaries of one flavor.
    flavor=plain
    if [[ $variant == *-* ]]; then flavor=${variant#*-}; fi
    objects="build/s13-walk/obj-$target-$flavor"
    mkdir -p "$out"
    goals=(program)
    if [[ $target/$variant == x86/walk ]]; then
        goals+=(-f Makefile -f ../tests/s13-stock.mk "../$objects/walk-stock-proof.exe")
    fi
    make -C mk -j8 TARGET="$target" OUT="../$objects" "${options[@]}" "${goals[@]}" >"$out/build.log" 2>&1
    cp "$objects/$program" "$objects/.build-options" "$objects/.vector-gravity" "$out/"
    if [[ $target/$variant == x86/walk ]]; then cp "$objects/walk-stock-proof.exe" "$out/"; fi
done
