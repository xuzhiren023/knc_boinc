#!/usr/bin/env bash
# S13-19 round 2, points 7 and 8 (mk/Makefile, no compile):
#  7. .build-options line 7 (link flags) records the card RPATH as make passes it to the shell, $ORIGIN included.
#  8. `make card PHINIX=1` reaches the card build (the x86-only refusal no longer fires before the recursion), the
#     card build-config-check recipe really runs and accepts it (round 3), and an x86 build with PHINIX=1 is refused.
#   bash tests/s13-19-r2-makefile.sh       (MAKEFILE=<file>: the Makefile under test, for the red run)
set -euo pipefail
cd "$(dirname "$0")/.."
export PATH="/c/Users/xuzhi/Documents/gcc_knc/.work/_shared/toolchain/cygwin/bin:$PATH" MSYS2_ARG_CONV_EXCL='*'
makefile=${MAKEFILE:-Makefile}
out=build/tmp/s13-19-r2-makefile
rm -rf -- "$out"
mkdir -p "$out"
make -C mk -f "$makefile" TARGET=card OUT="../$out/card" "../$out/card/.build-options" > "$out/card.log" 2>&1 \
    || { cat "$out/card.log"; echo 'FAIL card .build-options'; exit 1; }
line=$(sed -n 7p "$out/card/.build-options")
[[ $line == *'$ORIGIN:$ORIGIN/../lib'* ]] || { echo "FAIL point 7: .build-options line 7 lost \$ORIGIN: $line"; exit 1; }
echo "PASS point 7: line 7 keeps the RPATH: $(grep -o -- "-Wl,--disable-new-dtags[^ ]*" <<< "$line")"
status=0
make -n -C mk -f "$makefile" card PHINIX=1 NO_BUILTIN=exp OUT="../$out/phinix" > "$out/phinix.log" 2>&1 || status=$?
grep -q -- '-mphinix' "$out/phinix.log" && (( status == 0 )) \
    || { tail -3 "$out/phinix.log"; echo "FAIL point 8: make card PHINIX=1 does not reach the card build (exit $status)"; exit 1; }
echo 'PASS point 8: make card PHINIX=1 reaches the card compile with -mphinix'
# Round 3: the real build-config-check recipe for a card build with PHINIX=1 (not make -n): a recipe-time gate that
# wrongly refused the card build would fail here.
make -C mk -f "$makefile" TARGET=card PHINIX=1 NO_BUILTIN=exp OUT="../$out/phinix-card" "../$out/phinix-card/.build-options" \
    > "$out/phinix-card.log" 2>&1 && sed -n 5p "$out/phinix-card/.build-options" | grep -q -- '-mphinix' \
    || { cat "$out/phinix-card.log"; echo 'FAIL point 8: the card build-config-check recipe refuses PHINIX=1'; exit 1; }
echo 'PASS point 8: the card build-config-check recipe accepts PHINIX=1 (.build-options records -mphinix)'
status=0
make -C mk -f "$makefile" TARGET=x86 PHINIX=1 OUT="../$out/x86" "../$out/x86/.build-options" > "$out/x86.log" 2>&1 \
    || status=$?
(( status != 0 )) && grep -q 'card build only' "$out/x86.log" \
    || { cat "$out/x86.log"; echo 'FAIL point 8: an x86 PHINIX=1 build is not refused'; exit 1; }
echo "PASS point 8: x86 PHINIX=1 refused: $(grep -o 'PHINIX=1 is the card build only[^)]*)' "$out/x86.log" | head -1)"
echo 'PASS S13-19 round 2 points 7 and 8'
