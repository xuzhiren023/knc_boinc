#!/usr/bin/env bash
# S13-07 x86 evidence. build VARIANT... | run VARIANT CASE [1|hash|0] | compare CASE VARIANT | table | reference
#   build-shipped ahead|hoist...: the shipped program (make program) with SETUP_HASH=1 for x86; run-shipped VARIANT CASE
# Host load: make -j8, OMP_NUM_THREADS=8, one job at a time.
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p build/tmp build/s13-setup
export TMPDIR="$PWD/build/tmp" TMP="$PWD/build/tmp" TEMP="$PWD/build/tmp"
drive=/c
[[ ! -d /cygdrive/c ]] || drive=/cygdrive/c
export PATH="$drive/Users/xuzhi/Documents/gcc_knc/.work/_shared/toolchain/cygwin/bin:$PATH"
export PYTHONDONTWRITEBYTECODE=1
python=${PYTHON:-python3}
mode=${1:?build, build-shipped, run, run-shipped, compare, table or reference}
shift
case $mode in
    build)
        "$python" scripts/s13-setup.py prepare
        unset GEN_PIPELINE GEN_PROFILE WALK_PROFILE WALK_PROOF DF_AHEAD DF_HOIST SETUP_HASH
        source config/release.env
        out=build/s13-setup/x86
        mkdir -p "$out"
        for variant in "$@"; do
            make -C mk -j8 -f ../tests/s13-setup.mk TARGET=x86 OUT="../$out" V="$variant" \
                VFLAGS="$(cat "build/s13-setup/flags/$variant")" s13-capture > "$out/build-$variant.log" 2>&1 ||
                { tail -30 "$out/build-$variant.log"; exit 1; }
            echo "built $variant"
        done ;;
    build-shipped)
        unset GEN_PIPELINE GEN_PROFILE WALK_PROFILE WALK_PROOF DF_AHEAD DF_HOIST SETUP_HASH
        source config/release.env
        for variant in "$@"; do
            case $variant in ahead) options=(DF_AHEAD=1) ;; hoist) options=(DF_AHEAD=1 DF_HOIST=1) ;; *) exit 2 ;; esac
            out=build/s13-setup/x86-shipped-$variant
            mkdir -p "$out"
            make -C mk -j8 TARGET=x86 OUT="../$out" "${options[@]}" SETUP_HASH=1 program > "$out/build.log" 2>&1 ||
                { tail -30 "$out/build.log"; exit 1; }
            echo "built shipped $variant $(sha256sum "$out/milkyway_nbody.exe" | cut -d' ' -f1)"
        done ;;
    run|run-shipped|compare|table|reference) "$python" scripts/s13-setup.py "$mode" "$@" ;;
    *) exit 2 ;;
esac
