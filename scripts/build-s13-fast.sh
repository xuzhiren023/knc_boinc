#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p build/tmp build/s13/exactness
export TMPDIR="$PWD/build/tmp" TMP="$PWD/build/tmp" TEMP="$PWD/build/tmp"
drive=/c
[[ ! -d /cygdrive/c ]] || drive=/cygdrive/c
shared=$drive/Users/xuzhi/Documents/gcc_knc/.work/_shared
export PATH="$shared/toolchain/cygwin/bin:$PATH" PYTHONDONTWRITEBYTECODE=1
source config/release.env
unset WALK_PROFILE WALK_PROOF WALK_PREFETCH WALK_HOT WALK_SCHEDULE WALK_ORDER
unset WALK_HUGEPAGES WALK_MEMORY_PROOF GEN_PIPELINE GEN_PROFILE DFS_TREE
base=build/s13-fast
source scripts/s13-prefix-headers.sh "$base"
python3.12 scripts/s13-exactness.py prepare
for variant in ${VARIANTS:-release fast fast-timers}; do
    prefix=$shared/gcc-knc-16.2.0
    options=()
    goals=(program)
    binaries=(milkyway_nbody.mic)
    case $variant in
        fast|fast-timers) prefix+=-4; options+=(OPTFLAGS=-O3 TREE_VARIANT=5) ;;
        release) ;;
        *) echo "unknown variant $variant" >&2; exit 2 ;;
    esac
    if [[ $variant == fast-timers ]]; then
        options+=(PHASE_TIMERS=1)
    else
        goals+=(capture)
        binaries+=(capture.mic)
    fi
    win_prefix="C:/${prefix#"$drive"/}"
    out="$base/$variant"
    mkdir -p "$out"
    make -C mk -j8 -f ../tests/s13-exactness.mk TARGET=card KNC_ROOT="$win_prefix" \
        OUT="../$out" "${options[@]}" "${goals[@]}" > "$out/build.log" 2>&1 || {
        tail -15 "$out/build.log" >&2; exit 1;
    }
    # Installed M4 and S13-13 compiler revisions. Verify the installed cc1 below.
    commit=b2ce6a9eebffcb5c23512c2cec4ba3d8b9e2f046
    [[ $variant == release ]] || commit=04233740366fca4e1890252e0cc6cbb1782c19ba
    cc1_hash=a0f7bf3671abff811b7b52114c2717b2db5c38c2690c3bd3a88e1d64ebe20cc5
    [[ $variant == release ]] || cc1_hash=e3b185b2796b6a1d83af565a052d33f127ce0fb6556abf7a832bd37af5c9e4d8
    echo "$cc1_hash  $win_prefix/libexec/gcc/k1om-mpss-linux/16.2.0/cc1.exe" | sha256sum -c -
    for binary in "${binaries[@]}"; do
        MSYS2_ARG_CONV_EXCL='*' python3.12 /cygdrive/c/Users/xuzhi/Documents/gcc_knc/tools/knc_lint \
            "$out/$binary" > "$out/$binary.lint" 2>&1 || { cat "$out/$binary.lint" >&2; exit 1; }
        echo "PASS $variant/$binary" | tee -a "$out/$binary.lint"
    done
    (cd "$out" && sha256sum "${binaries[@]}" > binaries.sha256)
    printf '%s\n' "$win_prefix" "$commit" > "$out/compiler.txt"
done
mkdir -p "$base/runtime"
for lib in libgomp.so.1 libstdc++.so.6 libgcc_s.so.1; do
    cp -L "$shared/gcc-knc-16.2.0/k1om-mpss-linux/lib64/$lib" "$base/runtime/$lib"
done
