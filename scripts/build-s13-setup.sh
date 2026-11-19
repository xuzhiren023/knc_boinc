#!/usr/bin/env bash
# S13-07 card binaries. VARIANTS selects.
# Round 1 (release toolchain of 2026-11-18 morning: gcc-knc-16.2.0 at -O2, pinned here so the hashes reproduce):
#   release, ahead, hoist                        timing binaries, no instrumentation (hoist = DF_AHEAD=1 DF_HOIST=1)
#   release-timers, ahead-timers, hoist-timers   + PHASE_TIMERS=1 (prints PHASE setup)
#   release-stats, ahead-stats, hoist-stats      generation-only diagnostic generators: body hash, wave counters, wave timers
#   hoist-check                                  generation-only: every node block through both kernels, all bits compared
# Round 2 (config/release.env as is: KNC_ROOT gcc-knc-16.2.0-4, OPTFLAGS -O3, tree 5, packet walk; `make program`):
#   release-fast, ahead-fast, hoist-fast         + PHASE_TIMERS=1
#   ahead-fast-check, hoist-fast-check           + SETUP_HASH=1 (Instrumentation: body and dSFMT state hashes after
#                                                star setup), otherwise the shipped DF_AHEAD [+ DF_HOIST] program
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p build/tmp
export TMPDIR="$PWD/build/tmp" TMP="$PWD/build/tmp" TEMP="$PWD/build/tmp"
shared=/c/Users/xuzhi/Documents/gcc_knc/.work/_shared
export PATH="$shared/toolchain/cygwin/bin:$PATH"
export PYTHONDONTWRITEBYTECODE=1
unset WALK_ORDER WALK_HUGEPAGES WALK_MEMORY_PROOF WALK_HOT WALK_PREFETCH WALK_SCHEDULE
unset GEN_PIPELINE GEN_PROFILE WALK_PROFILE WALK_PROOF DF_AHEAD DF_HOIST SETUP_HASH
source config/release.env
fast_root=$KNC_ROOT fast_opt=$OPTFLAGS
# Git Bash rewrites /cygdrive paths in the environment of native programs; hand make a C:/ path (as build-s13-fast.sh).
export KNC_ROOT="C:/${fast_root#/cygdrive/c/}"
[[ $fast_root == */gcc-knc-16.2.0-4 && $fast_opt == -O3 ]] || { echo "config/release.env: expected gcc-knc-16.2.0-4 at -O3" >&2; exit 1; }
# Restricted syslimits.h on some installations (S13-14); a no-op where the prefix header is readable.
source scripts/s13-prefix-headers.sh build/s13-setup
fast_include=${C_INCLUDE_PATH:-}
unset C_INCLUDE_PATH CPLUS_INCLUDE_PATH
old=(KNC_ROOT=C:/Users/xuzhi/Documents/gcc_knc/.work/_shared/gcc-knc-16.2.0 OPTFLAGS=-O2)
python3 scripts/s13-setup.py prepare
for variant in ${VARIANTS:-release-fast hoist-fast hoist-fast-check ahead-fast ahead-fast-check}; do
    options=()
    case $variant in
        release|ahead|hoist) tree=plain ;;
        release-timers|ahead-timers|hoist-timers) tree=timers; options+=(PHASE_TIMERS=1) ;;
        release-stats|ahead-stats|hoist-stats|hoist-check) tree=plain ;;
        *-fast|*-fast-check) tree=fast ;;
        *) exit 2 ;;
    esac
    out="build/s13-setup/card-$tree"
    final="build/s13-setup/card/$variant"
    mkdir -p "$out" "$final"
    case $variant in
        *-fast|*-fast-check)
            case $variant in
                release-fast) options+=(PHASE_TIMERS=1) ;;
                ahead-fast) options+=(DF_AHEAD=1 PHASE_TIMERS=1) ;;
                hoist-fast) options+=(DF_AHEAD=1 DF_HOIST=1 PHASE_TIMERS=1) ;;
                ahead-fast-check) options+=(DF_AHEAD=1 SETUP_HASH=1) ;;
                hoist-fast-check) options+=(DF_AHEAD=1 DF_HOIST=1 SETUP_HASH=1) ;;
                *) exit 2 ;;
            esac
            # One complete object tree per variant: the options are compile flags of every object.
            out="build/s13-setup/card-fast/$variant"
            mkdir -p "$out"
            C_INCLUDE_PATH=$fast_include CPLUS_INCLUDE_PATH=$fast_include \
                make -C mk -j8 TARGET=card OUT="../$out" "${options[@]}" program > "$final/build.log" 2>&1 ||
                { tail -20 "$final/build.log" >&2; exit 1; }
            cp "$out/milkyway_nbody.mic" "$final/milkyway_nbody.mic"
            # Installed S13-13 compiler revision (as scripts/build-s13-fast.sh on main).
            echo "e3b185b2796b6a1d83af565a052d33f127ce0fb6556abf7a832bd37af5c9e4d8  $KNC_ROOT/libexec/gcc/k1om-mpss-linux/16.2.0/cc1.exe" | sha256sum -c - > /dev/null
            printf '%s\n' "$fast_root $fast_opt" 04233740366fca4e1890252e0cc6cbb1782c19ba "${options[*]}" > "$final/compiler.txt" ;;
        *-stats|hoist-check)
            v=batch; [[ $variant != ahead-stats ]] || v=ahead; [[ $variant != hoist-stats ]] || v=hoist
            [[ $variant != hoist-check ]] || v=hoist-check
            make -C mk -j8 -f ../tests/s13-setup.mk TARGET=card OUT="../$out" "${old[@]}" V="$v" \
                VFLAGS="$(cat "build/s13-setup/flags/$v")" "../$out/$v.exe" > "$final/build.log" 2>&1
            cp "$out/$v.exe" "$final/milkyway_nbody.mic" ;;
        ahead*|hoist*)
            # Same object tree as the matching release build; only the generator and the link differ.
            flags='-UNBODY_DF_AHEAD -DNBODY_DF_AHEAD=1'
            [[ $variant != hoist* ]] || flags="$flags -UNBODY_DF_HOIST -DNBODY_DF_HOIST=1"
            make -C mk -j8 -f ../tests/s13-setup.mk TARGET=card OUT="../$out" "${old[@]}" "${options[@]}" DFA_OUT="../$final" DFA_FLAGS="$flags" \
                "../$final/milkyway_nbody.mic" > "$final/build.log" 2>&1 ;;
        *)
            make -C mk -j8 TARGET=card OUT="../$out" "${old[@]}" "${options[@]}" program > "$final/build.log" 2>&1
            cp "$out/milkyway_nbody.mic" "$final/milkyway_nbody.mic" ;;
    esac
    test -s "$final/milkyway_nbody.mic"
    python C:/Users/xuzhi/Documents/gcc_knc/tools/knc_lint "$final/milkyway_nbody.mic" > "$final/knc-lint.txt" 2>&1
    echo 'PASS: knc_lint exit 0' >> "$final/knc-lint.txt"
    sha256sum "$final/milkyway_nbody.mic" | cut -d' ' -f1 > "$final/sha256.txt"
    echo "built card $variant $(cat "$final/sha256.txt")"
done
