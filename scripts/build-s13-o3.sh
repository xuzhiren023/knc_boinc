#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p build/tmp
export TMPDIR="$PWD/build/tmp" TMP="$PWD/build/tmp" TEMP="$PWD/build/tmp"
shared=/c/Users/xuzhi/Documents/gcc_knc/.work/_shared
export PATH="$shared/toolchain/cygwin/bin:$PATH" PYTHONDONTWRITEBYTECODE=1
source config/release.env
unset WALK_PROFILE WALK_PROOF WALK_PREFETCH WALK_HOT WALK_SCHEDULE WALK_ORDER
unset WALK_HUGEPAGES WALK_MEMORY_PROOF GEN_PIPELINE GEN_PROFILE DFS_TREE
# Some installations restrict the generated syslimits.h. Use its GCC source
# and matching limits.h for both sides of the comparison in that case.
headers=lib/gcc/k1om-mpss-linux/16.2.0/include
if ! cat "$shared/gcc-knc-16.2.0-4/$headers/syslimits.h" >/dev/null 2>&1; then
    inc=build/s13-o3/limits
    mkdir -p "$inc"
    cmp "$shared/gcc-knc-16.2.0/$headers/limits.h" "$shared/gcc-knc-16.2.0-4/$headers/limits.h"
    cmp "$shared/gcc-knc-16.2.0/$headers/syslimits.h" "$shared/gcc-4/gcc/gsyslimits.h"
    cmp -s "$shared/gcc-knc-16.2.0-4/$headers/limits.h" "$inc/limits.h" || cp "$shared/gcc-knc-16.2.0-4/$headers/limits.h" "$inc/"
    cmp -s "$shared/gcc-4/gcc/gsyslimits.h" "$inc/syslimits.h" || cp "$shared/gcc-4/gcc/gsyslimits.h" "$inc/syslimits.h"
    export C_INCLUDE_PATH="../$inc" CPLUS_INCLUDE_PATH="../$inc"
fi
for variant in ${VARIANTS:-O2-new O3-new O2-old O2-new-timers O3-new-timers O3-phinix O3-phinix-timers}; do
    prefix="$shared/gcc-knc-16.2.0-4"
    case ${variant%-timers} in
        O2-old) prefix="$shared/gcc-knc-16.2.0"; flags=-O2;;
        O2-new) flags=-O2;;
        O3-new) flags=-O3;;
        O3-phinix) flags='-O3 -mphinix';;
        *) echo "unknown variant $variant" >&2; exit 2;;
    esac
    timers=0
    if [[ $variant == *-timers ]]; then timers=1; fi
    out=build/s13-o3/$variant
    mkdir -p "$out"
    diagnostics=()
    if [[ $variant == O2-new || $variant == O3-new ]]; then
        for unit in grav tree potential; do
            obj="../$out/nbody/src/nbody_$unit.c.o"
            diagnostics+=(--eval="$obj: private CFLAGS += -fopt-info-loop-optimized=../$out/$unit.loops")
        done
    fi
    make -C mk -j8 TARGET=card KNC_ROOT="C:/${prefix#/c/}" \
        OUT="../$out" OPTFLAGS="$flags" PHASE_TIMERS="$timers" "${diagnostics[@]}" program > "$out/build.log" 2>&1 || {
        tail -15 "$out/build.log" >&2; exit 1;
    }
    MSYS2_ARG_CONV_EXCL="*" python3.12 /cygdrive/c/Users/xuzhi/Documents/gcc_knc/tools/knc_lint \
        "$out/milkyway_nbody.mic" > "$out/knc-lint.txt" 2>&1 || {
        cat "$out/knc-lint.txt" >&2; exit 1;
    }
    echo 'PASS: knc_lint exit 0' >> "$out/knc-lint.txt"
    echo "Built and linted $variant"
done
# Stage real SONAME files for the Windows runner. Keep the release runtimes
# fixed across the compiler comparison, as prescribed in AGENTS.md.
runtime="$shared/gcc-knc-16.2.0/k1om-mpss-linux/lib64"
mkdir -p build/s13-o3/runtime
for lib in libgomp.so.1 libstdc++.so.6 libgcc_s.so.1; do
    cp -L "$runtime/$lib" "build/s13-o3/runtime/$lib"
done
