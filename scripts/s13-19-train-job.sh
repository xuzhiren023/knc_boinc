#!/bin/sh
# S13-19 PGO training job, executed by card_run inside a fresh booked directory. stdout carries the tar.
# Runs the instrumented A program (PGO=generate) once on 40k-steps at 240 threads with the identity job's options;
# libgcov writes the counters under $PWD/gcda (pgo-path.env: GCOV_PREFIX_STRIP drops the host build path).
set -eu
export OMP_NUM_THREADS=240 OMP_DYNAMIC=FALSE LD_LIBRARY_PATH="$PWD"
root=$PWD
export GCOV_PREFIX="$root/gcda"
. ./pgo-path.env
for dir in $GCOV_DIRS; do mkdir -p "$GCOV_PREFIX/$dir"; done
mkdir run
cd run
echo "Training on 40k-steps" >&2
start=$(cut -d' ' -f1 /proc/uptime)
if ! "$root/milkyway_nbody.mic" -f "$root/40k-steps.lua" -h "$root/OCS_data_2025_north_194.hist" --nthreads 240 \
    --ignore-checkpoint --checkpoint-interval=120 --snapshot-interval=5 "$@" > "$root/claude-train.log" 2>&1; then
    cat "$root/claude-train.log" >&2
    exit 1
fi
echo "S13_19_WALL train $start $(cut -d' ' -f1 /proc/uptime)" >> "$root/claude-train.log"
cd "$root"
exec tar -cf - claude-train.log gcda
