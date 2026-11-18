#!/usr/bin/env bash
# Run one shortened host case. The binaries come from build-40k-steps.sh.
set -euo pipefail
cd "$(dirname "$0")/.."
root=$PWD
export PATH="/c/Users/xuzhi/Documents/gcc_knc/.work/_shared/toolchain/cygwin/bin:$PATH"
unset KNC_WRAPPER_FILES NBODY_WALK_FORCE_DUMP
export OMP_NUM_THREADS=8 OMP_DYNAMIC=FALSE
source scripts/40k-steps-args.sh
variant=${1:?stock, release or profile}
case $variant in stock|release|profile) ;; *) exit 2;; esac
binary="$root/build/40k-steps/x86-$variant/milkyway_nbody.exe"
mkdir -p runs/40k-steps
mkdir "runs/40k-steps/$variant"
cd "runs/40k-steps/$variant"
"$binary" -f "$root/workunits/40k-steps/params.lua" -h "$root/workunits/40k/$hist" \
    --nthreads 8 "${offline[@]}" "${science[@]}" > stdout.txt 2> stderr.txt
