"""S13-19 round 2, point 3: every versioned undefined symbol (and DT_NEEDED entry) of the card program must resolve
in the shipped runtimes or the card's own glibc/loader, or the package is refused.

Uses dist/milkyway_package-P (autopar: GOMP_knc_*@GOMP_KNC_1.0, ld-linux-k1om.so.2). Replacing its libgomp with the
base runtime root's (gcc-knc-16.2.0, no GOMP_KNC_1.0) must be refused by check_package.py --check-imports.
"""
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
CHECKER = os.environ.get('CHECKER', str(ROOT / 'packaging/check_package.py'))  # red run: the round-1 checker
sys.path.insert(0, str(ROOT / 'packaging'))
from check_package import read_bytes

BASE_LIBGOMP = '/cygdrive/c/Users/xuzhi/Documents/gcc_knc/.work/_shared/gcc-knc-16.2.0/k1om-mpss-linux/lib64/libgomp.so.1'


def run(*args):
    result = subprocess.run([sys.executable, CHECKER, *map(str, args)], cwd=str(ROOT),
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True)
    return result.returncode, result.stdout.strip()


def main():
    package = ROOT / 'dist/milkyway_package-P'
    code, out = run('--check-imports', package)
    assert code == 0 and 'PASS imports' in out, out
    print(out)
    (ROOT / 'build/tmp').mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=str(ROOT / 'build/tmp')) as scratch:
        copy = pathlib.Path(scratch) / 'package'
        shutil.copytree(str(package), str(copy))
        (copy / 'libgomp.so.1').write_bytes(read_bytes(BASE_LIBGOMP))
        code, out = run('--check-imports', copy)
        assert code != 0 and 'GOMP_knc_' in out and 'GOMP_KNC_1.0' in out, out
        print('PASS refused: ' + out.splitlines()[-1][:300])
    print('PASS S13-19 round 2 point 3')


if __name__ == '__main__':
    main()
