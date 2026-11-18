#!/usr/bin/env bash
# Use a fresh directory on each invocation so captures can never append to an old map.
set -euo pipefail
cd "$(dirname "$0")/.."
root="$PWD"
runs=${RUN_ROOT:-runs/s13-tree}
export PATH="/c/Users/xuzhi/Documents/gcc_knc/.work/_shared/toolchain/cygwin/bin:$PATH"
export OMP_NUM_THREADS=8 OMP_DYNAMIC=FALSE
unset KNC_WRAPPER_FILES NBODY_WALK_CAPTURE NBODY_WALK_FORCE_DUMP NBODY_TREE_DUMP
for variant in ${VARIANTS:-release tree}; do
    case $variant in release|tree|release-timers|tree-timers) ;; *) exit 2;; esac
    binary="$root/build/s13-tree/x86-$variant/milkyway_nbody.exe"
    if [[ $variant == tree ]]; then binary="${binary%/*}/walk-stock-proof.exe"; fi
    cases='40k-steps core-small real-steps'
    if [[ $variant == *-timers ]]; then cases='40k-steps'; fi
    for wu in ${CASES:-$cases}; do
        out="$runs/$variant/$wu"
        mkdir -p "$(dirname "$out")"
        mkdir "$out"
        (
            source scripts/40k-steps-args.sh
            histfile="$root/workunits/40k/$hist"
            case $wu in
                40k-steps) ;;
                core-small|real-steps)
                    histfile="$root/workunits/$wu/$hist"
                    science=(--seed 65477096 -np 14 -p 4.90652 1 0.386382 0.20556
                        1.74668 0.0420765 46.125 15.623 -215.279 114.242 181.825 353270 1.21041 2.87629) ;;
                *) exit 2 ;;
            esac
            cd "$out"
            if [[ $variant != *-timers ]]; then export NBODY_WALK_FORCE_DUMP=xyz.bin NBODY_TREE_DUMP=nodes.bin; fi
            if [[ $variant/$wu == release/40k-steps ]]; then export NBODY_WALK_CAPTURE=initial; fi
            "$binary" -f "$root/workunits/$wu/params.lua" -h "$histfile" --nthreads 8 \
                "${offline[@]}" "${science[@]}" >stdout.txt 2>stderr.txt
        )
    done
done
if [[ -f "$runs/tree/real-steps/stderr.txt" && -f "$runs/release/real-steps/stderr.txt" ]]; then
    python3.12 tests/test_s13_tree.py "$runs"
fi
