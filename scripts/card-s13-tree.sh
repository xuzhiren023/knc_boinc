#!/usr/bin/env bash
# Lead's 240-thread 40k-steps A/B. Allow about six minutes per selected job.
set -euo pipefail
cd "$(dirname "$0")/.."
source scripts/40k-steps-args.sh
runtime=/c/Users/xuzhi/Documents/gcc_knc/.work/_shared/gcc-knc-16.2.0/k1om-mpss-linux/lib64
out=${RUN_ROOT:-runs/card/s13-tree}
mkdir -p "$out"
for variant in ${VARIANTS:-release-timers tree-timers release tree}; do
    case $variant in release|tree|release-timers|tree-timers) ;; *) exit 2;; esac
    job="$out/$variant"
    mkdir "$job"
    python tools/card_run --benchmark --threads 240 --timeout 3600 --receipt "$job/receipt.json" \
        --file "build/s13-tree/card-$variant/milkyway_nbody.mic" \
        --file workunits/40k-steps/params.lua --file "workunits/40k/$hist" \
        --file "$runtime/libgomp.so.1" --file "$runtime/libstdc++.so.6" --file "$runtime/libgcc_s.so.1" \
        scripts/card-launch-env.sh OMP_NUM_THREADS=240 ./milkyway_nbody.mic \
        -f params.lua -h "$hist" --nthreads 240 "${offline[@]}" "${science[@]}" >"$job/log.txt" 2>&1
    python tests/test_40k_steps.py "$job/log.txt"
    if [[ $variant == *-timers ]]; then
        awk '/^INITIAL_GRAVITY / {split($2, a, "="); initial=a[2]; initCount++}
             /^PHASE tree_/ {print}
             /^PHASE nbMakeTree / {tree=$3; maps=$4}
             /^PHASE whole_run / {whole=$3}
             /^PHASE setup / {setup=$3}
             END {if (maps != 129 || initCount != 1 || !setup || whole <= setup) exit 1
                  printf "forward tree %.6f s, post-setup %.6f s\n", tree-initial, whole-setup}' "$job/log.txt"
    fi
done
