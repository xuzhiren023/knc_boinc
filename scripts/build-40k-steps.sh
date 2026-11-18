#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p build/tmp
export TMPDIR="$PWD/build/tmp" TMP="$PWD/build/tmp" TEMP="$PWD/build/tmp"
export PATH="/c/Users/xuzhi/Documents/gcc_knc/.work/_shared/toolchain/cygwin/bin:$PATH"
target=${1:?x86 or card}
variant=${2:?stock, release or profile}
# Start each comparison from the Makefile's defaults, even in a release shell.
unset OPTFLAGS PGOFLAGS FORCE_CHUNK VECTOR_GRAVITY PHASE_TIMERS STATIC_INTEGRATE
unset PARALLEL_QUAD GEN_PIPELINE GEN_PROFILE DF_REUSE DF_SPECIAL DF_VMATH DF_BATCH
unset DF_VECTOR8 DF_VECTOR8_GUARD DF_VECTOR8_SCALAR_LOG_ATAN DF_VECTOR8_MARGIN
unset DF_VECTOR DF_STATS DF_SOURCE TREE_VARIANT TREE_IDENTITY WALK_LAYOUT WALK_COUNTERS
unset WALK_PROFILE WALK_PROOF WALK_PREFETCH WALK_HOT WALK_SCHEDULE WALK_ORDER
unset WALK_HUGEPAGES WALK_MEMORY_PROOF
case "$target/$variant" in
    x86/stock) ;;
    x86/release|card/release|x86/profile|card/profile) source config/release.env ;;
    *) exit 2 ;;
esac
options=()
# PHASE_TIMERS includes the tree subphases. TREE_IDENTITY performs a second
# serial build per tree and would contaminate the wall time.
if [[ $variant == profile ]]; then options+=(PHASE_TIMERS=1 WALK_PROFILE=1); fi
out=build/40k-steps/$target-$variant
mkdir -p "$out"
if [[ $target/$variant == card/release ]]; then
    # One report per translation unit; record optimizer decisions on the objects we link.
    for unit in nbody_grav nbody_potential; do
        options+=(--eval="../$out/nbody/src/$unit.c.o: CFLAGS += -fopt-info-vec-all=../$out/$unit.vec")
    done
fi
make -C mk -j8 TARGET="$target" OUT="../$out" "${options[@]}" program > "$out/build.log" 2>&1
