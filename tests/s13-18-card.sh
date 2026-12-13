#!/usr/bin/env bash
# S13-18: run scripts/card-s13-18.sh end to end on the staged builds with local stand-ins for card_run and K1OM
# (the stand-in program prints the frozen likelihoods; the capture stand-in writes zero bodies).
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p build/tmp
export RESULTS_DIR=$(mktemp -d build/tmp/s13-18-jobs.XXXXXX)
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
    if [[ $1 == scripts/s13-18-compare.py ]]; then
        # Zero-filled stand-in bodies replace the frozen card hashes; everything else is the real gate.
        shift
        "$FIXTURE_PYTHON" - "$@" <<'PY'
import hashlib, runpy, sys
sys.argv[0] = 'scripts/s13-18-compare.py'
gate = runpy.run_path(sys.argv[0], run_name='fixture')
for case, (count, _) in list(gate['BODIES'].items()):
    gate['BODIES'][case] = (count, hashlib.sha256(bytes(56 * count)).hexdigest())
sys.argv[1:] = sys.argv[1:]
exec(compile(open(sys.argv[0]).read().split("if __name__ == '__main__':")[1].replace('\n    ', '\n'),
             sys.argv[0], 'exec'), gate)
PY
        return
    fi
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
# A staged candidate from another prefix is refused before any booking.
if PREFIX=C:/Users/xuzhi/Documents/gcc_knc/.work/_shared/gcc-knc-16.2.0-6 VARIANTS=candidate \
        bash scripts/card-s13-18.sh > "$RESULTS_DIR/refused.txt" 2>&1; then
    echo 'FAIL accepted a candidate staged from another PREFIX'; exit 1
fi
grep -F 'rebuild with PREFIX=' "$RESULTS_DIR/refused.txt"
[[ ! -e $RESULTS_DIR/candidate ]]
# Round 2: a candidate staged from an older install at the same PREFIX path (compiler.txt names this prefix but
# another cc1) is refused before any booking.
old=$RESULTS_DIR/old-stage
mkdir -p "$old"
cp -r build/s13-18/card/candidate "$old/candidate"
sed -i 's/^sha256=[0-9a-f]* \(libexec\/.*\/cc1.exe\)$/sha256=0000000000000000000000000000000000000000000000000000000000000000 \1/' "$old/candidate/compiler.txt"
grep -q '^sha256=0\{64\} libexec' "$old/candidate/compiler.txt"
(cd "$old/candidate" && sha256sum milkyway_nbody.mic capture.mic *.so* compiler.txt > binaries.sha256)
if STAGE_DIR=$old VARIANTS=candidate bash scripts/card-s13-18.sh > "$RESULTS_DIR/old.txt" 2>&1; then
    echo 'FAIL accepted a candidate staged from an older install at PREFIX'; exit 1
fi
grep -F 'as installed now' "$RESULTS_DIR/old.txt"
[[ ! -e $RESULTS_DIR/candidate ]]
VARIANTS=candidate bash scripts/card-s13-18.sh
VARIANTS=release bash scripts/card-s13-18.sh
"$FIXTURE_PYTHON" - "$RESULTS_DIR" <<'PY'
import json, sys
from pathlib import Path
root = Path(sys.argv[1])
for v, commit in (('candidate', 'ce1f78844d1'), ('release', 'unknown')):
    r = json.loads((root / v / 'receipt.json').read_text())
    assert r['job_id'] == 'fixture' and r['variant'] == v and r['validation_exit_code'] == 0, r
    assert r['knc_commit'].startswith(commit), r['knc_commit']
    assert r['knc_prefix'].endswith('gcc-knc-16.2.0' + ('-ce1f78844d1' if v == 'candidate' else '-4')), r['knc_prefix']
    assert v == 'release' or r['knc_version'].startswith('knc ce1f78844d1'), r['knc_version']
    assert {'milkyway_nbody.mic', 'capture.mic', 'libgomp.so.1'} <= set(r['binary_sha256'])
    if v == 'candidate':  # the release stage predates the round-2 identity lines (release builds are pin-blocked)
        assert {'cc1.exe', 'cc1plus.exe', 'as', 'ld', 'libknc_vmath.a', 'libgomp.so.1'} <= set(r['knc_identity']), r
    assert r['initial_body_pair'] == ('pending' if v == 'candidate' else 'identical')
assert '6160000 identical bytes' in (root / 'release/validation.txt').read_text()
print('PASS refused foreign PREFIX; two bookings with prefix, VERSION and commit; release/candidate pairing')
PY
