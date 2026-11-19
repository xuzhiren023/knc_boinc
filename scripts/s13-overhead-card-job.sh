#!/bin/sh
# S13-16 card side. Executed by card_run (--benchmark: whole card, process mask = cores 0-59) inside a fresh
# booked directory. Usage: s13-overhead-card-job.sh MODE [science arguments]. stdout carries a tar of claude-*.log.
# MODE  t240   240 threads, release placement (libgomp KNC default, no OMP_PLACES/OMP_PROC_BIND)
#       t120   120 threads, one place per core (60 places), OMP_PROC_BIND=spread: 2 threads per core
#       t60     60 threads, same places, spread: 1 thread per core
#       pair   two concurrent 120-thread runs: A on cores 0-29, B on cores 30-59, spread: 4 threads per core
#       micro  libgomp micro-benchmark at 240/120/60 threads, wait policy default/active/passive, plus
#              120 threads packed on cores 0-29
set -eu
mode=$1
shift
science="$*"
root=$PWD
export OMP_DYNAMIC=FALSE LD_LIBRARY_PATH="$root"
hist="$root/OCS_data_2025_north_194.hist"

# Places for physical cores LO..HI from /proc/cpuinfo (core id), one place per core.
places() {
    awk -F: -v lo="$1" -v hi="$2" '
        /^processor/ {p = $2 + 0}
        /^core id/ {c = $2 + 0; if (c >= lo && c <= hi) {if (n[c]++) cpus[c] = cpus[c] "," p; else cpus[c] = p}}
        END {s = ""; for (c = lo; c <= hi; c++) {if (!(c in cpus)) exit 1; sep = ""; if (s != "") sep = ","; s = s sep "{" cpus[c] "}"}
             print s}' "${CPUINFO:-/proc/cpuinfo}"
}

# run NAME THREADS [VAR=VALUE ...]: one 40k-steps run in its own directory, log claude-NAME.log
run() (
    name=$1 threads=$2
    shift 2
    mkdir "$name"
    cd "$name"
    {
        echo "S13_16_RUN name=$name threads=$threads env=$* start=$(date +%s)"
        grep Cpus_allowed_list /proc/self/status || true
    } > "$root/claude-$name.log"
    env "$@" OMP_NUM_THREADS="$threads" OMP_DISPLAY_ENV=VERBOSE "$root/milkyway_nbody.mic" \
        -f "$root/params.lua" -h "$hist" --nthreads "$threads" \
        --ignore-checkpoint --checkpoint-interval=120 --snapshot-interval=5 $science \
        >> "$root/claude-$name.log" 2>&1 || status=$?
    echo "S13_16_END name=$name status=${status:-0} end=$(date +%s)" >> "$root/claude-$name.log"
    exit "${status:-0}"
)

all=$(places 0 59)
rc=0
case $mode in
    t240)
        run t240 240 || rc=$? ;;
    t120)
        run t120 120 OMP_PLACES="$all" OMP_PROC_BIND=spread OMP_DISPLAY_AFFINITY=TRUE || rc=$? ;;
    t60)
        run t60 60 OMP_PLACES="$all" OMP_PROC_BIND=spread OMP_DISPLAY_AFFINITY=TRUE || rc=$? ;;
    pair)
        lo=$(places 0 29)
        hi=$(places 30 59)
        echo "S13_16_PAIR start=$(date +%s)" > "$root/claude-pair.log"
        run pairA 120 OMP_PLACES="$lo" OMP_PROC_BIND=spread OMP_DISPLAY_AFFINITY=TRUE &
        a=$!
        run pairB 120 OMP_PLACES="$hi" OMP_PROC_BIND=spread OMP_DISPLAY_AFFINITY=TRUE &
        b=$!
        sa=0; sb=0
        wait "$a" || sa=$?
        wait "$b" || sb=$?
        echo "S13_16_PAIR end=$(date +%s) statusA=$sa statusB=$sb" >> "$root/claude-pair.log"
        [ "$sa$sb" = 00 ] || rc=1
        ;;
    micro)
        half=$(places 0 29)
        {
            echo "S13_16_MICRO start=$(date +%s)"
            for wait in default active passive; do
                for label in t240 t120 t60 h120; do
                    case $label in
                        t240) set -- OMP_NUM_THREADS=240 ;;
                        t120) set -- OMP_NUM_THREADS=120 OMP_PLACES="$all" OMP_PROC_BIND=spread ;;
                        t60) set -- OMP_NUM_THREADS=60 OMP_PLACES="$all" OMP_PROC_BIND=spread ;;
                        h120) set -- OMP_NUM_THREADS=120 OMP_PLACES="$half" OMP_PROC_BIND=spread ;;
                    esac
                    [ "$wait" = default ] || set -- "$@" OMP_WAIT_POLICY=$wait
                    [ "$wait" != default ] || set -- "$@" OMP_DISPLAY_AFFINITY=TRUE
                    echo "S13_16_MICRO_RUN label=$label wait=$wait"
                    env "$@" OMPBENCH_LABEL=$label OMP_DISPLAY_ENV=VERBOSE "$root/omp_overhead.mic" 2>&1 || rc=1
                done
            done
            echo "S13_16_MICRO end=$(date +%s) status=$rc"
        } > "$root/claude-micro.log" 2>&1
        ;;
    *)
        echo "unknown mode $mode" >&2; exit 2 ;;
esac
set -- claude-*.log
tar -cf - "$@"
exit "$rc"
