#!/usr/bin/env bash
# S13-16: fast release options plus PHASE_TIMERS=1 STEP_OVERHEAD=1 (Instrumentation, off by default).
# Usage: build-s13-overhead.sh x86|card. The card target also builds the libgomp micro-benchmark,
# lints both binaries and copies the release runtime libraries.
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p build/tmp
export TMPDIR="$PWD/build/tmp" TMP="$PWD/build/tmp" TEMP="$PWD/build/tmp"
shared=/c/Users/xuzhi/Documents/gcc_knc/.work/_shared
export PATH="$shared/toolchain/cygwin/bin:$PATH" PYTHONDONTWRITEBYTECODE=1
unset WALK_PROFILE WALK_PROOF WALK_PREFETCH WALK_HOT WALK_SCHEDULE WALK_ORDER
unset WALK_HUGEPAGES WALK_MEMORY_PROOF GEN_PIPELINE GEN_PROFILE DFS_TREE
source config/release.env
base=build/s13-overhead
source scripts/s13-prefix-headers.sh "$base"
target=${1:?x86 or card}
out=$base/$target
# Git Bash rewrites /cygdrive values for Cygwin make; pass the compiler prefix in Windows form.
knc_root=C:/Users/xuzhi/Documents/gcc_knc/.work/_shared/gcc-knc-16.2.0-4
mkdir -p "$out"
make -C mk -j8 TARGET="$target" KNC_ROOT="$knc_root" OUT="../$out" \
    PHASE_TIMERS=1 STEP_OVERHEAD=1 program > "$out/build.log" 2>&1 || { tail -20 "$out/build.log" >&2; exit 1; }
if [[ $target == card ]]; then
    "$knc_root/bin/k1om-mpss-linux-gcc" -O2 -fopenmp -march=knc -Wall \
        -Wl,--disable-new-dtags,-rpath,'$ORIGIN' \
        probes/s13_16_omp_overhead.c -o "$out/omp_overhead.mic"
    for binary in milkyway_nbody.mic omp_overhead.mic; do
        MSYS2_ARG_CONV_EXCL='*' python C:/Users/xuzhi/Documents/gcc_knc/tools/knc_lint \
            "$out/$binary" > "$out/$binary.lint" 2>&1 || { cat "$out/$binary.lint" >&2; exit 1; }
        echo "PASS knc_lint $binary" | tee -a "$out/$binary.lint"
    done
    mkdir -p "$base/runtime"
    for lib in libgomp.so.1 libstdc++.so.6 libgcc_s.so.1; do
        cp -L "$shared/gcc-knc-16.2.0/k1om-mpss-linux/lib64/$lib" "$base/runtime/$lib"
    done
    (cd "$out" && sha256sum milkyway_nbody.mic omp_overhead.mic > binaries.sha256)
    printf '%s\n' "$knc_root" 04233740366fca4e1890252e0cc6cbb1782c19ba > "$out/compiler.txt"
else
    test -s "$out/milkyway_nbody.exe"
fi
