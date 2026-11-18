#!/usr/bin/env bash
# Generate and compare post-correction bodies without advancing the integrator.
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p build/tmp build/s13/exactness
export TMPDIR="$PWD/build/tmp" TMP="$PWD/build/tmp" TEMP="$PWD/build/tmp"
drive=/c
[[ ! -d /cygdrive/c ]] || drive=/cygdrive/c
export PATH="$drive/Users/xuzhi/Documents/gcc_knc/.work/_shared/toolchain/cygwin/bin:$PATH"
export OMP_NUM_THREADS=8 OMP_DYNAMIC=FALSE PYTHONDONTWRITEBYTECODE=1
unset GOMP_CPU_AFFINITY OMP_PLACES OMP_PROC_BIND
base=build/s13/exactness
python=${PYTHON:-python}
mode=${1:-measure}
if (( $# > 2 )) || [[ $# == 2 && $mode != measure ]]; then
    echo 'usage: s13-exactness.sh measure [seed] | smoke | fault | verify' >&2
    exit 2
fi
if [[ $mode == verify ]]; then
    exec "$python" scripts/s13-exactness.py verify
fi
case "$mode" in measure|smoke|fault) ;; *) echo 'expected measure, smoke, fault or verify' >&2; exit 2 ;; esac
"$python" scripts/s13-exactness.py prepare "$mode"
for profile in release-exact release; do
    source "config/$profile.env"
    out="$base/$profile"
    mkdir -p "$out"
    stats=0
    [[ $profile != release ]] || stats=1
    capture=capture
    if [[ $mode == fault && $profile == release ]]; then capture=fault; fi
    make -C mk -j8 -f ../tests/s13-exactness.mk TARGET=x86 OUT="../$out" DF_STATS="$stats" CAPTURE="$capture" capture > "$out/build.log" 2>&1
done
"$python" scripts/s13-exactness.py "$mode" "${@:2}"
