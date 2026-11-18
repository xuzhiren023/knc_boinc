#!/usr/bin/env bash
# Lead only. Run in the staged S13-10 worktree, in a booked card window.
set -euo pipefail
cd "$(dirname "$0")/.."
source scripts/40k-steps-args.sh
runtime=/c/Users/xuzhi/Documents/gcc_knc/.work/_shared/gcc-knc-16.2.0/k1om-mpss-linux/lib64
results=runs/card/40k-steps
mkdir -p runs/card
mkdir "$results"
verdict=0
for variant in ${VARIANTS:-release profile}; do
    python tools/card_run --benchmark --threads 240 --timeout 3600 \
        --receipt "$results/$variant.json" \
        --file "build/40k-steps/card-$variant/milkyway_nbody.mic" \
        --file workunits/40k-steps/params.lua --file "workunits/40k/$hist" \
        --file "$runtime/libgomp.so.1" --file "$runtime/libstdc++.so.6" --file "$runtime/libgcc_s.so.1" \
        scripts/card-launch-env.sh OMP_NUM_THREADS=240 ./milkyway_nbody.mic \
        -f params.lua -h "$hist" --nthreads 240 "${offline[@]}" "${science[@]}" \
        > "$results/$variant.txt" 2>&1
    python tests/test_40k_steps.py "$results/$variant.txt" || verdict=1
done
python scripts/profile-40k-steps.py "$results/profile.txt" --threads 240
exit "$verdict"
