#!/usr/bin/env bash
# Build only; never install into a live BOINC directory or contact the card.
set -euo pipefail
cd "$(dirname "$0")/.."
# Git Bash spells the toolchain /c/..., Cygwin bash /cygdrive/c/... (S13-18: both shells are supported).
drive=/c
[[ ! -d /cygdrive/c ]] || drive=/cygdrive/c
export PATH="$drive/Users/xuzhi/Documents/gcc_knc/.work/_shared/toolchain/cygwin/bin:$PATH"
mkdir -p build/tmp
export TMPDIR="$PWD/build/tmp" TMP="$PWD/build/tmp" TEMP="$PWD/build/tmp"
# Sources must already have been fetched/patched with scripts/fetch.sh.
profile=release
suffix=
config=
while (($#)); do
    case $1 in
        --exact) profile=release-exact; suffix=-exact; shift ;;
        # S13-18: a compiler config other than config/<profile>.env (repository-relative), for candidate builds.
        # Its name tags the build, stage and package directories: --config build/s13-18/candidate.env builds
        # dist/milkyway_package-candidate.
        --config) [[ $# -ge 2 && -f $2 ]] || { echo "no config file: ${2:-}" >&2; exit 2; }; config=$2; shift 2 ;;
        *) echo 'usage: make_package.sh [--exact] [--config ENV]' >&2; exit 2 ;;
    esac
done
# S13-18: the exact profile's options come from config/release-exact.env; another config would build its options
# under the release-exact label, so the combination is refused.
if [[ $profile == release-exact && -n $config ]]; then
    echo '--exact cannot be combined with --config (the exact options live in config/release-exact.env)' >&2
    exit 2
fi
tag=
if [[ -n $config ]]; then
    tag=-$(basename "$config" .env)
else
    config=config/$profile.env
fi
suffix+=$tag
# S13-18: the config names the compiler (KNC_ROOT) and the shipped card runtimes (KNC_RUNTIME_ROOT). Read them in
# subshells so the host-side wrapper and graphics builds below see no release variables.
knc_root=$(source "$config" && printf %s "$KNC_ROOT")
runtime_root=$(source "$config" && printf %s "$KNC_RUNTIME_ROOT")
[[ -n $knc_root && -n $runtime_root ]] || { echo "$config must set KNC_ROOT and KNC_RUNTIME_ROOT" >&2; exit 1; }
# Mixed C:/ spelling for everything passed on: Git Bash rewrites /cygdrive values in the environment of Cygwin
# programs (C:/Program Files/Git/cygdrive/...), and both Cygwin and Windows Python accept C:/ paths.
to_mixed() {
    if [[ $1 =~ ^/(cygdrive/)?([A-Za-z])(/.*)?$ ]]; then
        printf '%s:%s' "$(printf %s "${BASH_REMATCH[2]}" | tr a-z A-Z)" "${BASH_REMATCH[3]:-/}"
    else
        printf %s "$1"
    fi
}
runtime_mixed=$(to_mixed "$runtime_root")
# S13-18 pins: refuse a prefix that drifted from the config's qualified identity before anything is built.
MSYS2_ARG_CONV_EXCL='*' "${PYTHON:-python}" packaging/check_package.py --check-pins "$config" || {
    echo "Refusing to build: the installed compiler or runtimes differ from the pins in $config (above)." >&2
    exit 1
}
bash scripts/build-release.sh "$profile" ${tag:+"$config"}
make -C mk -j8 knc-wrapper graphics
stage="dist/card$suffix"
KNC_RUNTIME_ROOT=$runtime_mixed bash scripts/package_card.sh "build/s10/card-$profile$tag/milkyway_nbody.mic" "$stage"
package="dist/milkyway_package$suffix"
# A fresh inventory prevents stale app versions or DLLs surviving a rebuild.
# Fixed, repository-relative generated directory only.
root_path=$(realpath .)
package_path=$(realpath -m "$package")
[[ "$package_path" == "$root_path/$package" ]] || {
    echo "Package directory resolves outside the expected build destination" >&2; exit 1;
}
rm -rf -- "$package"
mkdir -p "$package"
cp build/graphics/knc_nbody_graphics.exe "$package/"
cp build/wrapper/knc_wrapper.exe "$package/"
cp "$stage/milkyway_nbody.mic" "$stage"/*.so* "$package/"
echo "$profile" > "$package/release-profile.txt"
# S13-18 provenance: compiler prefix, its VERSION text, driver and cc1 hashes, runtime prefix and the shipped runtimes'
# hashes. An ordinary package file (declared in app_info.xml like release-profile.txt), so it travels with the
# installed app version and the installer's inventory check covers it. check_package.py recomputes it from $config.
runtimes=()
for lib in "$package"/*.so*; do runtimes+=("$(basename "$lib")"); done
MSYS2_ARG_CONV_EXCL='*' "${PYTHON:-python}" packaging/check_package.py --record "$knc_root" "$runtime_root" \
    "${runtimes[@]}" > "$package/compiler.txt"
# Flat project-directory files: BOINC file_info names are basenames.
sed 's/^package_dir=card$/package_dir=./' config/knc_wrapper.cfg.example > "$package/knc_wrapper.cfg.example"
# Resolve Cygwin runtime imports transitively from the supplied host toolchain.
# Windows system DLLs stay on Windows; no DLL is downloaded.
# A mixed Windows path works in both Git Bash and Cygwin bash.
host_bin=C:/Users/xuzhi/Documents/gcc_knc/.work/_shared/toolchain/cygwin/bin
pending=("$package/knc_wrapper.exe" "$package/knc_nbody_graphics.exe")
while ((${#pending[@]})); do
    file=${pending[0]}
    pending=("${pending[@]:1}")
    imports=$("$host_bin/objdump" -p "$file")
    while read -r dll; do
        [[ -n "$dll" ]] || continue
        if [[ ! -f "$package/$dll" ]]; then
            [[ -f "$host_bin/$dll" ]] || { echo "Missing host runtime: $dll" >&2; exit 1; }
            cp "$host_bin/$dll" "$package/$dll"
            pending+=("$package/$dll")
        fi
    done < <(printf '%s\n' "$imports" | sed -n 's/^[[:space:]]*DLL Name: \(cyg[^[:space:]]*\).*/\1/p')
done
"${PYTHON:-python}" - "$package" <<'PY'
import pathlib
import sys
import xml.etree.ElementTree as ET

package = pathlib.Path(sys.argv[1])
root = ET.Element('app_info')
app = ET.SubElement(root, 'app')
ET.SubElement(app, 'name').text = 'milkyway_nbody'
files = sorted(p.name for p in package.iterdir() if p.is_file())
for name in files:
    info = ET.SubElement(root, 'file_info')
    ET.SubElement(info, 'name').text = name
    if name in ('knc_wrapper.exe', 'knc_nbody_graphics.exe'):
        ET.SubElement(info, 'executable')
version = ET.SubElement(root, 'app_version')
for key, value in [('app_name', 'milkyway_nbody'), ('version_num', '196'),
                   ('platform', 'windows_x86_64'), ('plan_class', 'mt'),
                   ('avg_ncpus', '1'), ('max_ncpus', '1')]:
    ET.SubElement(version, key).text = value
for name in files:
    ref = ET.SubElement(version, 'file_ref')
    ET.SubElement(ref, 'file_name').text = name
    if name == 'knc_wrapper.exe':
        ET.SubElement(ref, 'main_program')
    else:
        # Windows loader and ordinary card-package reads cannot use BOINC XML links.
        ET.SubElement(ref, 'copy_file')
        if name == 'knc_nbody_graphics.exe':
            ET.SubElement(ref, 'graphics_app')
            ET.SubElement(ref, 'open_name').text = 'graphics_app'
# indent() is unavailable in the laptop's native Python 3.8.
from xml.dom import minidom
(package / 'app_info.xml').write_text(
    minidom.parseString(ET.tostring(root)).toprettyxml(indent='  '), encoding='utf-8')
PY
MSYS2_ARG_CONV_EXCL='*' "${PYTHON:-python}" packaging/check_package.py "$package" --config "$config"
# GCC-KNC S16-78 (2026-11-28): the k1om assembler can encode a short jknzd/jkzd mask branch with displacement 0,
# silently dropping scatter/gather retry lanes (wrong results). Refuse any card file with a flagged site until the
# fixed toolchain is installed and qualified for our release. The checker is GCC-KNC's maintained tool (gcc_knc main,
# read-only); it finds the cross objdump from its checkout's toolchain manifest and runs under Git Bash or Cygwin.
# Its exit status is the contract: 0 clean, 1 flagged sites, 2 error. Anything but 0 refuses the package.
# The checker path is spelled for the Python that runs it (Cygwin Python reads C:/... as relative), not derived from
# $PWD: the repository is on E: (C:\Users\xuzhi\Documents\knc-boinc is a junction to it) and gcc_knc is on C:.
# MSYS2_ARG_CONV_EXCL stops Git Bash rewriting either spelling. A failed probe falls to the Windows spelling, and a
# wrong spelling makes the checker fail to start, which refuses the package.
case $(MSYS2_ARG_CONV_EXCL='*' "${PYTHON:-python}" -c 'import sys; print(sys.platform)' 2>/dev/null) in
    cygwin*) kbranch=/cygdrive/c/Users/xuzhi/Documents/gcc_knc/tools/check_kbranch.py ;;
    *) kbranch=C:/Users/xuzhi/Documents/gcc_knc/tools/check_kbranch.py ;;
esac
for card_file in "$package/milkyway_nbody.mic" "$package"/*.so*; do
    if ! report=$(MSYS2_ARG_CONV_EXCL='*' "${PYTHON:-python}" "$kbranch" "$card_file" 2>&1); then
        printf '%s\n' "$report" >&2
        echo "Refusing package: $card_file failed, or could not run, the S16-78 mask-branch check (output above)" >&2
        exit 1
    fi
done
echo 'PASS: S16-78 mask-branch check (no displacement-0 jknzd/jkzd)'
printf 'Package ready: %s\n' "$package"
