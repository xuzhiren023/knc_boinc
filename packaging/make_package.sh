#!/usr/bin/env bash
# Build only; never install into a live BOINC directory or contact the card.
set -euo pipefail
cd "$(dirname "$0")/.."
export PATH="/c/Users/xuzhi/Documents/gcc_knc/.work/_shared/toolchain/cygwin/bin:$PATH"
mkdir -p build/tmp
export TMPDIR="$PWD/build/tmp" TMP="$PWD/build/tmp" TEMP="$PWD/build/tmp"
# Sources must already have been fetched/patched with scripts/fetch.sh.
profile=release
suffix=
if [[ $# == 1 && $1 == --exact ]]; then
    profile=release-exact
    suffix=-exact
elif [[ $# != 0 ]]; then
    echo 'usage: make_package.sh [--exact]' >&2
    exit 2
fi
bash scripts/build-release.sh "$profile"
make -C mk -j8 knc-wrapper graphics
stage="dist/card$suffix"
bash scripts/package_card.sh "build/s10/card-$profile/milkyway_nbody.mic" "$stage"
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
"${PYTHON:-python}" packaging/check_package.py "$package"
# GCC-KNC S16-78 (2026-11-28): the k1om assembler can encode a short jknzd/jkzd mask branch with displacement 0,
# silently dropping scatter/gather retry lanes (wrong results). Refuse any card file with a flagged site until the
# fixed toolchain is installed and qualified for our release. The checker is GCC-KNC's maintained tool (gcc_knc main,
# read-only); it finds the cross objdump from its checkout's toolchain manifest and runs under Git Bash or Cygwin.
# Its exit status is the contract: 0 clean, 1 flagged sites, 2 error. Anything but 0 refuses the package.
# A relative script path reads the same to Windows and Cygwin Python, from Git Bash or Cygwin bash. Test the file, not
# the directory: the toolchain's Cygwin root has a stray empty /c/Users/... tree. The relative path is plain string
# work on $PWD, so no MSYS argument conversion is involved. Windows paths are case-insensitive and $PWD may spell the
# drive /C/..., so the common prefix is found ignoring case and cut by length.
kbranch_root=/c/Users/xuzhi/Documents/gcc_knc
[[ -f $kbranch_root/tools/check_kbranch.py ]] || kbranch_root=/cygdrive/c/Users/xuzhi/Documents/gcc_knc
kbranch_common=$PWD kbranch=
shopt -s nocasematch
while [[ $kbranch_root/ != "$kbranch_common"/* ]]; do kbranch_common=${kbranch_common%/*} kbranch+=../; done
shopt -u nocasematch
kbranch+=${kbranch_root:${#kbranch_common}+1}/tools/check_kbranch.py
for card_file in "$package/milkyway_nbody.mic" "$package"/*.so*; do
    if ! report=$(MSYS2_ARG_CONV_EXCL='*' "${PYTHON:-python}" "$kbranch" "$card_file" 2>&1); then
        printf '%s\n' "$report" >&2
        echo "Refusing package: $card_file failed, or could not run, the S16-78 mask-branch check (output above)" >&2
        exit 1
    fi
done
echo 'PASS: S16-78 mask-branch check (no displacement-0 jknzd/jkzd)'
printf 'Package ready: %s\n' "$package"
