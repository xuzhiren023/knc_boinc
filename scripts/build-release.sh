#!/usr/bin/env bash
# The release build also supplies the timing binary used by the S10 card window.
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p build/tmp build/s10
export TMPDIR="$PWD/build/tmp" TMP="$PWD/build/tmp" TEMP="$PWD/build/tmp"
export PATH="/c/Users/xuzhi/Documents/gcc_knc/.work/_shared/toolchain/cygwin/bin:$PATH"
profile=${1:-release}
case "$profile" in release|release-exact) ;; *) exit 2 ;; esac
source "config/$profile.env"
variants=("card-$profile")
if [[ $profile == release ]]; then variants+=(card-release-timers); fi
lint=$(realpath --relative-to=. "$(cygpath -u C:/Users/xuzhi/Documents/gcc_knc/tools/knc_lint)")
for variant in "${variants[@]}"; do
    timers=0
    [[ $variant != card-release-timers ]] || timers=1
    mkdir -p "build/s10/$variant"
    make -C mk -j8 TARGET=card OUT="../build/s10/$variant" PHASE_TIMERS="$timers" program \
        > "build/s10/$variant/build.log" 2>&1
    "${PYTHON:-python}" "$lint" \
        "build/s10/$variant/milkyway_nbody.mic" > "build/s10/$variant/knc-lint.txt" 2>&1
    echo 'PASS: knc_lint exit 0' >> "build/s10/$variant/knc-lint.txt"
    echo "Built $variant"
done
