#!/usr/bin/env bash
# S13-16 host acceptance. (1) STEP_OVERHEAD x86 build on core-small, 8 threads: eight tags unchanged and a
# consistent OpenMP accounting for all 32 steps. (2) Default build unchanged: the patched nbody_plain.c
# compiles to the same card code with and without the S13-16 patch when STEP_OVERHEAD is off.
set -euo pipefail
cd "$(dirname "$0")/.."
# (1) Instrumented x86 run. Build first, with Git Bash (Cygwin bash cannot read /c/ paths).
bash scripts/build-s13-overhead.sh x86
shared=/c/Users/xuzhi/Documents/gcc_knc/.work/_shared
export PATH="$shared/toolchain/cygwin/bin:$PATH" PYTHONDONTWRITEBYTECODE=1
export TMPDIR="$PWD/build/tmp" TMP="$PWD/build/tmp" TEMP="$PWD/build/tmp"
run=runs/s13-overhead/x86/core-small
rm -rf "$run"; mkdir -p "$run"
(cd "$run" && OMP_NUM_THREADS=8 OMP_DYNAMIC=FALSE ../../../../build/s13-overhead/x86/milkyway_nbody.exe \
    -f ../../../../workunits/core-small/params.lua -h ../../../../workunits/core-small/OCS_data_2025_north_194.hist \
    --nthreads 8 --ignore-checkpoint --checkpoint-interval=-1 \
    --seed 65477096 -np 14 -p 4.90652 1 0.386382 0.20556 1.74668 0.0420765 46.125 15.623 -215.279 114.242 \
    181.825 353270 1.21041 2.87629 > stderr.txt 2>&1)
python tests/check_s13_overhead.py "$run/stderr.txt" --reference workunits/core-small/reference.txt \
    --steps 32 --threads 8

# (2) Default (STEP_OVERHEAD unset) card object for nbody_plain.c, with and without the patch.
src=third_party/milkywayathome_client_196
id=build/s13-overhead/identity
rm -rf "$id"; mkdir -p "$id/pre/nbody/src"
cp "$src/nbody/src/nbody_plain.c" "$id/pre/nbody/src/"
patch -s -R -p1 -d "$id/pre" < patches/zzzzzzzzzzzzzz-nbody-step-overhead.patch
source config/release.env
cc=$shared/gcc-knc-16.2.0-4/bin/k1om-mpss-linux-gcc
flags=$(make -s -C mk TARGET=card KNC_ROOT=C:/Users/xuzhi/Documents/gcc_knc/.work/_shared/gcc-knc-16.2.0-4 \
    -f Makefile -f ../tests/s13-overhead-flags.mk print-flags)
objdump=$shared/toolchain/cross/bin/k1om-mpss-linux-objdump
for side in pre post; do
    file=$id/pre/nbody/src/nbody_plain.c
    [[ $side == pre ]] || file=$src/nbody/src/nbody_plain.c
    (cd mk && eval "\"$cc\" $flags -g0 -c ../$file -o ../$id/$side.o")
    "$objdump" -d --no-show-raw-insn "$id/$side.o" | tail -n +3 > "$id/$side.dis"
done
cmp "$id/pre.dis" "$id/post.dis"
echo "PASS default build: nbody_plain.c card code identical with and without the S13-16 patch"
