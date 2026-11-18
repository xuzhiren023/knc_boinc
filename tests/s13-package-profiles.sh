#!/usr/bin/env bash
# Exercise the installed wrapper's profile lookup in a local standalone slot.
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p build/tmp
# Launch from Git Bash so the packaged DLL can initialize independently of Cygwin bash.
git_bash='C:/Program Files/Git/bin/bash.exe'
for profile in release release-exact; do
    package=dist/milkyway_package
    [[ $profile != release-exact ]] || package=dist/milkyway_package-exact
    "${PYTHON:-python}" packaging/check_package.py "$package"
    [[ $(cat "$package/release-profile.txt") == "$profile" ]]
    cmp "$package/milkyway_nbody.mic" "build/s10/card-$profile/milkyway_nbody.mic"
    slot=$(mktemp -d build/tmp/profile.XXXXXX)
    package=$(cygpath -am "$package")
    printf 'package_dir=%s\ncard_booking=0\n' "$package" > "$slot/knc_wrapper.cfg"
    # A missing file operand ends the invocation after startup; no remote transport.
    status=0
    (cd "$slot" && "$git_bash" -c 'exec "$@"' bash "$package/knc_wrapper.exe" --fake-card card -f > startup.txt 2>&1) || status=$?
    [[ $status == 1 ]]
    grep -Fqx "missing operand: -f" "$slot/knc_wrapper.log"
    grep -Fx "release_profile=$profile" "$slot/knc_wrapper.log"
done
