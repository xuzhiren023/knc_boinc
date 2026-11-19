#!/usr/bin/env bash
# S13-15 shareable x86-64 build (Git Bash). Needs scripts/fetch.sh done (patched third_party, BOINC 8.2.8).
#   build                 stock (pristine 1.96 + portability patches) and ours (release options for x86, BOINC API)
#   build-ours            only ours (keeps the stock binaries and their runs valid)
#   run BINARY CASE [gen] one run, OMP_NUM_THREADS=8 (scripts/s13-15-x86.py run)
#   evidence              every run the acceptance test reads, one at a time (hours: stock setup is serial)
#   kit | package | kit-check | fake-client | compare | table
# Host load: make -j8, OMP_NUM_THREADS=8, one run at a time. No card, no downloads.
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p build/tmp build/s13-15
export TMPDIR="$PWD/build/tmp" TMP="$PWD/build/tmp" TEMP="$PWD/build/tmp"
# Windows Python (paths and Git for Windows), found before the Cygwin tools are prepended.
python=${PYTHON:-$(command -v python3.12)}
cyg=/c/Users/xuzhi/Documents/gcc_knc/.work/_shared/toolchain/cygwin/bin
export PATH="$cyg:$PATH"
export PYTHONDONTWRITEBYTECODE=1
py() { "$python" scripts/s13-15-x86.py "$@"; }
mode=${1:?build, run, evidence, kit, package, kit-check, fake-client, compare or table}
shift
case $mode in
    build|build-ours)
        if [[ $mode == build ]]; then
        py stock-src
        py vmath build/s13-15/vmath
        # Stock: upstream defaults from a clean shell (no release option), -O2 as the Makefile default.
        ( unset OPTFLAGS PGOFLAGS FORCE_CHUNK STATIC_INTEGRATE PARALLEL_QUAD DF_REUSE DF_SPECIAL DF_BATCH DF_AHEAD DF_HOIST \
                DF_VECTOR8 DF_VECTOR8_GUARD DF_VECTOR8_SCALAR_LOG_ATAN DF_VECTOR8_MARGIN TREE_VARIANT WALK_PACKET SERIAL_GAPS
          for goal in program s13-15-capture; do
              make -C mk -j8 -f ../tests/s13-15-capture.mk TARGET=x86 UPSTREAM=../build/s13-15/stock-src \
                  OUT=../build/s13-15/x86-stock CAPTURE_SOURCE=../build/s13-15/stock-mixeddwarf-capture.c $goal \
                  >> build/s13-15/x86-stock.log 2>&1 || { tail -30 build/s13-15/x86-stock.log; exit 1; }
          done
          # Patched tree, every option at its default: the kit's "stock" profile takes its -D set from here.
          make -C mk -j8 TARGET=x86 OUT=../build/s13-15/x86-defaults program > build/s13-15/x86-defaults.log 2>&1 ||
              { tail -30 build/s13-15/x86-defaults.log; exit 1; } )
        make -C mk -j8 boinc-api boinc-api-test > build/s13-15/boinc.log 2>&1 || { tail -30 build/s13-15/boinc.log; exit 1; }
        fi
        # Ours: the card release options that exist on x86. WALK_PACKET's IMCI walk is replaced by the scalar walk.
        # No build-machine path in the shipped program's strings (debug info is stripped by package).
        root=$("$cyg/cygpath" -u -a .)
        prefix_map="-ffile-prefix-map=$root=. -ffile-prefix-map=../third_party/milkywayathome_client_196/=milkywayathome_client_196/"
        ( source config/release.env; export MSYS_NO_PATHCONV=1   # keep /cygdrive/... in the flag as written
          for spec in x86-ours:0 x86-ours-packet:1; do
              out=${spec%:*} packet=${spec#*:}
              goals=(program); [[ $out != x86-ours ]] || goals+=(s13-15-capture)
              for goal in "${goals[@]}"; do
                  make -C mk -j8 -f ../tests/s13-15-capture.mk TARGET=x86 OUT=../build/s13-15/$out WALK_PACKET=$packet \
                      BOINC_APP=1 DF8_HOST_LIB=../build/s13-15/vmath/libknc_vmath_x86.a EXTRA_CFLAGS="$prefix_map" \
                      CAPTURE_SOURCE=../build/s13-15/ours-mixeddwarf-capture.c $goal >> build/s13-15/$out.log 2>&1 ||
                      { tail -30 build/s13-15/$out.log; exit 1; }
              done
          done )
        sha256sum build/s13-15/x86-*/*.exe ;;
    run) py run "$@" ;;
    evidence)
        for case in core-small real-steps 40k-steps; do
            for binary in ours ours-capture ours-packet stock; do py run $binary $case; done
        done
        py run stock-plain core-small
        for case in 40k 117676; do
            for binary in ours-capture stock; do py run $binary $case gen; done
        done ;;
    kit|package|kit-check|fake-client|compare|table) py "$mode" ;;
    *) exit 2 ;;
esac
