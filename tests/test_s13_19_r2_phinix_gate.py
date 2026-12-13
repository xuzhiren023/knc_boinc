"""S13-19 round 2, point 1: the packaging gate refuses -mphinix without the exp opt-out, and refuses a package
whose math bindings differ from the release reference.

(a) check_package.py --check-options refuses a PHINIX=1 config without NO_BUILTIN containing exp.
(b) check_package.py refuses a PHINIX=1 package whose recorded flags lack -fno-builtin-exp (config consistent).
(c) make_package.sh refuses a config with an S13-19 option set and no BINDING_REFERENCE, before building.
(d) the binding check (scripts/s13-19-symbols.py --program/--reference, as make_package.sh runs it) refuses a
    program whose math call sites differ from the reference's.
Uses dist/milkyway_package-Pn, build/s13-19/Pn.env, build/s13-19/card/{A,L} from scripts/build-s13-19.sh.
"""
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
CHECKER = os.environ.get('CHECKER', str(ROOT / 'packaging/check_package.py'))  # red run: the round-1 checker


def run(*args, script=CHECKER):
    result = subprocess.run([sys.executable, str(script), *map(str, args)], cwd=str(ROOT),
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True)
    return result.returncode, result.stdout.strip()


def refused(code, out, *needles):
    assert code != 0 and all(n in out for n in needles), (code, out[-3000:])
    print('PASS refused: ' + [l for l in out.splitlines() if l.strip()][-1][:200])


def main():
    config = ROOT / 'build/s13-19/Pn.env'
    package = ROOT / 'dist/milkyway_package-Pn'
    (ROOT / 'build/tmp').mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=str(ROOT / 'build/tmp')) as scratch:
        scratch = pathlib.Path(scratch)
        no_exp = scratch / 'Pn-no-exp.env'
        no_exp.write_text(config.read_text() + 'export NO_BUILTIN=\n')
        refused(*run('--check-options', no_exp), 'PHINIX=1', '-fno-builtin-exp')
        copy = scratch / 'package'
        shutil.copytree(str(package), str(copy))
        text = (copy / 'compiler.txt').read_text()
        text = text.replace("NO_BUILTIN=exp", "NO_BUILTIN=").replace(' -fno-builtin-exp', '')
        (copy / 'compiler.txt').write_text(text, newline='\n')
        refused(*run(copy, '--config', no_exp), '-fno-builtin-exp')
        bash = shutil.which('bash') or 'bash'
        result = subprocess.run([bash, 'packaging/make_package.sh', '--config', 'build/s13-19/Pn.env'], cwd=str(ROOT),
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True,
                                env=dict(os.environ, BINDING_REFERENCE=''))
        refused(result.returncode, result.stdout, 'BINDING_REFERENCE')
        assert 'Built card-release' not in result.stdout, result.stdout
    refused(*run('--program', ROOT / 'build/s13-19/card/A', '--reference', ROOT / 'dist/milkyway_package-L',
                 '--name', 'A-against-L', script=ROOT / 'scripts/s13-19-symbols.py'), 'FAIL')
    print('PASS S13-19 round 2 point 1: -mphinix exp opt-out and binding gate')


if __name__ == '__main__':
    main()
