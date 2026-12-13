#!/usr/bin/env bash
# S13-18 item 1: a package against a reference package. The card program must be byte-identical after k1om
# --strip-debug (DWARF carries build paths) and every card runtime byte-identical.
#   bash tests/s13-18-identity.sh [PACKAGE [REFERENCE]]
# Defaults: this worktree's dist/milkyway_package against the main checkout's shipped dist/milkyway_package.
set -euo pipefail
cd "$(dirname "$0")/.."
shared=/c/Users/xuzhi/Documents/gcc_knc/.work/_shared
export PATH="$shared/toolchain/cygwin/bin:$PATH" MSYS2_ARG_CONV_EXCL='*'
objcopy=$shared/toolchain/cross/bin/k1om-mpss-linux-objcopy
package=$(cygpath -m "${1:-dist/milkyway_package}")
reference=$(cygpath -m "${2:-../../dist/milkyway_package}")
scratch=build/s13-18/identity
mkdir -p "$scratch"
status=0
"$objcopy" --strip-debug "$package/milkyway_nbody.mic" "$scratch/package.mic"
"$objcopy" --strip-debug "$reference/milkyway_nbody.mic" "$scratch/reference.mic"
if cmp -s "$scratch/package.mic" "$scratch/reference.mic"; then
    echo "PASS milkyway_nbody.mic identical after strip-debug ($(sha256sum < "$scratch/package.mic" | cut -c1-16))"
else
    status=1
    echo "FAIL milkyway_nbody.mic differs after strip-debug:"
    for section in .text .rodata .data; do
        for side in package reference; do
            "$objcopy" -O binary --only-section="$section" "$scratch/$side.mic" "$scratch/$side$section"
        done
        verdict=identical
        cmp -s "$scratch/package$section" "$scratch/reference$section" || verdict=differs
        echo "  $section $verdict: package $(wc -c < "$scratch/package$section") bytes, reference $(wc -c < "$scratch/reference$section") bytes"
    done
fi
for lib in "$reference"/*.so*; do
    name=$(basename "$lib")
    if cmp -s "$lib" "$package/$name"; then
        echo "PASS $name identical"
    else
        status=1
        echo "FAIL $name differs: package $(sha256sum < "$package/$name" | cut -c1-16), reference $(sha256sum < "$lib" | cut -c1-16)"
    fi
done
exit "$status"
