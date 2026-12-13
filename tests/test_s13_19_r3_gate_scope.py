"""S13-19 round 3, point 1: binding gate scope.

(a) make_package.sh requires BINDING_REFERENCE for a config whose options differ from its profile's release config
    in ANY option, OPTFLAGS and PGOFLAGS included (refused before building).
(b) check_package.py --check-reference refuses a reference that is the package's own output (or the program being
    checked), one whose compiler.txt does not record the release options, and one built with another KNC_ROOT.
(c) check_flags matches every -fprofile-* spelling (-fprofile-use=DIR on a default build is refused) and
    --check-options refuses profile flags in PGOFLAGS or OPTFLAGS.
Uses dist/milkyway_package-{A,Pn} and build/s13-19/{A,Pn}.env (read-only; copies are mutated).
"""
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
CHECKER = os.environ.get('CHECKER', str(ROOT / 'packaging/check_package.py'))  # red run: the round-2 checker
MAKE_PACKAGE = os.environ.get('MAKE_PACKAGE', 'packaging/make_package.sh')   # red run: the round-2 script


def run(*args):
    result = subprocess.run([sys.executable, CHECKER, *map(str, args)], cwd=str(ROOT), stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, universal_newlines=True)
    return result.returncode, result.stdout.strip()


def refused(code, out, *needles):
    assert code != 0 and all(n in out for n in needles), (code, out[-2500:])
    print('PASS refused: ' + [l for l in out.splitlines() if l.strip()][-1][:220])


def main():
    a_env, pn_env = ROOT / 'build/s13-19/A.env', ROOT / 'build/s13-19/Pn.env'
    (ROOT / 'build/tmp').mkdir(parents=True, exist_ok=True)
    bash = shutil.which('bash') or 'bash'
    with tempfile.TemporaryDirectory(dir=str(ROOT / 'build/tmp')) as scratch:
        scratch = pathlib.Path(scratch)
        rel = scratch.relative_to(ROOT).as_posix()
        for name, extra in (('O2', 'export OPTFLAGS=-O2\n'), ('pgoflags', 'export PGOFLAGS=-fno-tree-vectorize\n')):
            config = scratch / ('r3-' + name + '.env')
            config.write_text(a_env.read_text() + extra)
            result = subprocess.run([bash, MAKE_PACKAGE, '--config', rel + '/' + config.name], cwd=str(ROOT),
                                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True,
                                    env=dict(os.environ, BINDING_REFERENCE=''))
            refused(result.returncode, result.stdout, 'BINDING_REFERENCE')
            assert 'Built card-release' not in result.stdout, result.stdout[-2000:]
        package = ROOT / 'dist/milkyway_package-Pn'
        refused(*run('--check-reference', package, '--config', pn_env, '--package', package), 'own output')
        refused(*run('--check-reference', ROOT / 'dist/milkyway_package-Pn', '--config', pn_env, '--package',
                     ROOT / 'dist/milkyway_package-P'), 'release options')
        other = scratch / 'other-root'
        shutil.copytree(str(ROOT / 'dist/milkyway_package-A'), str(other))
        text = (other / 'compiler.txt').read_text().replace('KNC_ROOT=/cygdrive/e/', 'KNC_ROOT=/cygdrive/x/', 1)
        (other / 'compiler.txt').write_text(text, newline='\n')
        refused(*run('--check-reference', other, '--config', pn_env, '--package', package), 'KNC_ROOT')
        code, out = run('--check-reference', ROOT / 'dist/milkyway_package-A', '--config', pn_env, '--package', package)
        assert code == 0, out
        print(out.splitlines()[-1])
        copy = scratch / 'package'
        shutil.copytree(str(ROOT / 'dist/milkyway_package-A'), str(copy))
        text = (copy / 'compiler.txt').read_text()
        text = '\n'.join(l + ' -fprofile-use=/somewhere' if l.startswith(('cflags=', 'cxxflags=', 'ldflags='))
                         else l for l in text.splitlines()) + '\n'
        (copy / 'compiler.txt').write_text(text, newline='\n')
        refused(*run(copy, '--config', a_env), '-fprofile-use=/somewhere')
        config = scratch / 'r3-profile.env'
        config.write_text(a_env.read_text() + 'export PGOFLAGS=-fprofile-use=/x\n')
        refused(*run('--check-options', config), '-fprofile-use=/x')
    print('PASS S13-19 round 3 point 1')


if __name__ == '__main__':
    main()
