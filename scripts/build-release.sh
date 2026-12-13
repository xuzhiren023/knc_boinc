#!/usr/bin/env bash
# The release build also supplies the timing binary used by the S10 card window.
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p build/tmp build/s10
export TMPDIR="$PWD/build/tmp" TMP="$PWD/build/tmp" TEMP="$PWD/build/tmp"
drive=/c
[[ ! -d /cygdrive/c ]] || drive=/cygdrive/c
export PATH="$drive/Users/xuzhi/Documents/gcc_knc/.work/_shared/toolchain/cygwin/bin:$PATH"
# Owner 2026-12-13: builds use at least 12 cores; JOBS (default 12) is make -j and the LTO link's -flto=N.
JOBS=${JOBS:-12}
profile=${1:-release}
case "$profile" in release|release-exact) ;; *) exit 2 ;; esac
# S13-18: an optional second argument names another compiler config (a candidate); its name tags the build directories.
config=${2:-config/$profile.env}
tag=
[[ $# -lt 2 ]] || tag=-$(basename "$config" .env)
# S13-19 round 2/3: the build options come from the config only (scripts/s13-19-build-env.sh config_make: every
# code-changing ?= variable of mk/Makefile and mk/sources.mk is cleared, the S13-19 options and EXTRA_CFLAGS are passed
# explicitly). The config is also read here for this script's own decisions (PGO below).
source scripts/s13-19-build-env.sh
PGO=$(unset $(s13_19_code_vars); source "$config"; printf %s "${PGO-}")
variants=("card-$profile$tag")
# S13-19: no phase-timer build for a PGO config: its timer units would not match the profile (coverage mismatch).
if [[ $profile == release && -z $PGO ]]; then variants+=("card-release$tag-timers"); fi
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
    config_make "$config" -C mk -j"$JOBS" LTO_JOBS="$JOBS" TARGET=card OUT="../build/s10/$variant" PHASE_TIMERS="$timers" \
        program \
        > "build/s10/$variant/build.log" 2>&1
    MSYS2_ARG_CONV_EXCL='*' "${PYTHON:-python}" "$lint" \
        "build/s10/$variant/milkyway_nbody.mic" > "build/s10/$variant/knc-lint.txt" 2>&1
    echo 'PASS: knc_lint exit 0' >> "build/s10/$variant/knc-lint.txt"
    echo "Built $variant"
done
