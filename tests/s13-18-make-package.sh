#!/usr/bin/env bash
# S13-18 round 2: packaging/make_package.sh entry checks and both shells.
#  - --exact with --config is refused before anything is built.
#  - config/release.env pins the shipped compiler, so today's drifted prefixes stop the build before make runs,
#    naming the config file and both hashes.
#  - The candidate package builds from plain Git Bash (no MSYS2_*_CONV_EXCL) and from the toolchain's Cygwin bash.
# Needs build/s13-18/candidate.env (scripts/build-s13-18.sh).
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p build/tmp
logs=$(mktemp -d build/tmp/s13-18-make-package.XXXXXX)
unset MSYS2_ARG_CONV_EXCL MSYS2_ENV_CONV_EXCL
cyg=/c/Users/xuzhi/Documents/gcc_knc/.work/_shared/toolchain/cygwin/bin
if bash packaging/make_package.sh --exact --config build/s13-18/candidate.env > "$logs/exact.log" 2>&1; then
    echo 'FAIL --exact --config accepted'; exit 1
fi
grep -F -- '--exact cannot be combined with --config' "$logs/exact.log"
! grep -Fq 'make: Entering' "$logs/exact.log" || { echo 'FAIL --exact --config started a build'; exit 1; }
if bash packaging/make_package.sh > "$logs/release.log" 2>&1; then
    echo 'FAIL release build accepted on a drifted prefix'; exit 1
fi
grep -F 'Pin check failed: config/release.env' "$logs/release.log" | cut -c1-80
grep -E 'KNC_SHA256_CC1: pinned [0-9a-f]{64}, installed [0-9a-f]{64}' "$logs/release.log"
! grep -Fq 'make: Entering' "$logs/release.log" || { echo 'FAIL drifted release prefix reached make'; exit 1; }
echo 'PASS release build stopped before make on the drifted prefix'
for shell in "$(command -v bash)" "$cyg/bash.exe"; do
    rm -f dist/milkyway_package-candidate/compiler.txt
    "$shell" packaging/make_package.sh --config build/s13-18/candidate.env > "$logs/candidate.log" 2>&1 \
        || { tail -20 "$logs/candidate.log"; echo "FAIL candidate package from $shell"; exit 1; }
    grep -F 'Package ready: dist/milkyway_package-candidate' "$logs/candidate.log" > /dev/null
    echo "PASS candidate package from $shell"
done
