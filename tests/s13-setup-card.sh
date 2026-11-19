#!/usr/bin/env bash
# S13-07 round 2: run scripts/card-s13-setup.sh end to end with local stand-ins for card_run and the card program.
# Checks staging (files, arguments, environment), one booking per variant, tar return and validation.
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p build/tmp
export RUN_ROOT=$(mktemp -d build/tmp/s13-setup-jobs.XXXXXX)
export FIXTURE_ROOT="$PWD" PYTHON=fixture_python
cyg=/c/Users/xuzhi/Documents/gcc_knc/.work/_shared/toolchain/cygwin/bin
export FIXTURE_PYTHON="$cyg/python3.12"
cat > "$RUN_ROOT/application" <<'APP'
#!/bin/sh
set -eu
input=${PWD##*/}
[ "$1" = -f ] && [ "$2" = "../$input.lua" -o "$2" = "$(cd .. && pwd)/$input.lua" ] && [ "$3" = -h ] || exit 2
cmp "$2" "$FIXTURE_ROOT/workunits/$input/params.lua"
cmp "$4" "$FIXTURE_ROOT/workunits/40k/OCS_data_2025_north_194.hist"
[ "$5 $6 $OMP_NUM_THREADS $OMP_DYNAMIC" = '--nthreads 240 240 FALSE' ]
case $input in
    40k-steps) args='--seed 133385385 -np 14 -p 4.3299 1 0.122833 0.421507 2.68263 0.00869636 45.7938 15.7276 -214.591 108.515 182.023 348831 2.33257 2.38195' ;;
    *) args='--seed 65477096 -np 14 -p 4.90652 1 0.386382 0.20556 1.74668 0.0420765 46.125 15.623 -215.279 114.242 181.825 353270 1.21041 2.87629' ;;
esac
shift 9
[ "$*" = "$args" ]
if [ "${S8_GENERATION_ONLY:-}" = 1 ]; then
    case $input in 40k-steps|117676) ;; *) exit 2 ;; esac
    "$FIXTURE_PYTHON" -c 'import json,sys; r=json.load(open(sys.argv[1]))[sys.argv[2]]; print("SETUP_HASH bodies=%d body=%s rng=%s" % (r["bodies"], r["body_hash"], r.get("rng_hash", "0000000000000000")))' \
        "$FIXTURE_ROOT/tests/references/s13-setup.json" "$input"
else
    cat "$FIXTURE_ROOT/workunits/$input/reference.txt"
    echo 'PHASE setup 60.000000000 1'
    echo 'PHASE whole_run 70.000000000 1'
fi
APP
fixture_python() {
    if [[ $1 != tools/card_run ]]; then "$FIXTURE_PYTHON" "$@"; return; fi
    shift
    [[ $1 == --benchmark && $2 == --threads && $3 == 240 ]] || return 1
    while [[ $1 != --receipt ]]; do shift; done
    local receipt=$2
    local remote="${receipt%/*}/staged"
    mkdir "$remote"
    shift 2
    while [[ $1 == --file ]]; do
        test -s "$2" || return 1
        case "${2##*/}" in
            *.mic) cp "$RUN_ROOT/application" "$remote/${2##*/}"; chmod +x "$remote/${2##*/}" ;;
            *.so.*) ;;
            *) cp "$2" "$remote/" ;;
        esac
        shift 2
    done
    local script="$PWD/$1"
    shift
    (cd "$remote" && sh "$script" "$@") || return 1
    echo '{"job_id":"fixture","exit_code":0}' | tee "$receipt"
}
export -f fixture_python
export FIXTURE_PYTHON RUN_ROOT
VARIANTS='release-fast hoist-fast-check' bash scripts/card-s13-setup.sh
VARIANTS='hoist-fast' bash scripts/card-s13-setup.sh
for v in release-fast hoist-fast hoist-fast-check; do
    test "$(cat "$RUN_ROOT/$v/binary.sha256")" = "$(cat "build/s13-setup/card/$v/sha256.txt")"
    grep -q '^PASS' "$RUN_ROOT/$v/validation.txt"
done
grep -q 'claude-117676.log: 110000 bodies' "$RUN_ROOT/hoist-fast-check/validation.txt"
grep -q 'claude-40k-steps.log: eight likelihoods' "$RUN_ROOT/hoist-fast/validation.txt"
# A wrong hash must fail the job's validation.
sed -i 's/^SETUP_HASH bodies=110000 body=[0-9a-f]*/SETUP_HASH bodies=110000 body=0000000000000000/' "$RUN_ROOT/hoist-fast-check/claude-117676.log"
if "$FIXTURE_PYTHON" scripts/s13-setup-card.py --job "$RUN_ROOT/hoist-fast-check" hoist-fast-check > /dev/null 2>&1; then
    echo 'FAIL a wrong body hash passed'; exit 1
fi
echo "PASS three bookings staged and validated with stand-ins ($RUN_ROOT)"
