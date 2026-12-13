#!/usr/bin/env bash
# The release build also supplies the timing binary used by the S10 card window.
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p build/tmp build/s10
export TMPDIR="$PWD/build/tmp" TMP="$PWD/build/tmp" TEMP="$PWD/build/tmp"
drive=/c
[[ ! -d /cygdrive/c ]] || drive=/cygdrive/c
export PATH="$drive/Users/xuzhi/Documents/gcc_knc/.work/_shared/toolchain/cygwin/bin:$PATH"
profile=${1:-release}
case "$profile" in release|release-exact) ;; *) exit 2 ;; esac
# S13-18: an optional second argument names another compiler config (a candidate); its name tags the build directories.
config=${2:-config/$profile.env}
tag=
[[ $# -lt 2 ]] || tag=-$(basename "$config" .env)
source "$config"
variants=("card-$profile$tag")
if [[ $profile == release ]]; then variants+=("card-release$tag-timers"); fi
# Absolute knc_lint path spelled for the Python that runs it (as for the S16-78 checker in make_package.sh): the
# relative spelling only resolved from the C: junction, not from the repository on E: (S13-18).
case $(MSYS2_ARG_CONV_EXCL='*' "${PYTHON:-python}" -c 'import sys; print(sys.platform)' 2>/dev/null) in
    cygwin*) lint=/cygdrive/c/Users/xuzhi/Documents/gcc_knc/tools/knc_lint ;;
    *) lint=C:/Users/xuzhi/Documents/gcc_knc/tools/knc_lint ;;
esac
for variant in "${variants[@]}"; do
    timers=0
    [[ $variant != *-timers ]] || timers=1
    mkdir -p "build/s10/$variant"
    make -C mk -j8 TARGET=card OUT="../build/s10/$variant" PHASE_TIMERS="$timers" program \
        > "build/s10/$variant/build.log" 2>&1
    MSYS2_ARG_CONV_EXCL='*' "${PYTHON:-python}" "$lint" \
        "build/s10/$variant/milkyway_nbody.mic" > "build/s10/$variant/knc-lint.txt" 2>&1
    echo 'PASS: knc_lint exit 0' >> "build/s10/$variant/knc-lint.txt"
    echo "Built $variant"
done
