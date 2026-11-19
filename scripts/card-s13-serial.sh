#!/usr/bin/env bash
# S13-17, lead only. One exclusive whole-card booking per selected variant (card_run --benchmark), each a
# 40k-steps run at 240 threads (release placement), about 6-7 min per job (setup is about 6 min of it).
#   VARIANTS="release-timers new-timers release-overhead new-overhead" (default; any subset, any order)
#   release-timers    release options, PHASE_TIMERS=1                          (timing baseline)
#   new-timers        the same plus SERIAL_GAPS=15                              (timing candidate)
#   release-overhead  release + PHASE_TIMERS=1 STEP_OVERHEAD=1                  (serial attribution, before)
#   new-overhead      the same plus SERIAL_GAPS=15                              (serial attribution, after)
# Every job checks all eight likelihoods against workunits/40k-steps/reference.txt.
# Build first: bash scripts/build-s13-serial.sh card. Results: runs/card/s13-serial/<variant>/.
# Then: python scripts/s13-serial-validate.py --summary runs/card/s13-serial
set -euo pipefail
cd "$(dirname "$0")/.."
source scripts/40k-steps-args.sh
base=build/s13-serial
results=${RESULTS_DIR:-runs/card/s13-serial}
mkdir -p "$results"
for variant in ${VARIANTS:-release-timers new-timers release-overhead new-overhead}; do
    case $variant in
        release-timers|new-timers|release-overhead|new-overhead) ;;
        *) echo "unknown variant $variant" >&2; exit 2 ;;
    esac
    job="$results/$variant"
    mkdir "$job"
    cp "$base/compiler.txt" "$job/"
    grep -E "[ *]card-$variant/(milkyway_nbody.mic|options.txt)$" "$base/card-binaries.sha256" > "$job/binaries.sha256"
    cp "$base/card-$variant/options.txt" "$job/"
    case $variant in new-*) grep -qx SERIAL_GAPS=15 "$job/options.txt" || { echo "$variant is not SERIAL_GAPS=15" >&2; exit 1; } ;; esac
    manifest=$(cd "$job" && pwd)/binaries.sha256
    (cd "$base" && sha256sum -c "$manifest")
    files=()
    for lib in "$base"/runtime/*.so.*; do files+=(--file "$lib"); done
    files+=(--file "$base/card-$variant/milkyway_nbody.mic" --file workunits/40k-steps/params.lua
            --file "workunits/40k/$hist")
    status=0
    "${PYTHON:-python}" tools/card_run --benchmark --threads 240 --transfer ssh \
        --transport-timeout 300 --stage-timeout 600 --timeout 2700 \
        --receipt "$job/receipt.json" "${files[@]}" scripts/s13-serial-card-job.sh \
        "$variant" "${science[@]}" > "$job/return.tar" 2> "$job/runner.log" || status=$?
    if [[ ! -f $job/receipt.json ]]; then
        cat "$job/runner.log" >&2
        echo "Missing $job/receipt.json" >&2; exit 1
    fi
    # card_run appends receipt JSON after program stdout; tar stops at its end-of-archive blocks.
    tar -xf "$job/return.tar" -C "$job" "claude-$variant.log" || { cat "$job/runner.log" >&2; exit 1; }
    echo "card_run status $status" > "$job/validation.txt"
    "${PYTHON:-python}" scripts/s13-serial-validate.py "$job" "$variant" 2>&1 | tee -a "$job/validation.txt"
    (( status == 0 )) || { cat "$job/runner.log" >&2; exit "$status"; }
done
"${PYTHON:-python}" scripts/s13-serial-validate.py --summary "$results"
