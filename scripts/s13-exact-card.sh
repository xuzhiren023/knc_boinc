#!/usr/bin/env bash
# Lead only. Use the packaged executable and runtimes with the current 240-thread launch.
set -euo pipefail
cd "$(dirname "$0")/.."
package=dist/milkyway_package-exact
[[ $(cat "$package/release-profile.txt") == release-exact ]]
python packaging/check_package.py "$package"
receipts=runs/card/s13-exact
mkdir -p "$receipts"
sha256sum "$package/milkyway_nbody.mic" "$package"/*.so* > "$receipts/package.sha256"
files=(--file "$package/milkyway_nbody.mic")
for lib in "$package"/*.so*; do files+=(--file "$lib"); done
hist=OCS_data_2025_north_194.hist
for input in core-small real-steps; do
    python tools/card_run --benchmark --threads 240 --transfer tcp-large \
        --transport-timeout 300 --stage-timeout 600 --timeout 1800 \
        --receipt "$receipts/$input.json" "${files[@]}" \
        --file "workunits/$input/params.lua" --file "workunits/$input/$hist" \
        scripts/card-launch-env.sh OMP_NUM_THREADS=240 KNC_WRAPPER_FILES=1 LD_LIBRARY_PATH=. ./milkyway_nbody.mic \
        -f params.lua -h "$hist" --seed 65477096 --nthreads 240 --print-histogram \
        --ignore-checkpoint --checkpoint-interval=120 -np 14 -p \
        4.90652 1 0.386382 0.20556 1.74668 0.0420765 46.125 15.623 \
        -215.279 114.242 181.825 353270 1.21041 2.87629 > "$receipts/$input.txt" 2>&1
done
