#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p build/tmp
export TMPDIR="$PWD/build/tmp" TMP="$PWD/build/tmp" TEMP="$PWD/build/tmp"
export PATH="/c/Users/xuzhi/Documents/gcc_knc/.work/_shared/toolchain/cygwin/bin:$PATH"
export PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=8 OMP_DYNAMIC=FALSE
unset KNC_WRAPPER_FILES NBODY_WALK_FORCE_DUMP
source config/release.env

label=${1:-profile}
out="build/s12-potential/$label"
mkdir -p "$out"
make -C mk -j8 TARGET=x86 OUT=../build/s12-potential/x86-profile \
    PHASE_TIMERS=1 WALK_PROFILE=1 program > "$out/build.log" 2>&1
build/s12-potential/x86-profile/milkyway_nbody.exe \
    -f workunits/real-steps/params.lua -h workunits/real-steps/OCS_data_2025_north_194.hist \
    -z "$out/histogram.txt" -c "$out/checkpoint" \
    --seed 65477096 --nthreads 8 --print-histogram --ignore-checkpoint --checkpoint-interval=-1 \
    -np 14 -p 4.90652 1 0.386382 0.20556 1.74668 0.0420765 46.125 15.623 \
    -215.279 114.242 181.825 353270 1.21041 2.87629 \
    > "$out/stdout.txt" 2> "$out/stderr.txt"
python3.12 tests/test_s12_potential_profile.py "$out/stderr.txt" 2>&1 | tee "$out/share.txt"
