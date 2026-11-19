#!/bin/sh
# S13-07 round 2. Executed by card_run inside a fresh booked directory; stdout carries a tar of the logs.
#   *-fast         core-small, real-steps and 40k-steps, whole runs (PHASE timers; eight likelihoods each)
#   *-fast-check   40k-steps and the full 117676, generation only (SETUP_HASH line after star setup)
# Usage: s13-setup-card-job.sh VARIANT [40k-steps science arguments]
set -eu
variant=$1
shift
export OMP_NUM_THREADS=240 OMP_DYNAMIC=FALSE LD_LIBRARY_PATH="$PWD"
root=$PWD
hist="$root/OCS_data_2025_north_194.hist"
run_case() (
    input=$1
    shift
    mkdir "$input"
    cd "$input"
    echo "Running $variant/$input" >&2
    start=$(date +%s 2>/dev/null || echo 0)
    if ! "$root/milkyway_nbody.mic" -f "$root/$input.lua" -h "$hist" --nthreads 240 \
        --ignore-checkpoint --checkpoint-interval=120 --snapshot-interval=5 "$@" \
        > "$root/claude-$input.log" 2>&1; then
        cat "$root/claude-$input.log" >&2
        exit 1
    fi
    echo "S13_JOB_WALL $input $(( $(date +%s 2>/dev/null || echo 0) - start ))" >> "$root/claude-$input.log"
)
run_117676_family() {
    input=$1
    shift
    run_case "$input" "$@" --seed 65477096 -np 14 -p 4.90652 1 0.386382 0.20556 1.74668 \
        0.0420765 46.125 15.623 -215.279 114.242 181.825 353270 1.21041 2.87629
}
case $variant in
    *-fast-check)
        export S8_GENERATION_ONLY=1
        run_case 40k-steps "$@"
        run_117676_family 117676
        set -- claude-40k-steps.log claude-117676.log ;;
    *-fast)
        run_117676_family core-small
        run_117676_family real-steps
        run_case 40k-steps "$@"
        set -- claude-core-small.log claude-real-steps.log claude-40k-steps.log ;;
    *) echo "unknown variant $variant" >&2; exit 2 ;;
esac
exec tar -cf - "$@"
