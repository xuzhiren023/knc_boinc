#!/usr/bin/env bash
# S13-07 card binaries (release options, 40k-steps). VARIANTS selects:
#   release, ahead, hoist                        timing binaries, no instrumentation (hoist = DF_AHEAD=1 DF_HOIST=1)
#   release-timers, ahead-timers, hoist-timers   + PHASE_TIMERS=1 (prints PHASE setup)
#   release-stats, ahead-stats, hoist-stats      generation-only diagnostic generators: body hash, wave counters, wave timers
#   hoist-check                                  generation-only: every node block through both kernels, all bits compared
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p build/tmp
export TMPDIR="$PWD/build/tmp" TMP="$PWD/build/tmp" TEMP="$PWD/build/tmp"
shared=/c/Users/xuzhi/Documents/gcc_knc/.work/_shared
export PATH="$shared/toolchain/cygwin/bin:$PATH"
export PYTHONDONTWRITEBYTECODE=1
unset WALK_ORDER WALK_HUGEPAGES WALK_MEMORY_PROOF WALK_HOT WALK_PREFETCH WALK_SCHEDULE
unset GEN_PIPELINE GEN_PROFILE WALK_PROFILE WALK_PROOF DF_AHEAD
source config/release.env
python3 scripts/s13-setup.py prepare
for variant in ${VARIANTS:-release-timers ahead-timers hoist-timers release ahead hoist release-stats ahead-stats hoist-stats hoist-check}; do
    options=()
    case $variant in
        release|ahead|hoist) tree=plain ;;
        release-timers|ahead-timers|hoist-timers) tree=timers; options+=(PHASE_TIMERS=1) ;;
        release-stats|ahead-stats|hoist-stats|hoist-check) tree=plain ;;
        *) exit 2 ;;
    esac
    out="build/s13-setup/card-$tree"
    final="build/s13-setup/card/$variant"
    mkdir -p "$out" "$final"
    case $variant in
        *-stats|hoist-check)
            v=batch; [[ $variant != ahead-stats ]] || v=ahead; [[ $variant != hoist-stats ]] || v=hoist
            [[ $variant != hoist-check ]] || v=hoist-check
            make -C mk -j8 -f ../tests/s13-setup.mk TARGET=card OUT="../$out" V="$v" \
                VFLAGS="$(cat "build/s13-setup/flags/$v")" "../$out/$v.exe" > "$final/build.log" 2>&1
            cp "$out/$v.exe" "$final/milkyway_nbody.mic" ;;
        ahead*|hoist*)
            # Same object tree as the matching release build; only the generator and the link differ.
            flags='-UNBODY_DF_AHEAD -DNBODY_DF_AHEAD=1'
            [[ $variant != hoist* ]] || flags="$flags -UNBODY_DF_HOIST -DNBODY_DF_HOIST=1"
            make -C mk -j8 -f ../tests/s13-setup.mk TARGET=card OUT="../$out" "${options[@]}" DFA_OUT="../$final" DFA_FLAGS="$flags" \
                "../$final/milkyway_nbody.mic" > "$final/build.log" 2>&1 ;;
        *)
            make -C mk -j8 TARGET=card OUT="../$out" "${options[@]}" program > "$final/build.log" 2>&1
            cp "$out/milkyway_nbody.mic" "$final/milkyway_nbody.mic" ;;
    esac
    test -s "$final/milkyway_nbody.mic"
    python C:/Users/xuzhi/Documents/gcc_knc/tools/knc_lint "$final/milkyway_nbody.mic" > "$final/knc-lint.txt" 2>&1
    echo 'PASS: knc_lint exit 0' >> "$final/knc-lint.txt"
    sha256sum "$final/milkyway_nbody.mic" | cut -d' ' -f1 > "$final/sha256.txt"
    echo "built card $variant $(cat "$final/sha256.txt")"
done
