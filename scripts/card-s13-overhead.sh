#!/usr/bin/env bash
# S13-16, lead only. One exclusive whole-card booking per selected variant (card_run --benchmark).
#   VARIANTS="t240 t120 t60 pair micro" (default; any subset, any order)
#   t240   40k-steps, 240 threads, release placement (libgomp KNC default)            about 7 min
#   t120   40k-steps, 120 threads, 2 per core (60 core places, OMP_PROC_BIND=spread)     about 9 min (estimate)
#   t60    40k-steps,  60 threads, 1 per core                                            about 14 min (estimate)
#   pair   two concurrent 40k-steps runs, 120 threads each, cores 0-29 and 30-59         about 10 min (estimate)
#   micro  libgomp micro-benchmark, 240/120/60 threads and 120 packed on 30 cores,
#          OMP_WAIT_POLICY default/active/passive                                       about 2 min
# Build first: bash scripts/build-s13-overhead.sh card. Results: runs/card/s13-overhead/<variant>/.
set -euo pipefail
cd "$(dirname "$0")/.."
source scripts/40k-steps-args.sh
base=build/s13-overhead
results=${RESULTS_DIR:-runs/card/s13-overhead}
mkdir -p "$results"
for variant in ${VARIANTS:-t240 t120 t60 pair micro}; do
    case $variant in
        t240|t120|t60) members=(claude-$variant.log) ;;
        pair) members=(claude-pair.log claude-pairA.log claude-pairB.log) ;;
        micro) members=(claude-micro.log) ;;
        *) echo "unknown variant $variant" >&2; exit 2 ;;
    esac
    job="$results/$variant"
    mkdir "$job"
    cp "$base/card/compiler.txt" "$base/card/binaries.sha256" "$job/"
    manifest=$(cd "$job" && pwd)/binaries.sha256
    (cd "$base/card" && sha256sum -c "$manifest")
    files=()
    for lib in "$base"/runtime/*.so.*; do files+=(--file "$lib"); done
    if [[ $variant == micro ]]; then
        files+=(--file "$base/card/omp_overhead.mic")
        timeout=900
    else
        files+=(--file "$base/card/milkyway_nbody.mic" --file workunits/40k-steps/params.lua
                --file "workunits/40k/$hist")
        timeout=2700
    fi
    status=0
    "${PYTHON:-python}" tools/card_run --benchmark --threads 240 --transfer ssh \
        --transport-timeout 300 --stage-timeout 600 --timeout "$timeout" \
        --receipt "$job/receipt.json" "${files[@]}" scripts/s13-overhead-card-job.sh \
        "$variant" "${science[@]}" > "$job/return.tar" 2> "$job/runner.log" || status=$?
    if [[ ! -f $job/receipt.json ]]; then
        cat "$job/runner.log" >&2
        echo "Missing $job/receipt.json" >&2; exit 1
    fi
    # card_run appends receipt JSON after program stdout; tar stops at its end-of-archive blocks.
    tar -xf "$job/return.tar" -C "$job" "${members[@]}" || { cat "$job/runner.log" >&2; exit 1; }
    echo "card_run status $status" > "$job/validation.txt"
    "${PYTHON:-python}" scripts/s13-overhead-validate.py "$job" "$variant" 2>&1 | tee -a "$job/validation.txt"
    (( status == 0 )) || { cat "$job/runner.log" >&2; exit "$status"; }
done
