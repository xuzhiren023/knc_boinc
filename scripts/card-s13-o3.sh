#!/usr/bin/env bash
# Lead only. Run from the staged worktree in the booked 40k-steps window.
set -euo pipefail
cd "$(dirname "$0")/.."
source scripts/40k-steps-args.sh
shared=C:/Users/xuzhi/Documents/gcc_knc/.work/_shared
prefix="$shared/gcc-knc-16.2.0-4"
runtime=build/s13-o3/runtime
commit=04233740366fca4e1890252e0cc6cbb1782c19ba
out=${RESULTS_DIR:-runs/card/s13-o3}
mkdir -p "$out"
for variant in ${VARIANTS:-O2-new-timers O3-new-timers O3-phinix-timers O2-new O3-new O3-phinix}; do
    case $variant in
        O2-new|O3-new|O3-phinix|O2-new-timers|O3-new-timers|O3-phinix-timers) ;;
        *) echo "unknown variant $variant" >&2; exit 2;;
    esac
    job="$out/$variant"
    mkdir "$job"
    status=0
    python tools/card_run --benchmark --threads 240 --timeout 3600 --receipt "$job/receipt.json" \
        --file "build/s13-o3/$variant/milkyway_nbody.mic" \
        --file workunits/40k-steps/params.lua --file "workunits/40k/$hist" \
        --file "$runtime/libgomp.so.1" --file "$runtime/libstdc++.so.6" --file "$runtime/libgcc_s.so.1" \
        scripts/card-launch-env.sh OMP_NUM_THREADS=240 ./milkyway_nbody.mic \
        -f params.lua -h "$hist" --nthreads 240 "${offline[@]}" "${science[@]}" > "$job/log.txt" 2>&1 || status=$?
    match=false
    if [[ $status == 0 ]]; then
        if python tests/test_40k_steps.py "$job/log.txt"; then match=true; else status=1; fi
    fi
    if [[ -f $job/receipt.json ]]; then
        python - "$job/receipt.json" "$variant" "$prefix" "$commit" "$match" <<'PY'
import json, sys
from pathlib import Path
path, variant, prefix, commit, match = sys.argv[1:]
path = Path(path)
receipt = json.loads(path.read_text(encoding='utf8'))
receipt.update(variant=variant, knc_prefix=prefix, knc_commit=commit, likelihoods_match=match == 'true')
temp = path.with_suffix('.tmp')
temp.write_text(json.dumps(receipt, sort_keys=True) + '\n', encoding='utf8')
temp.replace(path)
PY
    elif [[ $status == 0 ]]; then
        echo "Missing $job/receipt.json" >&2
        exit 1
    fi
    if [[ $status != 0 ]]; then exit "$status"; fi
done
