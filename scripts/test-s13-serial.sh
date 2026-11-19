#!/usr/bin/env bash
# S13-17 host acceptance (x86, OMP_NUM_THREADS=8, one run at a time).
# (1) Identity: release-proof vs new-proof (SERIAL_GAPS=15) on 40k-steps, core-small, real-steps:
#     tests/test_s13_serial.py (tags, every acceleration map, every window histogram, walk order).
# (2) Default build unchanged: with SERIAL_GAPS and STEP_OVERHEAD off, the five patched upstream C files
#     compile to the same card code with and without the S13-17 patches.
# STAGES="build identity default" (default: all). About 30 minutes, mostly 40k-steps setup.
set -euo pipefail
cd "$(dirname "$0")/.."
root="$PWD"
stages=${STAGES:-build identity default}
shared=/c/Users/xuzhi/Documents/gcc_knc/.work/_shared
if [[ $stages == *build* ]]; then bash scripts/build-s13-serial.sh x86 release-proof new-proof; fi
if [[ $stages == *identity* ]]; then
    export PATH="$shared/toolchain/cygwin/bin:$PATH" OMP_NUM_THREADS=8 OMP_DYNAMIC=FALSE
    unset KNC_WRAPPER_FILES NBODY_WALK_CAPTURE NBODY_TREE_DUMP
    runs=${RUN_ROOT:-runs/s13-serial/proof}
    for variant in release new; do
        binary="$root/build/s13-serial/x86-$variant-proof/milkyway_nbody.exe"
        for wu in 40k-steps core-small real-steps; do
            out="$runs/$variant/$wu"
            rm -rf "$out"; mkdir -p "$out"
            (
                source scripts/40k-steps-args.sh
                histfile="$root/workunits/40k/$hist"
                if [[ $wu != 40k-steps ]]; then
                    histfile="$root/workunits/$wu/$hist"
                    science=(--seed 65477096 -np 14 -p 4.90652 1 0.386382 0.20556
                        1.74668 0.0420765 46.125 15.623 -215.279 114.242 181.825 353270 1.21041 2.87629)
                fi
                cd "$out"
                NBODY_WALK_FORCE_DUMP=xyz.bin NBODY_HIST_DUMP=hist.bin NBODY_SERIAL_PROOF_LOG=proof.log \
                    "$binary" -f "$root/workunits/$wu/params.lua" -h "$histfile" --nthreads 8 \
                    "${offline[@]}" "${science[@]}" >stdout.txt 2>stderr.txt
            )
            echo "ran $variant $wu"
        done
    done
    python tests/test_s13_serial.py "$runs"
fi
if [[ $stages == *default* ]]; then
    # Default card objects: orig = before S13-17 (build/s13-17-pre, reconstructed by reversing both
    # S13-17 patches), post = this tree. Same flags as the release (SERIAL_GAPS, STEP_OVERHEAD unset).
    export PATH="$shared/toolchain/cygwin/bin:$PATH"
    src=third_party/milkywayathome_client_196
    id=build/s13-serial/identity
    rm -rf "$id"; mkdir -p "$id/pre"
    files=(nbody/src/nbody_grav.c nbody/src/nbody_histogram.c nbody/src/nbody_mass.c nbody/src/nbody_plain.c
           nbody/src/nbody_tree.c)
    for f in "${files[@]}" nbody/include/nbody_mass.h; do
        mkdir -p "$id/pre/$(dirname "$f")"; cp "$src/$f" "$id/pre/$f"
    done
    for p in patches/zzzzzzzzzzzzzzzz-nbody-serial-gaps.patch patches/zzzzzzzzzzzzzzz-nbody-serial-marks.patch; do
        patch -s -R -p1 -d "$id/pre" < "$p"
    done
    # src/ helpers before S13-17 (walk order) are taken from git; the S13-17 proof helper is new.
    # The pre side also gets the pre-S13-17 nbody_mass.h (first on the include path).
    mkdir -p "$id/pre-src"
    git --no-optional-locks show HEAD:src/nbody_walk_order.h > "$id/pre-src/nbody_walk_order.h"
    cp "$id/pre/nbody/include/nbody_mass.h" "$id/pre-src/"
    source config/release.env
    cc=$shared/gcc-knc-16.2.0-4/bin/k1om-mpss-linux-gcc
    flags=$(make -s -C mk TARGET=card KNC_ROOT=C:/Users/xuzhi/Documents/gcc_knc/.work/_shared/gcc-knc-16.2.0-4 \
        -f Makefile -f ../tests/s13-overhead-flags.mk print-flags)
    objdump=$shared/toolchain/cross/bin/k1om-mpss-linux-objdump
    for f in "${files[@]}"; do
        name=$(basename "$f" .c)
        extra=
        [[ $name == nbody_grav ]] && extra="-DNBODY_WALK_PACKET=$WALK_PACKET"
        (cd mk && eval "\"$cc\" -I../$id/pre-src -I../$src/nbody/src $flags $extra -g0 -c ../$id/pre/$f -o ../$id/$name.pre.o")
        (cd mk && eval "\"$cc\" $flags $extra -g0 -c ../$src/$f -o ../$id/$name.post.o")
        for side in pre post; do
            "$objdump" -d --no-show-raw-insn "$id/$name.$side.o" | tail -n +3 > "$id/$name.$side.dis"
        done
        cmp "$id/$name.pre.dis" "$id/$name.post.dis"
        echo "PASS default build: $name.c card code identical with and without the S13-17 patches"
    done
fi
