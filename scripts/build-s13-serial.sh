#!/usr/bin/env bash
# S13-17: release options (config/release.env) with and without SERIAL_GAPS (Performance, off by default).
# Usage: build-s13-serial.sh x86|card [VARIANTS...]
#   release-timers / new-timers       PHASE_TIMERS=1 (the card timing pair)
#   release-overhead / new-overhead   PHASE_TIMERS=1 STEP_OVERHEAD=1 (serial attribution, S13-16/S13-17 markers)
#   release-proof / new-proof         x86 only: WALK_PROOF=1 (per-map accelerations, walk order and histogram proofs)
# new-* sets SERIAL_GAPS=${SERIAL_GAPS:-15}. The card target lints each binary and copies the release runtimes.
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p build/tmp
export TMPDIR="$PWD/build/tmp" TMP="$PWD/build/tmp" TEMP="$PWD/build/tmp"
shared=/c/Users/xuzhi/Documents/gcc_knc/.work/_shared
export PATH="$shared/toolchain/cygwin/bin:$PATH" PYTHONDONTWRITEBYTECODE=1
unset WALK_PROFILE WALK_PROOF WALK_PREFETCH WALK_HOT WALK_SCHEDULE WALK_ORDER
unset WALK_HUGEPAGES WALK_MEMORY_PROOF GEN_PIPELINE GEN_PROFILE DFS_TREE STEP_OVERHEAD
gaps=${SERIAL_GAPS:-15}
unset SERIAL_GAPS
source config/release.env
base=build/s13-serial
source scripts/s13-prefix-headers.sh "$base"
target=${1:?x86 or card}; shift
case $target in
    x86) defaults='release-proof new-proof release-overhead new-overhead'; program=milkyway_nbody.exe;;
    card) defaults='release-timers new-timers release-overhead new-overhead'; program=milkyway_nbody.mic;;
    *) exit 2;;
esac
# Git Bash rewrites /cygdrive values for Cygwin make; pass the compiler prefix in Windows form.
knc_root=C:/Users/xuzhi/Documents/gcc_knc/.work/_shared/gcc-knc-16.2.0-4
for variant in ${*:-$defaults}; do
    options=(PHASE_TIMERS=1 STEP_OVERHEAD=0 WALK_PROOF=0 SERIAL_GAPS=0)
    case $variant in
        release-timers) ;;
        new-timers) options+=(SERIAL_GAPS=$gaps);;
        release-overhead) options+=(STEP_OVERHEAD=1);;
        new-overhead) options+=(STEP_OVERHEAD=1 SERIAL_GAPS=$gaps);;
        release-proof) [[ $target == x86 ]] || exit 2; options+=(WALK_PROOF=1);;
        new-proof) [[ $target == x86 ]] || exit 2; options+=(WALK_PROOF=1 SERIAL_GAPS=$gaps);;
        *) echo "unknown variant $variant" >&2; exit 2;;
    esac
    out=$base/$target-$variant
    mkdir -p "$out"
    make -C mk -j8 TARGET="$target" KNC_ROOT="$knc_root" OUT="../$out" "${options[@]}" program \
        > "$out/build.log" 2>&1 || { tail -20 "$out/build.log" >&2; exit 1; }
    test -s "$out/$program"
    printf '%s
' "${options[@]}" > "$out/options.txt"
    if [[ $target == card ]]; then
        MSYS2_ARG_CONV_EXCL='*' python C:/Users/xuzhi/Documents/gcc_knc/tools/knc_lint \
            "$out/$program" > "$out/$program.lint" 2>&1 || { cat "$out/$program.lint" >&2; exit 1; }
        echo "PASS knc_lint $variant" | tee -a "$out/$program.lint"
    fi
    echo "built $out/$program"
done
if [[ $target == card ]]; then
    mkdir -p "$base/runtime"
    for lib in libgomp.so.1 libstdc++.so.6 libgcc_s.so.1; do
        cp -L "$shared/gcc-knc-16.2.0/k1om-mpss-linux/lib64/$lib" "$base/runtime/$lib"
    done
    (cd "$base" && sha256sum card-*/milkyway_nbody.mic card-*/options.txt > card-binaries.sha256)
    printf '%s\n' "$knc_root" 04233740366fca4e1890252e0cc6cbb1782c19ba > "$base/compiler.txt"
fi
