#!/usr/bin/env bash
# Build the three profiles: build/release/milkyway_nbody (fast), build/exact/ (no vector star setup: exact by
# construction) and build/stock/ (every speed-up off).
# Extra arguments go to make, for example: ./build.sh -j8   or   ./build.sh -j8 BOINC_DIR=$HOME/boinc-8.2.8
set -euo pipefail
cd "$(dirname "$0")"
for profile in release exact stock; do
    make PROFILE=$profile "$@" > "build-$profile.log" 2>&1 || { tail -40 "build-$profile.log"; exit 1; }
    dir=build/$profile; [[ " $* " != *" BOINC_SRC="* && " $* " != *" BOINC_DIR="* ]] || dir=build/$profile-boinc
    echo "built $dir/milkyway_nbody ($(sha256sum $dir/milkyway_nbody* | head -1 | cut -d' ' -f1))"
done
