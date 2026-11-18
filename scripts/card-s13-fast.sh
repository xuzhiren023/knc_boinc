#!/usr/bin/env bash
# Lead only. Each selected variant occupies exactly one exclusive booking.
set -euo pipefail
cd "$(dirname "$0")/.."
source scripts/40k-steps-args.sh
base=build/s13-fast
results=${RESULTS_DIR:-runs/card/s13-fast}
mkdir -p "$results"
for variant in ${VARIANTS:-release fast fast-timers}; do
    case $variant in release|fast|fast-timers) ;; *) echo "unknown variant $variant" >&2; exit 2 ;; esac
    out="$base/$variant"
    job="$results/$variant"
    mkdir "$job"
    cp "$out/compiler.txt" "$out/binaries.sha256" "$job/"
    manifest=$(cd "$job" && pwd)/binaries.sha256
    (cd "$out" && sha256sum -c "$manifest")
    files=(--file "$out/milkyway_nbody.mic" --file "workunits/40k/$hist")
    for lib in "$base"/runtime/*.so.*; do files+=(--file "$lib"); done
    inputs=(core-small real-steps 40k-steps)
    members=(claude-core-small.log claude-real-steps.log claude-40k-steps.log)
    if [[ $variant != fast-timers ]]; then
        files+=(--file "$out/capture.mic")
        inputs+=(117676 40k)
        members+=(claude-117676.log claude-40k.log claude-117676.bin claude-40k.bin)
    fi
    for input in "${inputs[@]}"; do
        cp "workunits/$input/params.lua" "$job/$input.lua"
        files+=(--file "$job/$input.lua")
    done
    status=0
    "${PYTHON:-python}" tools/card_run --benchmark --threads 240 --transfer ssh \
        --transport-timeout 300 --stage-timeout 600 --timeout 3600 \
        --receipt "$job/receipt.json" "${files[@]}" scripts/s13-fast-card-job.sh \
        "$variant" "${science[@]}" > "$job/return.tar" 2> "$job/runner.log" || status=$?
    if [[ ! -f $job/receipt.json ]]; then
        cat "$job/runner.log" >&2
        echo "Missing $job/receipt.json" >&2; exit 1
    fi
    # card_run appends receipt JSON after program stdout. tar stops at its EOF blocks.
    if (( status == 0 )); then tar -xf "$job/return.tar" -C "$job" "${members[@]}" || status=$?; fi
    runner_status=$status
    status=0
    "${PYTHON:-python}" scripts/s13-fast-compare.py "$results" "$variant" --record "$runner_status" 2>&1 | tee "$job/validation.txt" || status=$?
    if (( status != 0 )); then cat "$job/runner.log" >&2; exit "$status"; fi
done
