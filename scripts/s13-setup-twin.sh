#!/usr/bin/env bash
# S13-07 probes: card and host builds, compiler reports, knc-twin runs. Light: single-threaded.
#   bash scripts/s13-setup-twin.sh            ordered sum (four forms) and the invariant-math call counts
#   bash scripts/s13-setup-twin.sh nodes      the linked node kernel on real blocks (needs the card build of
#                                             DF_AHEAD and build/s13-setup/twin/nodes/blocks.bin, see the ticket)
set -euo pipefail
cd "$(dirname "$0")/.."
shared=/c/Users/xuzhi/Documents/gcc_knc/.work/_shared
export PATH="$shared/toolchain/cygwin/bin:$PATH"
export PYTHONDONTWRITEBYTECODE=1
mkdir -p build/tmp build/s13-setup/probes build/s13-setup/twin
export TMPDIR="$PWD/build/tmp" TMP="$PWD/build/tmp" TEMP="$PWD/build/tmp"
knc="$shared/gcc-knc-16.2.0/bin/k1om-mpss-linux-gcc.exe"
objdump="$shared/toolchain/cross/bin/k1om-mpss-linux-objdump.exe"
p=build/s13-setup/probes
if [[ ${1:-} == nodes ]]; then
    mkdir -p build/s13-setup/twin/nodes
    "$objdump" -d build/s13-setup/card/ahead/milkyway_nbody.mic > build/s13-setup/twin/nodes/ahead.dis
    exec python scripts/s13-setup-twin-nodes.py
fi
flags=(-march=knc -ffp-contract=off -fno-math-errno)
for level in O2 O3; do
    "$knc" "-$level" "${flags[@]}" -fopt-info-vec-all="$p/ordered_sum.$level.vec" -S probes/s13_07_ordered_sum.c -o "$p/ordered_sum.$level.s"
    "$knc" "-$level" "${flags[@]}" -c probes/s13_07_ordered_sum.c -o "$p/ordered_sum.$level.o"
    "$objdump" -dr "$p/ordered_sum.$level.o" > "$p/ordered_sum.$level.dis"
done
"$knc" -O3 "${flags[@]}" -fdump-tree-vect-details="$p/ordered_sum.vect-details.txt" -S probes/s13_07_ordered_sum.c -o "$p/ordered_sum.vect.s"
"$knc" -O2 "${flags[@]}" -S probes/s13_07_invariant_math.c -o "$p/invariant.O2.s"
"$knc" -O2 "${flags[@]}" -c probes/s13_07_invariant_math.c -o "$p/invariant.O2.o"
"$objdump" -dr "$p/invariant.O2.o" > "$p/invariant.O2.dis"
"$knc" -O2 -march=knc -fopenmp -ffp-contract=off -c probes/s13_07_wave_schedule.c -o "$p/wave_schedule.knc.o"
gcc -O2 -ffp-contract=off -DS13_07_MAIN probes/s13_07_ordered_sum.c -o "$p/ordered_sum_host.exe"
gcc -O2 -ffp-contract=off -fno-math-errno -DS13_07_MAIN probes/s13_07_invariant_math.c -o "$p/invariant_host.exe" -lm
gcc -O2 -fopenmp -ffp-contract=off -DS13_07_MAIN probes/s13_07_wave_schedule.c -o "$p/wave_schedule_host.exe"
S13_07_DUMP="$p/ordered_sum_input.bin" "$p/ordered_sum_host.exe"
"$p/invariant_host.exe"
OMP_THREAD_LIMIT=300 "$p/wave_schedule_host.exe" > "$p/wave_schedule.txt"
cat "$p/wave_schedule.txt"
grep -h 'missed' "$p/ordered_sum.O2.vec" | sort -u
python scripts/s13-setup-twin.py
python scripts/s13-setup-twin.py invariant
