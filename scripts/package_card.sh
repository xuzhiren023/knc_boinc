#!/usr/bin/env bash
# Resolve compiler-runtime closure using NEEDED; glibc/loader stay on the card.
set -euo pipefail
cd "$(dirname "$0")/.."
shared=/cygdrive/c/Users/xuzhi/Documents/gcc_knc/.work/_shared
readelf="$shared/toolchain/cross/bin/k1om-mpss-linux-readelf"
# S13-18: runtimes come from KNC_RUNTIME_ROOT (config/release.env names it; make_package.sh exports it).
if [[ -z ${KNC_RUNTIME_ROOT:-} ]]; then
    KNC_RUNTIME_ROOT=$(source config/release.env && printf %s "$KNC_RUNTIME_ROOT")
fi
runtime="$KNC_RUNTIME_ROOT/k1om-mpss-linux/lib64"
[[ -d $runtime ]] || { echo "No runtime directory $runtime (KNC_RUNTIME_ROOT)" >&2; exit 1; }
stage=${2:-dist/card}
mkdir -p "$stage"
cp "${1:-build/card/milkyway_nbody.mic}" "$stage/milkyway_nbody.mic"
pending=("$stage/milkyway_nbody.mic")
declare -A seen=()
: > "$stage/runtime-manifest.txt"
while ((${#pending[@]})); do
    file=${pending[0]}
    pending=("${pending[@]:1}")
    [[ -z ${seen[$file]:-} ]] || continue
    seen[$file]=1
    # Keep parsing in this Bash process. On this supplied toolchain Cygwin
    # Bash can find Git/MSYS sed; crossing those runtimes loses sed's \1.
    while IFS= read -r line; do
        [[ "$line" == *"(NEEDED)"*"["*"]"* ]] || continue
        name=${line#*'['}
        name=${name%%']'*}
        if [[ -f "$runtime/$name" ]]; then
            cp -L "$runtime/$name" "$stage/$name"
            printf '%s <- %s\n' "$name" "$runtime/$name" >> "$stage/runtime-manifest.txt"
            pending+=("$stage/$name")
        else
            case "$name" in
                libc.so.*|libm.so.*|libpthread.so.*|libdl.so.*|librt.so.*|ld-linux-k1om.so.*) ;;
                *) echo "Unresolved non-system runtime: $name" >&2; exit 1 ;;
            esac
        fi
    done < <("$readelf" -d "$file")
done
chmod 755 "$stage/milkyway_nbody.mic"
chmod 644 "$stage"/*.so* "$stage/runtime-manifest.txt"
"$readelf" -h "$stage/milkyway_nbody.mic" > "$stage/readelf.txt"
"$readelf" -d "$stage/milkyway_nbody.mic" >> "$stage/readelf.txt"
# Absolute knc_lint path spelled for the Python that runs it (as for the S16-78 checker in make_package.sh): the
# relative spelling only resolved from the C: junction, not from the repository on E: (S13-18).
case $(MSYS2_ARG_CONV_EXCL='*' "${PYTHON:-python}" -c 'import sys; print(sys.platform)' 2>/dev/null) in
    cygwin*) lint=/cygdrive/c/Users/xuzhi/Documents/gcc_knc/tools/knc_lint ;;
    *) lint=C:/Users/xuzhi/Documents/gcc_knc/tools/knc_lint ;;
esac
MSYS2_ARG_CONV_EXCL='*' "${PYTHON:-python}" "$lint" "$stage/milkyway_nbody.mic" > "$stage/knc-lint.txt" 2>&1
printf 'PASS: knc_lint exit 0\n' >> "$stage/knc-lint.txt"
cat "$stage/knc-lint.txt"
