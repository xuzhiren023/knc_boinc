#!/bin/sh
# S13-19 timing job, executed by card_run inside a fresh booked directory. stdout carries the tar.
#   s13-19-timing-job.sh ORDER SCIENCE_ARGS...   ORDER e.g. ABBAABBA: A runs a.mic, B runs b.mic.
# Each run is 40k-steps at 240 threads with the identity job's options plus the stock --timing option, which
# prints the step phase (<run_time>, nbRunSystem) without changing any computation. Wall time comes from
# /proc/uptime (centiseconds) around the process; setup is wall minus run_time.
set -eu
order=$1
shift
export OMP_NUM_THREADS=240 OMP_DYNAMIC=FALSE LD_LIBRARY_PATH="$PWD"
root=$PWD
n=0
for arm in $(echo "$order" | sed 's/./& /g'); do
    n=$((n + 1))
    case $arm in A) binary=a.mic ;; B) binary=b.mic ;; *) echo "bad arm $arm" >&2; exit 2 ;; esac
    log="$root/claude-timing-$n-$arm.log"
    mkdir "run-$n"
    cd "run-$n"
    echo "Timing run $n ($arm)" >&2
    start=$(cut -d' ' -f1 /proc/uptime)
    if ! "$root/$binary" -f "$root/40k-steps.lua" -h "$root/OCS_data_2025_north_194.hist" --nthreads 240 \
        --ignore-checkpoint --checkpoint-interval=120 --snapshot-interval=5 --timing "$@" > "$log" 2>&1; then
        cat "$log" >&2
        exit 1
    fi
    echo "S13_19_WALL $arm $start $(cut -d' ' -f1 /proc/uptime)" >> "$log"
    cd "$root"
done
exec tar -cf - claude-timing-*.log
