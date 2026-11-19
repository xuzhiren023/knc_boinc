#!/usr/bin/env bash
# Run test cases and compare all eight likelihoods with the stock 1.96 values in expected/.
#   ./check.sh                       core-small with build/release (about 10-60 s)
#   ./check.sh core-small real-steps 40k-steps
#   PROFILE=stock ./check.sh         the speed-ups-off build (much slower star setup)
#   BUILD_DIR=build/release-boinc ./check.sh   a BOINC build (it writes stderr.txt; read here)
# Threads: OMP_NUM_THREADS (default 8). Results do not depend on the thread count.
set -euo pipefail
cd "$(dirname "$0")"
root=$PWD
profile=${PROFILE:-release}
threads=${OMP_NUM_THREADS:-8}
export OMP_NUM_THREADS=$threads OMP_DYNAMIC=FALSE
dir=${BUILD_DIR:-build/$profile}
[[ -d $dir || -n ${BUILD_DIR:-} ]] || dir=build/$profile-boinc
exe=$(ls "$root/$dir/milkyway_nbody" "$root/$dir/milkyway_nbody.exe" 2>/dev/null | head -1)
[[ -n $exe ]] || { echo "$dir/milkyway_nbody missing: run ./build.sh first" >&2; exit 1; }
status=0
for case in "${@:-core-small}"; do
    [[ -f cases/$case/params.lua ]] || { echo "unknown case $case" >&2; exit 2; }
    out="$root/runs/${dir#build/}/$case"
    rm -rf "$out"; mkdir -p "$out"
    read -r -a args < "cases/$case/args"
    start=$(date +%s.%N)
    # Options precede the 14 positional parameters (upstream stops option parsing at -p). Relative input paths:
    # a Windows BOINC build opens files through the Win32 API, which does not understand /cygdrive paths.
    (cd "$out" && "$exe" -f "../../../cases/$case/params.lua" -h "../../../cases/$case/input.hist" --nthreads "$threads" \
        --ignore-checkpoint --checkpoint-interval=-1 "${args[@]}" > stdout.txt 2> process-stderr.txt) || {
        echo "FAIL $case: exit $? (see $out)"; status=1; continue; }
    seconds=$(awk -v a="$start" -v b="$(date +%s.%N)" 'BEGIN { printf "%.1f", b - a }')
    # A BOINC build writes its stderr to stderr.txt in the working directory.
    [[ -f $out/stderr.txt ]] || cp "$out/process-stderr.txt" "$out/stderr.txt"
    grep -o '<search_likelihood[A-Za-z_]*>[^<]*</search_likelihood[A-Za-z_]*>' "$out/stderr.txt" | sort > "$out/got.txt" || true
    sort "expected/$case.txt" > "$out/want.txt"
    if [[ $(wc -l < "$out/got.txt") == 8 ]] && cmp -s "$out/got.txt" "$out/want.txt"; then
        echo "PASS $case: all eight likelihoods equal stock 1.96 ($profile build, ${dir#build/}, $threads threads, ${seconds} s)"
    else
        echo "FAIL $case: likelihoods differ from expected/$case.txt"; diff "$out/want.txt" "$out/got.txt" || true
        status=1
    fi
done
exit $status
