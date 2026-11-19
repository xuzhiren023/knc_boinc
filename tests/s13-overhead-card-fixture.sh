#!/usr/bin/env bash
# S13-16 offline check of the lead's card script. A fake card_run copies the staged files into a local run
# directory, replaces the two card binaries with stubs and runs the real card-side job script against a
# 7120-shaped /proc/cpuinfo. Positive: all five variants validate. Negative: one wrong likelihood stops the script.
set -euo pipefail
cd "$(dirname "$0")/.."
fx=$PWD/build/s13-overhead/fixture
rm -rf "$fx"; mkdir -p "$fx/stubs"
awk 'BEGIN {for (p = 0; p < 244; p++) {c = (p == 0 || p > 240) ? 60 : int((p - 1) / 4);
            printf "processor\t: %d\ncore id\t\t: %d\n\n", p, c}}' > "$fx/cpuinfo"

cat > "$fx/stubs/milkyway_nbody.mic" <<'EOF'
#!/bin/sh
# Synthetic 40k-steps log: reference tags (or a wrong one) and a consistent accounting for 128 steps.
tags=$(cat "$FIXTURE_REFERENCE")
[ -z "${FIXTURE_BAD:-}" ] || tags=$(echo "$tags" | sed 's/-7.040162107992475/-7.040162107992476/')
echo "$tags"
t=$OMP_NUM_THREADS
for scope in setup steps tail; do
    steps=0; [ $scope = steps ] && steps=128
    echo "OVERHEAD_SCOPE scope=$scope steps=$steps wall_s=10 regions=1152 nested=0 region_wall_s=6 fork_s=1 busy_s=2 wait_s=1 sched_s=0.5 endidle_s=1 join_s=0.5 fork_last_s=1.5 team_avg=$t barriers=4352 loops=1 chunks=1 singles=1 criticals=0"
done
echo "OVERHEAD_CLOCK ticks_per_s=1.1e9"
echo "OVERHEAD_SITE fn=0x400000 calls=2304 wall_s=12 fork_s=2 busy_s=4 wait_s=2 sched_s=1 endidle_s=2 join_s=1 team_avg=$t"
echo "PHASE steps 0.000000000 128"
EOF
cat > "$fx/stubs/omp_overhead.mic" <<'EOF'
#!/bin/sh
for c in $(seq 1 19); do
    echo "OMPBENCH label=$OMPBENCH_LABEL threads=$OMP_NUM_THREADS wait=${OMP_WAIT_POLICY:-default} construct=c$c us=1.0 min=1 max=1 ops=1"
done
EOF
cat > "$fx/fake-python.sh" <<'EOF'
#!/usr/bin/env bash
# Stands in for "python tools/card_run ..."; any other python call passes through.
[[ ${1:-} == tools/card_run ]] || exec python "$@"
shift
files=(); receipt=
while [[ $1 == --* ]]; do
    case $1 in
        --benchmark) shift ;;
        --file) files+=("$2"); shift 2 ;;
        --receipt) receipt=$2; shift 2 ;;
        *) shift 2 ;;
    esac
done
program=$1; shift
run=$(mktemp -d "$FIXTURE_DIR/run.XXXX")
for f in "${files[@]}" "$program"; do cp "$f" "$run/"; done
for stub in milkyway_nbody.mic omp_overhead.mic; do
    [[ ! -f $run/$stub ]] || cp "$FIXTURE_DIR/stubs/$stub" "$run/$stub"
done
status=0
(cd "$run" && CPUINFO="$FIXTURE_DIR/cpuinfo" sh "./$(basename "$program")" "$@") || status=$?
echo "{\"fixture\": true, \"exit\": $status}" > "$receipt"
exit $status
EOF
chmod +x "$fx/fake-python.sh" "$fx/stubs/"*
export FIXTURE_DIR=$fx FIXTURE_REFERENCE=$PWD/workunits/40k-steps/reference.txt
RESULTS_DIR=$fx/good PYTHON=$fx/fake-python.sh bash scripts/card-s13-overhead.sh > "$fx/good.txt" 2>&1 \
    || { cat "$fx/good.txt"; echo "FAIL positive fixture"; exit 1; }
test "$(grep -c '^PASS' "$fx/good.txt")" = 6 || { cat "$fx/good.txt"; echo "FAIL expected 6 PASS lines"; exit 1; }
grep -q 'OMP_PLACES={1,2,3,4},{5,6,7,8}' "$fx/good/t120/claude-t120.log" || { echo 'FAIL t120 places'; exit 1; }
grep -q 'OMP_PLACES={121,122,123,124}' "$fx/good/pair/claude-pairB.log" || { echo 'FAIL pairB places'; exit 1; }
if FIXTURE_BAD=1 RESULTS_DIR=$fx/bad VARIANTS=t240 PYTHON=$fx/fake-python.sh bash scripts/card-s13-overhead.sh \
    > "$fx/bad.txt" 2>&1; then
    cat "$fx/bad.txt"; echo "FAIL negative fixture passed"; exit 1
fi
grep -q 'likelihoods differ' "$fx/bad.txt" || { cat "$fx/bad.txt"; echo "FAIL negative reason"; exit 1; }
echo "PASS card script fixture: five variants validate, places as designed, a wrong likelihood stops the script"
