#!/usr/bin/env bash
# Lead's 40k-steps window. Allow about six minutes per selected job.
set -euo pipefail
cd "$(dirname "$0")/.."
source scripts/40k-steps-args.sh
runtime=/c/Users/xuzhi/Documents/gcc_knc/.work/_shared/gcc-knc-16.2.0/k1om-mpss-linux/lib64
out=runs/card/s13-walk
mkdir -p "$out"
for variant in ${VARIANTS:-release walk release-timers walk-timers release-profile walk-profile}; do
    case $variant in release|walk|release-timers|walk-timers|release-profile|walk-profile) ;; *) exit 2;; esac
    job="$out/$variant"
    mkdir "$job"
    python tools/card_run --benchmark --threads 240 --timeout 3600 --receipt "$job/receipt.json" \
        --file "build/s13-walk/card-$variant/milkyway_nbody.mic" \
        --file workunits/40k-steps/params.lua --file "workunits/40k/$hist" \
        --file "$runtime/libgomp.so.1" --file "$runtime/libstdc++.so.6" --file "$runtime/libgcc_s.so.1" \
        scripts/card-launch-env.sh OMP_NUM_THREADS=240 ./milkyway_nbody.mic \
        -f params.lua -h "$hist" --nthreads 240 "${offline[@]}" "${science[@]}" >"$job/log.txt" 2>&1
    python tests/test_40k_steps.py "$job/log.txt"
    if [[ $variant == *-profile ]]; then
        python scripts/profile-40k-steps.py "$job/log.txt" --threads 240
    fi
done
