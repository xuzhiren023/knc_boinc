"""S13-19 items 1 and 5 (packaging): compiler.txt's build options and flags must match the config used, and an
instrumented (PGO=generate) build is never packaged.

Uses variant A's package and config (dist/milkyway_package-A, build/s13-19/A.env) and the staged training program
(build/s13-19/card/train), all made by scripts/build-s13-19.sh; mutates copies only.
CHECKER= selects another checker (the red run).
"""
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
PACKAGE = pathlib.Path(os.environ.get('PACKAGE', ROOT / 'dist/milkyway_package-A'))
CONFIG = pathlib.Path(os.environ.get('CONFIG', ROOT / 'build/s13-19/A.env'))
TRAIN = ROOT / 'build/s13-19/card/train/milkyway_nbody.mic'
CHECKER = pathlib.Path(os.environ.get('CHECKER', ROOT / 'packaging/check_package.py'))


def run(*args):
    result = subprocess.run([sys.executable, str(CHECKER), *map(str, args)],
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True)
    return result.returncode, result.stdout.strip()


def refused(code, out, *needles):
    assert code != 0 and all(n in out for n in needles), (code, out)
    print('PASS refused: ' + out.splitlines()[-1])


def main():
    code, out = run(PACKAGE, '--config', CONFIG)
    assert code == 0 and 'PASS build flags' in out, out
    print('PASS variant A package: compiler.txt options and flags match its config')
    (ROOT / 'build/tmp').mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=str(ROOT / 'build/tmp')) as scratch:
        scratch = pathlib.Path(scratch)

        def config_with(name, **values):
            path = scratch / name
            path.write_text(CONFIG.read_text() + ''.join('export {}={}\n'.format(k, v) for k, v in values.items()))
            return path

        def package_with(name, edit):
            copy = scratch / name
            shutil.copytree(str(PACKAGE), str(copy))
            text = (copy / 'compiler.txt').read_text()
            (copy / 'compiler.txt').write_text(edit(text), newline='\n')
            return copy

        # The config says LTO=1 but the package was built without it.
        refused(*run(PACKAGE, '--config', config_with('lto.env', LTO=1)), 'options', 'LTO=1')
        # compiler.txt claims PHINIX=1 (options line and flags) for a config without it.
        claimed = package_with('claimed', lambda t: t.replace('PHINIX=0', 'PHINIX=1').replace(
            'cflags=', 'cflags=-mphinix '))
        refused(*run(claimed, '--config', CONFIG), 'options')
        # Flags lost a correctness flag (a driver that drops -ffp-contract=off would record this).
        lost = package_with('lost', lambda t: t.replace('cflags=', 'cflags=-ffp-contract=fast ', 1))
        refused(*run(lost, '--config', CONFIG), 'cflags', '-ffp-contract=fast')
        dropped = package_with('dropped', lambda t: '\n'.join(
            line.replace(' -fno-strict-aliasing', '') if line.startswith('cxxflags=') else line
            for line in t.splitlines()) + '\n')
        refused(*run(dropped, '--config', CONFIG), 'cxxflags lacks -fno-strict-aliasing')
        # A flag the options do not imply (-mphinix with PHINIX=0).
        extra = package_with('extra', lambda t: t.replace('cflags=', 'cflags=-mphinix ', 1))
        refused(*run(extra, '--config', CONFIG), 'cflags carries -mphinix')
        # A package from before S13-19 (no flags lines) is refused: rebuild it.
        old = package_with('old', lambda t: ''.join(l + '\n' for l in t.splitlines() if not l.split('=')[0] in
                                                   ('options', 'cflags', 'cxxflags', 'ldflags')))
        refused(*run(old, '--config', CONFIG), 'options')
        # Instrumented program: the config is refused before a build, and the program is refused in a package.
        refused(*run('--check-options', config_with('train.env', PGO='generate')), 'PGO=generate')
        refused(*run('--check-options', config_with('arcs.env', PGOFLAGS="'-fprofile-arcs -ftest-coverage'")),
                '-fprofile-arcs')
        refused(*run('--check-options', config_with('fast.env', OPTFLAGS="'-O3 -ffast-math'")), '-ffast-math')
        code, out = run('--check-options', CONFIG)
        assert code == 0 and 'PASS options' in out, out
        instrumented = scratch / 'instrumented'
        shutil.copytree(str(PACKAGE), str(instrumented))
        shutil.copyfile(str(TRAIN), str(instrumented / 'milkyway_nbody.mic'))
        refused(*run(instrumented, '--config', CONFIG), 'instrumented')
        # make_package.sh refuses the training config before building anything.
        bash = shutil.which('bash') or 'bash'
        result = subprocess.run([bash, 'packaging/make_package.sh', '--config', str(config_with(
            'train-pkg.env', PGO='generate').relative_to(ROOT)).replace('\\', '/')], cwd=str(ROOT),
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True)
        assert result.returncode != 0 and 'Refusing to build' in result.stdout \
            and 'Built card-release' not in result.stdout, result.stdout
        print('PASS make_package.sh refuses a PGO=generate config before building: '
              + result.stdout.strip().splitlines()[-1])
    print('PASS S13-19 package tests (options/flags match the config, instrumented build refused)')


if __name__ == '__main__':
    main()
