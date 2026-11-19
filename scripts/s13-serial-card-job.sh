#!/bin/sh
# S13-17 card side. Executed by card_run (--benchmark: whole card) in a fresh booked directory holding
# milkyway_nbody.mic, the runtime libraries, params.lua and the data histogram.
# Usage: s13-serial-card-job.sh NAME [science arguments]. One 40k-steps run at 240 threads with the
# release placement (libgomp KNC default: no OMP_PLACES, no OMP_PROC_BIND). stdout carries a tar of
# claude-NAME.log. Plain sh and no awk (the card runs BusyBox).
set -eu
name=$1
shift
root=$PWD
export OMP_DYNAMIC=FALSE LD_LIBRARY_PATH="$root"
mkdir "$name"
cd "$name"
echo "S13_17_RUN name=$name threads=240 start=$(date +%s)" > "$root/claude-$name.log"
status=0
OMP_NUM_THREADS=240 "$root/milkyway_nbody.mic" -f "$root/params.lua" -h "$root/OCS_data_2025_north_194.hist" \
    --nthreads 240 --ignore-checkpoint --checkpoint-interval=120 --snapshot-interval=5 "$@" \
    >> "$root/claude-$name.log" 2>&1 || status=$?
echo "S13_17_END name=$name status=$status end=$(date +%s)" >> "$root/claude-$name.log"
cd "$root"
tar -cf - "claude-$name.log"
exit "$status"
