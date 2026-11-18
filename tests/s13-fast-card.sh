#!/usr/bin/env bash
# Run the host and card scripts end to end with local stand-ins for transport and K1OM.
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p build/tmp
export RESULTS_DIR=$(mktemp -d build/tmp/s13-fast-jobs.XXXXXX)
export FIXTURE_ROOT="$PWD"
export PYTHON=fixture_python
cyg=/c/Users/xuzhi/Documents/gcc_knc/.work/_shared/toolchain/cygwin/bin
export FIXTURE_PYTHON="$cyg/python3.12"
cat > "$RESULTS_DIR/application" <<'APP'
#!/bin/sh
set -eu
input=${PWD##*/}
[ "$1" = -f ] && [ "$3" = -h ] && [ "$5 $6" = '--nthreads 240' ] || exit 2
cmp "$2" "$FIXTURE_ROOT/workunits/$input/params.lua"
cmp "$4" "$FIXTURE_ROOT/workunits/40k/OCS_data_2025_north_194.hist"
[ "$OMP_NUM_THREADS $OMP_DYNAMIC" = '240 FALSE' ]
case $input in
    40k|40k-steps) args='--seed 133385385 -np 14 -p 4.3299 1 0.122833 0.421507 2.68263 0.00869636 45.7938 15.7276 -214.591 108.515 182.023 348831 2.33257 2.38195' ;;
    *) args='--seed 65477096 -np 14 -p 4.90652 1 0.386382 0.20556 1.74668 0.0420765 46.125 15.623 -215.279 114.242 181.825 353270 1.21041 2.87629' ;;
esac
shift 9
[ "$*" = "$args" ]
case $input in
    117676|40k)
        [ "${0##*/}" = capture.mic ] && [ "$S8_GENERATION_ONLY" = 1 ] || exit 2
        count=40000
        [ "$input" != 117676 ] || count=110000
        dd if=/dev/zero of="$S8_INITIAL_BODIES" bs=56 count="$count" 2>/dev/null
        ;;
    *) [ "${0##*/}" = milkyway_nbody.mic ]
       cat "$FIXTURE_ROOT/workunits/$input/reference.txt" ;;
esac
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
            *.mic) cp "$RESULTS_DIR/application" "$remote/${2##*/}"
                   chmod +x "$remote/${2##*/}" ;;
            *.so.*) ;; # Runtime presence was checked above.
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
VARIANTS=fast bash scripts/card-s13-fast.sh
VARIANTS='release fast-timers' bash scripts/card-s13-fast.sh
"$FIXTURE_PYTHON" - "$RESULTS_DIR" <<'PY'
import json, sys
from pathlib import Path
root = Path(sys.argv[1])
for v in ('release', 'fast', 'fast-timers'):
    r = json.loads((root / v / 'receipt.json').read_text())
    assert r['job_id'] == 'fixture' and r['variant'] == v and r['validation_exit_code'] == 0
    prefix = 'gcc-knc-16.2.0' + ('' if v == 'release' else '-4')
    assert r['knc_prefix'].endswith('/' + prefix)
    assert r['knc_commit'].startswith('b2ce6a9eebf' if v == 'release' else '04233740366')
    assert 'milkyway_nbody.mic' in r['binary_sha256']
    assert r['initial_body_pair'] == ('pending' if v == 'fast' else 'identical')
assert 'pending' in (root / 'fast/validation.txt').read_text()
assert '6160000 identical bytes' in (root / 'release/validation.txt').read_text()
print('PASS three bookings with provenance, including selection across invocations')
PY
