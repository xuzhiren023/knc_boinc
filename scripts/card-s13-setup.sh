#!/usr/bin/env bash
# Lead only: S13-07 star-setup A/B on the card, 40k-steps, 240 threads, one booked job per variant.
#   release-stats, ahead-stats, hoist-stats      generation only (exit after star setup): about 6, 3 and 2 minutes.
#                                                Each prints the body hash (checked against the x86 exact scalar
#                                                profile), wave counters and wave timers.
#   hoist-check                                  generation only: every node block through the S10-09 kernel and the
#                                                DF_HOIST kernel, all bits compared on the card (about 4 minutes).
#   release-timers, ahead-timers, hoist-timers   the whole 128-step case with PHASE timers. Checks the eight
#                                                likelihood tags and prints PHASE setup.
#   release, ahead, hoist                        the same without timers (optional).
# ahead = DF_AHEAD=1; hoist = DF_AHEAD=1 DF_HOIST=1. Minutes are from the frozen prediction, not measured.
# VARIANTS='ahead-stats' bash scripts/card-s13-setup.sh    runs one. Build first: bash scripts/build-s13-setup.sh
set -euo pipefail
cd "$(dirname "$0")/.."
source scripts/40k-steps-args.sh
runtime=/c/Users/xuzhi/Documents/gcc_knc/.work/_shared/gcc-knc-16.2.0/k1om-mpss-linux/lib64
out=${RUN_ROOT:-runs/card/s13-setup}
test -s docs/pilot-study/predictions.json && grep -q '"id": "s13-07-setup-ahead"' docs/pilot-study/predictions.json
mkdir -p "$out"
for variant in ${VARIANTS:-release-stats ahead-stats hoist-stats hoist-check release-timers ahead-timers hoist-timers}; do
    case $variant in release|ahead|hoist|release-timers|ahead-timers|hoist-timers|release-stats|ahead-stats|hoist-stats|hoist-check) ;; *) exit 2;; esac
    binary="build/s13-setup/card/$variant/milkyway_nbody.mic"
    test "$(sha256sum "$binary" | cut -d' ' -f1)" = "$(cat "build/s13-setup/card/$variant/sha256.txt")"
    job="$out/$variant"
    mkdir "$job"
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
    fi
done
