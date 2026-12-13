#!/usr/bin/env bash
# Lead only. S13-19 card jobs for the -mphinix / LTO / PGO variants; each job is one exclusive booking
# (--benchmark --threads 240). Build first with the same PREFIX: PREFIX=<prefix> bash scripts/build-s13-19.sh
#   MODE=identity VARIANTS='A L' bash scripts/card-s13-19.sh   one identity job per variant (about 12 card minutes
#       each: core-small, real-steps, 40k-steps with all eight likelihoods against the frozen references and A's
#       job; generation-only captures of 117676 and 40k against the frozen hashes). Same job as S13-18.
#   MODE=train bash scripts/card-s13-19.sh                     PGO training (about 15 card minutes: the instrumented
#       A program once on 40k-steps at 240 threads, about 10x slower with -fprofile-update=atomic); imports the
#       counters into build/s13-19/profile. Then PREFIX=... bash scripts/build-s13-19.sh builds G LG PnLG PLG.
#   MODE=timing VARIANT=LG [ORDER=ABBAABBA] bash scripts/card-s13-19.sh
#       ABBA timing of VARIANT (B) against A on 40k-steps (about 12 card minutes for 8 runs of ~70 s plus staging).
# Results under RESULTS_DIR (default runs/card/s13-19). CARD_RUN_ARGS: extra card_run options, word-split
# (e.g. --baseline-name NAME to admit an owner-approved card process).
set -euo pipefail
cd "$(dirname "$0")/.."
source scripts/40k-steps-args.sh
read -ra card_run_extra <<< "${CARD_RUN_ARGS:-}"
prefix=${PREFIX:-E:/gcc_knc/.work/_shared/gcc-knc-16.2.0-e4d25257330}
stage=${STAGE_DIR:-build/s13-19/card}
results=${RESULTS_DIR:-runs/card/s13-19}
mode=${MODE:-identity}
run_card() {  # run_card JOB TIMEOUT JOB_SCRIPT ARGS... (stdout of the job script is the returned tar)
    local job=$1 timeout=$2
    shift 2
    local status=0
    "${PYTHON:-python}" tools/card_run --benchmark --threads 240 --transfer ssh "${card_run_extra[@]}" \
        --transport-timeout 300 --stage-timeout 600 --timeout "$timeout" \
        --receipt "$job/receipt.json" "${files[@]}" "$@" > "$job/return.tar" 2> "$job/runner.log" || status=$?
    if [[ ! -f $job/receipt.json ]]; then
        cat "$job/runner.log" >&2
        echo "Missing $job/receipt.json" >&2; exit 1
    fi
    return $status
}
check_staged() {  # check_staged DIR JOB: staged files unchanged since the build, compiler.txt is PREFIX as installed
    cp "$1/binaries.sha256" "$2/"
    local manifest
    manifest=$(cd "$2" && pwd)/binaries.sha256
    (cd "$1" && sha256sum --quiet -c "$manifest")
    [[ -f $1/compiler.txt ]] || { echo "Missing staged compiler.txt in $1; restage with PREFIX=$prefix" >&2; return 1; }
    cp "$1/compiler.txt" "$2/"
    MSYS2_ARG_CONV_EXCL='*' "${PYTHON:-python}" scripts/s13-18-compare.py --check-prefix "$1/compiler.txt" "$prefix"
}
case $mode in
identity)
    for variant in ${VARIANTS:?set VARIANTS, e.g. VARIANTS=\'A L\'}; do
        out=$stage/$variant
        [[ -f $out/milkyway_nbody.mic ]] || { echo "no staged variant $out" >&2; exit 2; }
        job=$results/$variant
        mkdir -p "$results"
        mkdir "$job"
        check_staged "$out" "$job"
        files=(--file "$out/milkyway_nbody.mic" --file "$out/capture.mic" --file "workunits/40k/$hist")
        for lib in "$out"/*.so*; do files+=(--file "$lib"); done
        for input in core-small real-steps 40k-steps 117676 40k; do
            cp "workunits/$input/params.lua" "$job/$input.lua"
            files+=(--file "$job/$input.lua")
        done
        members=(claude-core-small.log claude-real-steps.log claude-40k-steps.log
                 claude-117676.log claude-40k.log claude-117676.bin claude-40k.bin)
        capture_args=()
        if grep -Eq '^options=.* PGO=use( |$)' "$out/compiler.txt"; then
            for input in 117676 40k; do
                printf '\n' >> "$job/$input.lua"
                cat tests/s13-19-capture.lua >> "$job/$input.lua"
            done
            capture_args=(--pgo-capture)
            members=(claude-core-small.log claude-real-steps.log claude-40k-steps.log
                     claude-117676.log claude-40k.log claude-117676.bin.txt claude-40k.bin.txt)
        fi
        status=0
        run_card "$job" 3600 scripts/s13-fast-card-job.sh "$variant" "${capture_args[@]}" "${science[@]}" || status=$?
        # card_run appends receipt JSON after program stdout. tar stops at its EOF blocks.
        if (( status == 0 )); then tar -xf "$job/return.tar" -C "$job" "${members[@]}" || status=$?; fi
        runner_status=$status
        status=0
        "${PYTHON:-python}" scripts/s13-19-compare.py identity "$results" "$variant" --record "$runner_status" 2>&1 \
            | tee "$job/validation.txt" || status=$?
        if (( status != 0 )); then cat "$job/runner.log" >&2; exit "$status"; fi
    done
    ;;
train)
    out=$stage/train
    job=$results/train
    # Inputs are validated before any job directory is made (round 2).
    for file in milkyway_nbody.mic pgo-path.env binaries.sha256 compiler.txt; do
        [[ -f $out/$file ]] || { echo "no staged training program: $out/$file missing" >&2; exit 2; }
    done
    mkdir -p "$results"
    mkdir "$job"
    check_staged "$out" "$job"
    cp "workunits/40k-steps/params.lua" "$job/40k-steps.lua"
    files=(--file "$out/milkyway_nbody.mic" --file "$out/pgo-path.env" --file "workunits/40k/$hist"
           --file "$job/40k-steps.lua")
    for lib in "$out"/*.so*; do files+=(--file "$lib"); done
    status=0
    run_card "$job" 5400 scripts/s13-19-train-job.sh "${science[@]}" || status=$?
    if (( status == 0 )); then tar -xf "$job/return.tar" -C "$job" claude-train.log || status=$?; fi
    if (( status != 0 )); then cat "$job/runner.log" >&2; exit "$status"; fi
    "${PYTHON:-python}" scripts/s13-19-compare.py import-profile "$job" 2>&1 | tee "$job/import.txt"
    echo "Next: PREFIX=$prefix bash scripts/build-s13-19.sh   (builds the PGO variants with build/s13-19/profile)"
    ;;
timing)
    variant=${VARIANT:?set VARIANT, e.g. VARIANT=LG}
    order=${ORDER:-ABBAABBA}
    [[ $order =~ ^[AB]+$ ]] || { echo "ORDER must be A/B letters" >&2; exit 2; }
    # At least two A/B pairs as s13-19-compare.py timing pairs the runs (1-2, 3-4, ...; a pair counts only if it holds
    # one A and one B), and no unpaired run: AABB, BBAA, AAAA or ABA would give no verdict.
    pairs=0
    for ((i = 0; i + 1 < ${#order}; i += 2)); do [[ ${order:i:1} == "${order:i+1:1}" ]] || pairs=$((pairs + 1)); done
    (( ${#order} % 2 == 0 && pairs * 2 == ${#order} && pairs >= 2 )) \
        || { echo "ORDER $order must be at least two A/B pairs, each pair one A and one B (e.g. ABBA, ABBAABBA)" >&2; exit 2; }
    for arm in A "$variant"; do
        [[ -f $stage/$arm/milkyway_nbody.mic && -f $stage/$arm/binaries.sha256 ]] \
            || { echo "no staged variant $stage/$arm" >&2; exit 2; }
    done
    job=$results/timing-$variant
    mkdir -p "$results"
    mkdir "$job"
    for arm in A "$variant"; do
        mkdir "$job/$arm"
        check_staged "$stage/$arm" "$job/$arm"
    done
    # Both arms ship the same runtimes (same PREFIX), so one set is staged.
    for lib in "$stage/A"/*.so*; do cmp -s "$lib" "$stage/$variant/$(basename "$lib")" \
        || { echo "runtime $(basename "$lib") differs between A and $variant" >&2; exit 1; }; done
    # Debug sections stripped (code and data unchanged) so two programs plus the runtimes fit card_run's 64 MiB.
    objcopy=/c/Users/xuzhi/Documents/gcc_knc/.work/_shared/toolchain/cross/bin/k1om-mpss-linux-objcopy
    PATH="/c/Users/xuzhi/Documents/gcc_knc/.work/_shared/toolchain/cygwin/bin:$PATH" "$objcopy" --strip-debug \
        "$stage/A/milkyway_nbody.mic" "$job/a.mic"
    PATH="/c/Users/xuzhi/Documents/gcc_knc/.work/_shared/toolchain/cygwin/bin:$PATH" "$objcopy" --strip-debug \
        "$stage/$variant/milkyway_nbody.mic" "$job/b.mic"
    cp "workunits/40k-steps/params.lua" "$job/40k-steps.lua"
    files=(--file "$job/a.mic" --file "$job/b.mic" --file "workunits/40k/$hist" --file "$job/40k-steps.lua")
    for lib in "$stage/A"/*.so*; do files+=(--file "$lib"); done
    status=0
    run_card "$job" 3600 scripts/s13-19-timing-job.sh "$order" "${science[@]}" || status=$?
    if (( status == 0 )); then tar -xf "$job/return.tar" -C "$job" || status=$?; fi
    if (( status != 0 )); then cat "$job/runner.log" >&2; exit "$status"; fi
    "${PYTHON:-python}" scripts/s13-19-compare.py timing "$job" 2>&1 | tee "$job/timing.txt"
    ;;
*) echo "MODE must be identity, train or timing" >&2; exit 2 ;;
esac
