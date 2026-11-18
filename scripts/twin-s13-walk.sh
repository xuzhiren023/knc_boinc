#!/usr/bin/env bash
# After the host captures and card builds, run the matched core comparisons.
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p build/tmp build/s13-walk/twin
export TMPDIR="$PWD/build/tmp" TMP="$PWD/build/tmp" TEMP="$PWD/build/tmp"
export PYTHONDONTWRITEBYTECODE=1
shared=/c/Users/xuzhi/Documents/gcc_knc/.work/_shared
export PATH="$shared/toolchain/cygwin/bin:$PATH"
cc="$shared/gcc-knc-16.2.0/bin/k1om-mpss-linux-gcc"
out=build/s13-walk
for target in x86 card; do
    compiler="$cc"
    if [[ $target == x86 ]]; then compiler="$shared/toolchain/cygwin/bin/gcc"; fi
    # Reuse release's include paths and structure-layout defines verbatim.
    read -r -a includes < "$out/$target-release/.build-options"
    (cd mk && "$compiler" "${includes[@]}" -O2 -S ../probes/s10_walk_layout.c -o "../$out/layout-$target.s")
done
: > "$out/repro-missed.txt"
"$cc" -O2 -march=knc -fno-math-errno -ffp-contract=off -fno-strict-aliasing \
    -fopt-info-vec-missed="$out/repro-missed.txt" -c probes/s10_walk_scalar.c -o "$out/repro.o"
"$shared/toolchain/cross/bin/k1om-mpss-linux-objdump" -dr "$out/repro.o" > "$out/repro.dis"
python3.12 scripts/twin-s13-walk.py "$@"
