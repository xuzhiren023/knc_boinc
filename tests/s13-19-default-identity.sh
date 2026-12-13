#!/usr/bin/env bash
# S13-19 item 1 (default off): with no S13-19 option set, mk/Makefile builds the card program and .build-options
# byte for byte as the Makefile before S13-19 did (the pre-ticket revision's, or BASE_MAKEFILE=<file>), with base.env's options.
# Also reports whether variant A's packaged program (debug sections stripped) equals the card-proven S13-18
# candidate (REFERENCE_MIC, default the main checkout's build/s13-18/card/candidate).
#   bash tests/s13-19-default-identity.sh     (two full card builds, make -j"$JOBS", JOBS default 12, about 2 minutes)
set -euo pipefail
cd "$(dirname "$0")/.."
export PATH="/c/Users/xuzhi/Documents/gcc_knc/.work/_shared/toolchain/cygwin/bin:$PATH" MSYS2_ARG_CONV_EXCL='*'
JOBS=${JOBS:-12}
mkdir -p build/tmp
export TMPDIR="$PWD/build/tmp" TMP="$PWD/build/tmp" TEMP="$PWD/build/tmp"
out=build/s13-19/identity
mkdir -p "$out"
base_makefile=${BASE_MAKEFILE:-$out/Makefile.base}
[[ -n ${BASE_MAKEFILE:-} ]] || git show "${BASE_REV:-823fd3aa8c4b5952dccd1c584ed2856189fefbce}:mk/Makefile" > "$base_makefile"
source build/s13-19/base.env
for side in base new; do
    makefile=Makefile
    [[ $side == new ]] || makefile=../$base_makefile
    rm -rf -- "$out/$side"
    make -C mk -j"$JOBS" -f "$makefile" TARGET=card KNC_ROOT="$KNC_ROOT" OUT="../$out/$side" program > "$out/$side.log" 2>&1 \
        || { tail -20 "$out/$side.log"; echo "FAIL $side build"; exit 1; }
done
# By design (S13-19 round 2, point 7) line 7 now records the card RPATH as make passes it to the shell,
# '$ORIGIN:$ORIGIN/../lib', where the old recipe's quoting let the shell expand $ORIGIN to nothing (:/../lib).
# Every other line must be unchanged.
# (\x27 is the quote: Cygwin's argument parsing would strip a literal one.)
sed '7s|\x27\$ORIGIN:\$ORIGIN/\.\./lib\x27|:/../lib|' "$out/new/.build-options" > "$out/new.build-options.old-quoting"
cmp "$out/base/.build-options" "$out/new.build-options.old-quoting" || { echo 'FAIL .build-options differ'; exit 1; }
grep -qF -- '$ORIGIN:$ORIGIN/../lib' "$out/new/.build-options" || { echo 'FAIL line 7 lost $ORIGIN'; exit 1; }
cmp "$out/base/milkyway_nbody.mic" "$out/new/milkyway_nbody.mic" || { echo 'FAIL card programs differ'; exit 1; }
echo "PASS default build: card program byte-identical and .build-options identical except line 7's quoted RPATH to $base_makefile's" \
     "($(sha256sum < "$out/new/milkyway_nbody.mic" | cut -c1-16)...)"
reference=$(cygpath -m "${REFERENCE_MIC:-E:/knc-boinc/build/s13-18/card/candidate/milkyway_nbody.mic}")
package=dist/milkyway_package-A/milkyway_nbody.mic
if [[ -f $reference && -f $package ]]; then
    objcopy=/c/Users/xuzhi/Documents/gcc_knc/.work/_shared/toolchain/cross/bin/k1om-mpss-linux-objcopy
    "$objcopy" --strip-debug "$reference" "$out/reference.strip"
    "$objcopy" --strip-debug "$package" "$out/A.strip"
    if cmp -s "$out/reference.strip" "$out/A.strip"; then
        echo "PASS variant A package program without debug sections is byte-identical to $reference's (card-proven)"
    else
        echo "NOTE variant A differs from $reference beyond debug sections: A needs its own identity job"
    fi
fi
