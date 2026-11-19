#!/usr/bin/env bash
# S13-17 offline check of the lead's card script (pattern of tests/s13-overhead-card-fixture.sh). A fake
# card_run copies the staged files into a local run directory, replaces the card binary with a stub and runs
# the real card-side job script with sh. Positive: all four variants validate and the summary prints.
# Negative: one wrong likelihood stops the script. Needs the card binaries (build-s13-serial.sh card).
set -euo pipefail
cd "$(dirname "$0")/.."
fx=$PWD/build/s13-serial/fixture
rm -rf "$fx"; mkdir -p "$fx/stubs"
cat > "$fx/stubs/milkyway_nbody.mic" <<'EOF'
#!/bin/sh
# Synthetic 40k-steps log for the variant named by the run directory: reference tags (or a wrong one),
# phase timers, and for *-overhead a consistent accounting with serial labels (4 s = wall 10 - regions 6).
name=$(basename "$PWD")
tags=$(cat "$FIXTURE_REFERENCE")
[ -z "${FIXTURE_BAD:-}" ] || tags=$(echo "$tags" | sed 's/-7.040162107992475/-7.040162107992476/')
echo "$tags"
like=1.03; case $name in new-*) like=0.20;; esac
echo "PHASE get_likelihood $like 6"
echo "PHASE setup 370.0 1"
echo "PHASE whole_run 377.7 1"
echo "PHASE steps 0.000000000 128"
case $name in *-overhead) ;; *) exit 0;; esac
regions=1152; case $name in new-*) regions=1158;; esac
for scope in setup steps tail; do
    steps=0; [ $scope = steps ] && steps=128
    echo "OVERHEAD_SCOPE scope=$scope steps=$steps wall_s=10 regions=$regions nested=0 region_wall_s=6 fork_s=1 busy_s=2 wait_s=1 sched_s=0.5 endidle_s=1 join_s=0.5 fork_last_s=1.5 team_avg=240 barriers=4352 loops=1 chunks=1 singles=1 criticals=0"
done
echo "OVERHEAD_CLOCK ticks_per_s=1.1e9"
echo "OVERHEAD_SITE fn=0x400000 calls=$((regions * 2)) wall_s=12 fork_s=2 busy_s=4 wait_s=2 sched_s=1 endidle_s=2 join_s=1 team_avg=240"
echo "OVERHEAD_SERIAL label=walk_order calls=128 s=3.0"
echo "OVERHEAD_SERIAL label=after:0x400000 calls=128 s=1.0"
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
cp "$FIXTURE_DIR/stubs/milkyway_nbody.mic" "$run/milkyway_nbody.mic"
status=0
(cd "$run" && sh "./$(basename "$program")" "$@") || status=$?
echo "{\"fixture\": true, \"exit\": $status}" > "$receipt"
exit $status
EOF
chmod +x "$fx/fake-python.sh" "$fx/stubs/"*
export FIXTURE_DIR=$fx FIXTURE_REFERENCE=$PWD/workunits/40k-steps/reference.txt
RESULTS_DIR=$fx/good PYTHON=$fx/fake-python.sh bash scripts/card-s13-serial.sh > "$fx/good.txt" 2>&1 \
    || { cat "$fx/good.txt"; echo "FAIL positive fixture"; exit 1; }
for v in release-timers new-timers release-overhead new-overhead; do
    grep -q "^PASS $v: eight likelihoods exact" "$fx/good/$v/validation.txt" || { echo "FAIL $v"; exit 1; }
done
grep -q 'per real 40k task' "$fx/good.txt" || { echo "FAIL summary"; exit 1; }
if FIXTURE_BAD=1 RESULTS_DIR=$fx/bad VARIANTS=release-timers PYTHON=$fx/fake-python.sh \
    bash scripts/card-s13-serial.sh > "$fx/bad.txt" 2>&1; then
    echo "FAIL negative fixture: a wrong likelihood was accepted"; exit 1
fi
grep -q 'FAIL' "$fx/bad.txt" || { cat "$fx/bad.txt"; echo "FAIL negative fixture output"; exit 1; }
tail -3 "$fx/good.txt"
echo "PASS card script fixture: four variants validate, a wrong likelihood stops the script"
