"""S13-18 items 3 and B: check_package.py refuses a package built with another compiler or shipping other runtimes,
compares against the config's pinned identity, and refuses a drifted prefix before a build.

Uses the candidate package (default dist/milkyway_package-candidate with build/s13-18/candidate.env, both made by
scripts/build-s13-18.sh) and mutates copies only. CHECKER= selects another checker (the red runs).
"""
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
PACKAGE = pathlib.Path(os.environ.get('PACKAGE', ROOT / 'dist/milkyway_package-candidate'))
CONFIG = pathlib.Path(os.environ.get('CONFIG', ROOT / 'build/s13-18/candidate.env'))
CHECKER = pathlib.Path(os.environ.get('CHECKER', ROOT / 'packaging/check_package.py'))
SHARED = '/cygdrive/c/Users/xuzhi/Documents/gcc_knc/.work/_shared'
STAND_IN = SHARED + '/gcc-knc-16.2.0-ce1f78844d1'
# Installed today at the release path (the reinstalled -4, S15-96's e864b0aea97), not the pinned Nov 19 cc1.
DRIFTED_CC1 = '7f4dd2f1e859bbc5c531802287c5fdd3fc41b5527d8cd72d6a6ac26fe1a59e29'
SHIPPED_CC1 = 'e3b185b2796b6a1d83af565a052d33f127ce0fb6556abf7a832bd37af5c9e4d8'


def run(*args):
    result = subprocess.run([sys.executable, str(CHECKER), *map(str, args)],
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True)
    return result.returncode, result.stdout.strip()


def env_with(scratch, name, **values):
    """CONFIG with some exports appended (later exports win)."""
    text = CONFIG.read_text() + ''.join('export {}={}\n'.format(k, v) for k, v in values.items())
    path = scratch / name
    path.write_text(text)
    return path


def main():
    code, out = run(PACKAGE, '--config', CONFIG)
    assert code == 0, out
    print('PASS candidate package matches its pinned config:\n  ' + out.replace('\n', '\n  '))
    (ROOT / 'build/tmp').mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=str(ROOT / 'build/tmp')) as scratch:
        scratch = pathlib.Path(scratch)
        # Wrong compiler: the named config pins another cc1 than the one that built the package.
        code, out = run(PACKAGE, '--config', env_with(scratch, 'other-cc1.env', KNC_SHA256_CC1=DRIFTED_CC1))
        assert code != 0 and 'compiler.txt does not match' in out and DRIFTED_CC1 in out, out
        print('PASS wrong compiler refused: ' + out)
        # Wrong runtime: the package's libgomp is not the pinned one.
        copy = scratch / 'package'
        shutil.copytree(str(PACKAGE), str(copy))
        sys.path.insert(0, str(ROOT / 'packaging'))
        from check_package import read_bytes
        (copy / 'libgomp.so.1').write_bytes(read_bytes(SHARED + '/gcc-knc-16.2.0/k1om-mpss-linux/lib64/libgomp.so.1'))
        code, out = run(copy, '--config', CONFIG)
        assert code != 0 and 'card runtime libgomp.so.1' in out and 'KNC_SHA256_LIBGOMP' in out, out
        print('PASS wrong runtime refused: ' + out)
    # Pins: the release config pins the shipped Nov 19 compiler, so today's reinstalled prefixes fail before a build.
    code, out = run('--check-pins', ROOT / 'config/release.env')
    assert code != 0 and 'release.env' in out and SHIPPED_CC1 in out and DRIFTED_CC1 in out, out
    print('PASS drifted release prefix refused by the pin check:\n  ' + out.replace('\n', '\n  '))
    # The pin helper prints exactly the block the candidate config carries.
    code, out = run('--pins', STAND_IN, STAND_IN)
    assert code == 0 and out.count('export KNC_') == 10, out
    lines = CONFIG.read_text().splitlines()
    assert all(line in lines for line in out.splitlines()), out
    print('PASS --pins prints the candidate config\'s pin block')
    print('PASS S13-18 package tests (wrong compiler, wrong runtime, drifted pins, pin helper)')


if __name__ == '__main__':
    main()
