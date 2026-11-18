#!/usr/bin/env bash
# Each host job uses its own empty run directory and the release science options.
set -euo pipefail
cd "$(dirname "$0")/.."
root=../../../..
export PATH="/c/Users/xuzhi/Documents/gcc_knc/.work/_shared/toolchain/cygwin/bin:$PATH"
export OMP_NUM_THREADS=8 OMP_DYNAMIC=FALSE
unset KNC_WRAPPER_FILES NBODY_WALK_CAPTURE
source scripts/40k-steps-args.sh
for variant in ${VARIANTS:-release walk}; do
    case $variant in release|walk) ;; *) exit 2;; esac
    binary="$root/build/s13-walk/x86-$variant/milkyway_nbody.exe"
    if [[ $variant == walk ]]; then binary="${binary%/*}/walk-stock-proof.exe"; fi
    for wu in 40k-steps core-small real-steps; do
        out="runs/s13-walk/$variant/$wu"
        mkdir -p "$(dirname "$out")"
        mkdir "$out"
        (
            cd "$out"
            export NBODY_WALK_FORCE_DUMP=xyz.bin
            params="$root/workunits/$wu/params.lua"
            if [[ $wu == 40k-steps ]]; then
                histfile="$root/workunits/40k/$hist"
                if [[ $variant == release ]]; then export NBODY_WALK_CAPTURE=initial; fi
            else
                histfile="$root/workunits/$wu/$hist"
                science=(--seed 65477096 -np 14 -p 4.90652 1 0.386382 0.20556
                    1.74668 0.0420765 46.125 15.623 -215.279 114.242 181.825 353270 1.21041 2.87629)
            fi
            "$binary" -f "$params" -h "$histfile" --nthreads 8 "${offline[@]}" "${science[@]}" >stdout.txt 2>stderr.txt
        )
    done
done
if [[ -d runs/s13-walk/release && -d runs/s13-walk/walk ]]; then python3.12 tests/test_s13_walk.py; fi
