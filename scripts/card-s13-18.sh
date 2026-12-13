#!/usr/bin/env bash
# Lead only. S13-18 card validation of the release and the candidate compiler builds; each selected variant is one
# exclusive booking (240 threads). Build first with the same PREFIX:
#   PREFIX=<GCC-KNC prefix> bash scripts/build-s13-18.sh
#   PREFIX=<GCC-KNC prefix> bash scripts/card-s13-18.sh   (VARIANTS=candidate by default; 'release' runs the
#   round-1 release stage, built before the pins blocked release builds)
# Each job runs core-small, real-steps and 40k-steps with the shipped program (all eight likelihood tags against the
# frozen references and against the other build) and generation-only captures of the full 117676 and 40k inputs
# (initial bodies against the frozen hashes and byte for byte between builds). The staged runtimes are the package's.
set -euo pipefail
cd "$(dirname "$0")/.."
source scripts/40k-steps-args.sh
# CARD_RUN_ARGS: extra card_run options, word-split (e.g. --baseline-name NAME to admit an owner-approved card process).
read -ra card_run_extra <<< "${CARD_RUN_ARGS:-}"
prefix=${PREFIX:-C:/Users/xuzhi/Documents/gcc_knc/.work/_shared/gcc-knc-16.2.0-ce1f78844d1}
stage=${STAGE_DIR:-build/s13-18/card}
results=${RESULTS_DIR:-runs/card/s13-18}
mkdir -p "$results"
for variant in ${VARIANTS:-candidate}; do
    case $variant in release|candidate) ;; *) echo "unknown variant $variant" >&2; exit 2 ;; esac
    out=$stage/$variant
    if [[ $variant == candidate ]]; then
        MSYS2_ARG_CONV_EXCL='*' "${PYTHON:-python}" scripts/s13-18-compare.py --check-prefix "$out/compiler.txt" "$prefix"
    fi
    job=$results/$variant
    mkdir "$job"
    cp "$out/compiler.txt" "$out/binaries.sha256" "$job/"
    manifest=$(cd "$job" && pwd)/binaries.sha256
    (cd "$out" && sha256sum --quiet -c "$manifest")
    files=(--file "$out/milkyway_nbody.mic" --file "$out/capture.mic" --file "workunits/40k/$hist")
    for lib in "$out"/*.so*; do files+=(--file "$lib"); done
    for input in core-small real-steps 40k-steps 117676 40k; do
        cp "workunits/$input/params.lua" "$job/$input.lua"
        files+=(--file "$job/$input.lua")
    done
    members=(claude-core-small.log claude-real-steps.log claude-40k-steps.log
             claude-117676.log claude-40k.log claude-117676.bin claude-40k.bin)
    status=0
    "${PYTHON:-python}" tools/card_run --benchmark --threads 240 --transfer ssh "${card_run_extra[@]}" \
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
    "${PYTHON:-python}" scripts/s13-18-compare.py "$results" "$variant" --record "$runner_status" 2>&1 \
        | tee "$job/validation.txt" || status=$?
    if (( status != 0 )); then cat "$job/runner.log" >&2; exit "$status"; fi
done
