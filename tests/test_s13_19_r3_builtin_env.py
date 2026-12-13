"""S13-19 round 3, point 2: (a) -ffreestanding, -fno-hosted and a bare -fno-builtin are builtin changes the config
did not ask for: refused; (b) every card make on the release and S13-19 paths runs through config_make
(scripts/s13-19-build-env.sh), which clears every code-changing ?= variable of mk/Makefile and mk/sources.mk, reads
the config, and passes the S13-19 options and EXTRA_CFLAGS explicitly: nothing exported in the shell leaks in.
"""
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
CHECKER = os.environ.get('CHECKER', str(ROOT / 'packaging/check_package.py'))


def main():
    (ROOT / 'build/tmp').mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=str(ROOT / 'build/tmp')) as scratch:
        for flag in ('-ffreestanding', '-fno-hosted', '-fno-builtin'):
            copy = pathlib.Path(scratch) / flag.strip('-')
            shutil.copytree(str(ROOT / 'dist/milkyway_package-A'), str(copy))
            text = (copy / 'compiler.txt').read_text()
            text = '\n'.join(l + ' ' + flag if l.startswith('cflags=') else l for l in text.splitlines()) + '\n'
            (copy / 'compiler.txt').write_text(text, newline='\n')
            result = subprocess.run([sys.executable, CHECKER, str(copy), '--config', str(ROOT / 'build/s13-19/A.env')],
                                    cwd=str(ROOT), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                    universal_newlines=True)
            assert result.returncode != 0 and flag in result.stdout, (flag, result.stdout[-1500:])
            print('PASS {} refused: {}'.format(flag, result.stdout.strip().splitlines()[-1][:160]))
    helper = ROOT / 'scripts/s13-19-build-env.sh'
    assert helper.is_file(), 'no scripts/s13-19-build-env.sh (config_make)'
    log = ROOT / 'build/tmp/s13-19-r3-env.log'
    script = ('source scripts/s13-19-build-env.sh; '
              'make() { printf "args %s\\n" "$*"; for v in EXTRA_CFLAGS WALK_HOT DF_BATCH PHINIX GEN_PROFILE; do '
              'printf "env %s=%s\\n" "$v" "${!v-unset}"; done; } > "$S13_19_LOG"; '
              'config_make build/s13-19/A.env -C mk TARGET=card program')
    env = dict(os.environ, S13_19_LOG=str(log), EXTRA_CFLAGS='-ffast-math', WALK_HOT='1', PHINIX='1',
               GEN_PROFILE='1', MSYS2_ARG_CONV_EXCL='*')
    result = subprocess.run([shutil.which('bash') or 'bash', '-c', script], cwd=str(ROOT), env=env,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True)
    assert result.returncode == 0, result.stdout
    text = log.read_text()
    for want in ('env EXTRA_CFLAGS=unset', 'env WALK_HOT=unset', 'env GEN_PROFILE=unset', 'env DF_BATCH=1'):
        assert want in text, '{} not in\n{}'.format(want, text)
    args = text.splitlines()[0] + ' '
    for want in (' PHINIX=0 ', ' NO_BUILTIN= ', ' EXTRA_CFLAGS= ', ' PGO= '):
        assert want in args, '{} not in {}'.format(want, args)
    print('PASS config_make: exported EXTRA_CFLAGS, WALK_HOT, GEN_PROFILE, PHINIX do not reach make; config values do')
    for script in ('scripts/build-release.sh', 'scripts/build-s13-19.sh'):
        bare = [l.strip() for l in (ROOT / script).read_text().splitlines()
                if re.search(r'(^|[;(&|]\s*)make -C mk', l) and 'knc-wrapper' not in l]
        assert not bare, '{} still calls make directly: {}'.format(script, bare)
    print('PASS build-release.sh and build-s13-19.sh (release, training, capture) build through config_make')
    print('PASS S13-19 round 3 point 2')


if __name__ == '__main__':
    main()
