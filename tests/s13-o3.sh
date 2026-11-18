#!/usr/bin/env bash
# Offline build acceptance for the staged 40k-steps binaries.
set -euo pipefail
cd "$(dirname "$0")/.."
for level in O2-new O3-new O3-phinix; do
    flags=-O2
    case $level in O3-new) flags=-O3;; O3-phinix) flags='-O3 -mphinix';; esac
    for timers in 0 1; do
        variant=$level
        if [[ $timers == 1 ]]; then variant+=-timers; fi
        out=build/s13-o3/$variant
        [[ -s $out/milkyway_nbody.mic ]] || { echo "FAIL missing $variant card binary"; exit 1; }
        grep -Fq -- "$flags -g " "$out/.build-options"
        grep -Fq -- "-DNBODY_PHASE_TIMERS=$timers " "$out/.build-options"
        grep -Fxq '0 1' "$out/.vector-gravity"
        grep -Fxq 'PASS: knc_lint exit 0' "$out/knc-lint.txt"
        echo "PASS $variant"
    done
done
