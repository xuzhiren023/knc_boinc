#!/usr/bin/env bash
# Exercise the real likelihood gate and receipt writer with a local runner fixture.
set -euo pipefail
cd "$(dirname "$0")/.."
export PATH="/c/Users/xuzhi/Documents/gcc_knc/.work/_shared/toolchain/cygwin/bin:$PATH"
mkdir -p build/tmp
export RESULTS_DIR
RESULTS_DIR=$(mktemp -d build/tmp/o3-receipts.XXXXXX)
python() {
    if [[ $1 != tools/card_run ]]; then command python3.12 "$@"; return; fi
    shift
    [[ $1 == --benchmark ]] || return 1
    while [[ $1 != --receipt ]]; do shift; done
    echo '{"job_id":"fixture"}' > "$2"
    if [[ $2 == */O3-new/receipt.json ]]; then
        sed 's@<search_likelihood>[^<]*@<search_likelihood>0@' workunits/40k-steps/reference.txt
    else
        cat workunits/40k-steps/reference.txt
    fi
}
export -f python
if VARIANTS='O2-new-timers O3-new O2-new' "$BASH" scripts/card-s13-o3.sh; then
    echo 'FAIL accepted changed likelihood'; exit 1
fi
python - "$RESULTS_DIR" <<'PY'
import json, sys
from pathlib import Path
out = Path(sys.argv[1])
for variant, passed in [('O2-new-timers', True), ('O3-new', False)]:
    receipt = json.loads((out / variant / 'receipt.json').read_text())
    assert receipt['job_id'] == 'fixture'
    assert receipt['variant'] == variant and receipt['likelihoods_match'] is passed
    assert receipt['knc_commit'].startswith('04233740366')
    assert receipt['knc_prefix'].endswith('/gcc-knc-16.2.0-4')
assert not (out / 'O2-new').exists()
print('PASS receipt provenance and stop on first mismatch')
PY
