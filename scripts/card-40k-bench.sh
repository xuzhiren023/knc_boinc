#!/usr/bin/env bash
# Lead only: the full 40k core-fitting task (workunits/40k, task _160989 arguments, 54,644 steps) through the
# wrapper and the shipped package, as a BOINC task runs. Times the release against the 87.7 min baseline of
# 2026-11-18 (task _153768 through the installed package). Caller supplies the owner's wrapper config path.
# The wrapper books its own ledger turn (card_booking=1); agree the window with GCC-KNC first.
set -euo pipefail
# S13-18: PACKAGE= times another package directory (repository-relative), e.g. dist/milkyway_package-candidate.
[[ $# == 1 ]] || { echo 'usage: [PACKAGE=dist/milkyway_package-candidate] card-40k-bench.sh OWNER_CONFIG' >&2; exit 2; }
root=$(cd "$(dirname "$0")/.." && pwd)
cd "$root"
package=${PACKAGE:-dist/milkyway_package}
[[ -f $package/milkyway_nbody.mic ]] || { echo "no package at $package" >&2; exit 2; }
export PATH="/c/Users/xuzhi/Documents/gcc_knc/.work/_shared/toolchain/cygwin/bin:$PATH"
mkdir -p build/tmp
export TMPDIR="$PWD/build/tmp" TMP="$PWD/build/tmp" TEMP="$PWD/build/tmp"
export PYTHONDONTWRITEBYTECODE=1
config=$(cd "$(dirname "$1")" && pwd -W 2>/dev/null || pwd)/$(basename "$1")
slot="$root/build/bench/40k-$(date -u +%Y%m%dT%H%M%SZ)"
[[ ! -e $slot ]] || { echo "slot $slot exists" >&2; exit 2; }
mkdir -p "$slot"
cp "$config" "$slot/knc_wrapper.cfg"
cp workunits/40k/params.lua "$slot/params.lua"
cp workunits/40k/OCS_data_2025_north_194.hist "$slot/input.hist"
[[ -z $(tail -c1 "$slot/knc_wrapper.cfg") ]] || echo >> "$slot/knc_wrapper.cfg"  # the installed config may lack a final newline
cat >> "$slot/knc_wrapper.cfg" <<CFG
package_dir=$(cygpath -am "$root/$package")
app=milkyway_nbody.mic
card_booking=1
checkpoint_interval=600
CFG
sha256sum "$package/milkyway_nbody.mic" "$package/knc_wrapper.exe" > "$slot/package.sha256"
[[ ! -f $package/compiler.txt ]] || cp "$package/compiler.txt" "$slot/compiler.txt"
echo "slot $slot"
start=$(date +%s)
echo "start $(date -u +%FT%TZ)" > "$slot/bench.txt"
bash scripts/run_wrapper.sh "$slot" -f params.lua -h input.hist -z histogram.txt \
    --ignore-checkpoint --seed 133385385 -np 14 -p \
    4.3299 1 0.122833 0.421507 2.68263 0.00869636 45.7938 15.7276 \
    -214.591 108.515 182.023 348831 2.33257 2.38195
end=$(date +%s)
echo "end $(date -u +%FT%TZ) wall $((end - start)) s" >> "$slot/bench.txt"
python - "$slot/nbody_stderr.txt" "$((end - start))" <<'PY'
import re
import sys
from pathlib import Path
text = Path(sys.argv[1]).read_text()
values = re.findall(r'<(search_likelihood|search_likelihood_EMD|search_likelihood_Mass|search_likelihood_Beta|search_likelihood_BetaAvg|search_likelihood_VelAvg|search_likelihood_Dist)>\s*(.*?)\s*</', text)
assert values, 'no likelihood in nbody_stderr.txt'
for name, value in values:
    print(f'{name} {value}')
print(f'wall {int(sys.argv[2]) / 60:.1f} min (baseline 87.7 min, 2026-11-18)')
PY
