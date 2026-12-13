#!/usr/bin/env bash
# S13-19 owner rule (2026-12-13): every release/S13 build uses at least 12 cores. The default build line
# (scripts/build-release.sh, which make_package.sh runs) is make -j12 with LTO_JOBS=12, JOBS overrides it, and an
# LTO link gets -flto=12 by default. Nothing is built: make is replaced by a recording shell function.
#   bash tests/s13-19-jobs.sh
set -euo pipefail
cd "$(dirname "$0")/.."
log=$PWD/build/tmp/s13-19-jobs.log
mkdir -p build/tmp
fail() { echo "FAIL $*"; exit 1; }
make() { printf 'make %s\n' "$*" >> "$S13_19_MAKE_LOG"; return 1; }
export -f make
for jobs in '' 16; do
    : > "$log"
    # The recorded make "fails", so build-release.sh stops after its first build line.
    env S13_19_MAKE_LOG="$log" ${jobs:+JOBS=$jobs} bash "${BUILD_RELEASE:-scripts/build-release.sh}" release > /dev/null 2>&1 || true
    want=${jobs:-12}
    line=$(head -1 "$log")
    [[ $line == *" -j$want "* && $line == *" LTO_JOBS=$want "* ]] || fail "JOBS=${jobs:-default}: build line '$line'"
    echo "PASS JOBS=${jobs:-unset}: $line"
done
unset -f make
export PATH="/c/Users/xuzhi/Documents/gcc_knc/.work/_shared/toolchain/cygwin/bin:$PATH" MSYS2_ARG_CONV_EXCL='*'
flags=$(command make -C mk -s -f Makefile -f - TARGET=card LTO=1 show-ldflags <<'EOF' 2>&1
show-ldflags: ; @echo '$(COMMON_LDFLAGS)'
EOF
)
[[ $flags == *" -flto=12 "* ]] || fail "LTO link flags without LTO_JOBS: $flags"
echo 'PASS LTO=1 links with -flto=12 by default (no jobserver)'
echo 'PASS S13-19 build parallelism'
