#!/bin/sh
# Executed by card_run inside a fresh booked directory. stdout carries the tar.
set -eu
variant=$1
shift
capture_option=
if [ "${1:-}" = --pgo-capture ]; then
    capture_option=--lua-debug-libraries
    shift
fi
export OMP_NUM_THREADS=240 OMP_DYNAMIC=FALSE LD_LIBRARY_PATH="$PWD"
root=$PWD
hist="$root/OCS_data_2025_north_194.hist"
run_case() (
    input=$1
    binary=$2
    shift 2
    mkdir "$input"
    cd "$input"
    echo "Running $variant/$input" >&2
    if ! "$root/$binary" -f "$root/$input.lua" -h "$hist" --nthreads 240 \
        --ignore-checkpoint --checkpoint-interval=120 --snapshot-interval=5 "$@" \
        > "$root/claude-$input.log" 2>&1; then
        cat "$root/claude-$input.log" >&2
        exit 1
    fi
)

run_117676_family() {
    run_case "$@" --seed 65477096 -np 14 -p 4.90652 1 0.386382 0.20556 1.74668 \
        0.0420765 46.125 15.623 -215.279 114.242 181.825 353270 1.21041 2.87629
}

run_117676_family core-small milkyway_nbody.mic
run_117676_family real-steps milkyway_nbody.mic
run_case 40k-steps milkyway_nbody.mic "$@"
if [ "$variant" != fast-timers ]; then
    export S8_GENERATION_ONLY=1 S8_INITIAL_BODIES="$root/claude-117676.bin"
    run_117676_family 117676 capture.mic ${capture_option:+"$capture_option"}
    export S8_INITIAL_BODIES="$root/claude-40k.bin"
    run_case 40k capture.mic ${capture_option:+"$capture_option"} "$@"
fi
set -- claude-*.log
if [ "$variant" != fast-timers ]; then
    suffix=
    [ -z "$capture_option" ] || suffix=.txt
    set -- "$@" "claude-117676.bin$suffix" "claude-40k.bin$suffix"
fi
exec tar -cf - "$@"
