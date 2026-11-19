#!/usr/bin/env bash
# Lead only: S13-07 star setup on the card, 240 threads, one booked job per variant. Build first:
#   VARIANTS='...' bash scripts/build-s13-setup.sh
# Round 2 (default; config/release.env toolchain gcc-knc-16.2.0-4 -O3, tree 5, packet walk), scripts/s13-setup-card-job.sh:
#   release-fast        PHASE timers, whole runs of core-small, real-steps, 40k-steps: eight likelihoods each vs
#                       workunits/<case>/reference.txt; prints setup and post-setup seconds          (about 11 min)
#   hoist-fast          the same with DF_AHEAD=1 DF_HOIST=1                                          (about 3 min)
#   hoist-fast-check    the shipped DF_AHEAD=1 DF_HOIST=1 program + SETUP_HASH=1, generation only on 40k-steps and
#                       the full 117676: body hash and chained dSFMT state hash vs the x86 exact scalar profile
#                       (tests/references/s13-setup.json)                                           (about 5 min)
#   ahead-fast, ahead-fast-check   the same for DF_AHEAD=1 alone (optional)                         (about 4 and 7 min)
# Round 1 (gcc-knc-16.2.0 -O2), 40k-steps only, unchanged:
#   release-stats, ahead-stats, hoist-stats, hoist-check   generation only, instrumented diagnostic generators
#   release-timers, ahead-timers, hoist-timers, release, ahead, hoist   whole 128-step case
# Minutes are estimates from the frozen predictions, not measured; staging adds about a minute per job.
# VARIANTS='hoist-fast-check' bash scripts/card-s13-setup.sh    runs one. Receipts and logs: runs/card/s13-setup/<variant>/
set -euo pipefail
cd "$(dirname "$0")/.."
source scripts/40k-steps-args.sh
runtime=/c/Users/xuzhi/Documents/gcc_knc/.work/_shared/gcc-knc-16.2.0/k1om-mpss-linux/lib64
out=${RUN_ROOT:-runs/card/s13-setup}
test -s docs/pilot-study/predictions.json
mkdir -p "$out"
for variant in ${VARIANTS:-release-fast hoist-fast hoist-fast-check}; do
    case $variant in
        release|ahead|hoist|release-timers|ahead-timers|hoist-timers|release-stats|ahead-stats|hoist-stats|hoist-check)
            grep -q '"id": "s13-07-setup-ahead"' docs/pilot-study/predictions.json ;;
        release-fast|ahead-fast|hoist-fast|ahead-fast-check|hoist-fast-check)
            grep -q '"id": "s13-07-setup-fast"' docs/pilot-study/predictions.json ;;
        *) echo "unknown variant $variant" >&2; exit 2 ;;
    esac
    binary="build/s13-setup/card/$variant/milkyway_nbody.mic"
    test "$(sha256sum "$binary" | cut -d' ' -f1)" = "$(cat "build/s13-setup/card/$variant/sha256.txt")"
    job="$out/$variant"
    mkdir "$job"
    cp "build/s13-setup/card/$variant/sha256.txt" "$job/binary.sha256"
    case $variant in
        *-fast|*-fast-check)
            cp "build/s13-setup/card/$variant/compiler.txt" "$job/"
            files=(--file "$binary" --file "workunits/40k/$hist")
            for lib in libgomp.so.1 libstdc++.so.6 libgcc_s.so.1; do files+=(--file "$runtime/$lib"); done
            if [[ $variant == *-check ]]; then inputs=(40k-steps 117676); else inputs=(core-small real-steps 40k-steps); fi
            members=()
            for input in "${inputs[@]}"; do
                cp "workunits/$input/params.lua" "$job/$input.lua"
                files+=(--file "$job/$input.lua")
                members+=("claude-$input.log")
            done
            status=0
            "${PYTHON:-python}" tools/card_run --benchmark --threads 240 --transfer ssh --transport-timeout 300 --stage-timeout 600 \
                --timeout 3600 --receipt "$job/receipt.json" "${files[@]}" scripts/s13-setup-card-job.sh \
                "$variant" "${science[@]}" > "$job/return.tar" 2> "$job/runner.log" || status=$?
            [[ -f $job/receipt.json ]] || { cat "$job/runner.log" >&2; echo "missing $job/receipt.json" >&2; exit 1; }
            # card_run appends receipt JSON after program stdout; tar stops at its end-of-archive blocks.
            (( status != 0 )) || tar -xf "$job/return.tar" -C "$job" "${members[@]}" || status=$?
            if (( status != 0 )); then cat "$job/runner.log" >&2; exit "$status"; fi
            "${PYTHON:-python}" scripts/s13-setup-card.py --job "$job" "$variant" | tee "$job/validation.txt" ;;
        *)
            environment=(OMP_NUM_THREADS=240)
            diagnostic=0
            case $variant in *-stats|hoist-check) diagnostic=1; environment+=(S8_GENERATION_ONLY=1) ;; esac
            python tools/card_run --benchmark --threads 240 --timeout 3600 --receipt "$job/receipt.json" \
                --file "$binary" \
                --file workunits/40k-steps/params.lua --file "workunits/40k/$hist" \
                --file "$runtime/libgomp.so.1" --file "$runtime/libstdc++.so.6" --file "$runtime/libgcc_s.so.1" \
                scripts/card-launch-env.sh "${environment[@]}" ./milkyway_nbody.mic \
                -f params.lua -h "$hist" --nthreads 240 "${offline[@]}" "${science[@]}" >"$job/log.txt" 2>&1
            if [[ $diagnostic == 1 ]]; then
                python scripts/s13-setup-card.py "$job/log.txt" "$variant"
            else
                python tests/test_40k_steps.py "$job/log.txt"
                if [[ $variant == *-timers ]]; then
                    awk '/^PHASE setup / {setup=$3} /^PHASE whole_run / {whole=$3}
                         END {if (!setup || whole <= setup) exit 1
                              printf "setup %.3f s, post-setup %.3f s\n", setup, whole-setup}' "$job/log.txt"
                fi
            fi ;;
    esac
done
