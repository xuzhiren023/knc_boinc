"""S13-19 round 2, point 2: the -fno-builtin-* set in compiler.txt must equal the config's NO_BUILTIN exactly, and
an S13-19 option exported in the shell cannot leak into a release build (build-release.sh passes every option to
make explicitly from the config).
"""
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
CHECKER = os.environ.get('CHECKER', str(ROOT / 'packaging/check_package.py'))  # red run: the round-1 checker


def main():
    package, config = ROOT / 'dist/milkyway_package-A', ROOT / 'build/s13-19/A.env'
    (ROOT / 'build/tmp').mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=str(ROOT / 'build/tmp')) as scratch:
        copy = pathlib.Path(scratch) / 'package'
        shutil.copytree(str(package), str(copy))
        text = (copy / 'compiler.txt').read_text()
        text = '\n'.join(l + ' -fno-builtin-log' if l.startswith(('cflags=', 'cxxflags=')) else l
                         for l in text.splitlines()) + '\n'
        (copy / 'compiler.txt').write_text(text, newline='\n')
        result = subprocess.run([sys.executable, CHECKER, str(copy), '--config', str(config)],
                                cwd=str(ROOT), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True)
        assert result.returncode != 0 and '-fno-builtin-log' in result.stdout, result.stdout
        print('PASS unrequested -fno-builtin-log refused: ' + result.stdout.strip().splitlines()[-1])
    # Shell exports must not reach make: build-release.sh's first make line names every option from the config.
    # A copy of A.env under its own name, so build-release.sh's log goes to build/s10/card-release-s13-19-leak, not A's.
    (ROOT / 'build/tmp/s13-19-leak.env').write_text((ROOT / 'build/s13-19/A.env').read_text())
    log = ROOT / 'build/tmp/s13-19-env-leak.log'
    log.write_text('')
    script = ('make() { printf "make %s\\n" "$*" >> "$S13_19_MAKE_LOG"; return 1; }; export -f make; '
              'bash "${BUILD_RELEASE:-scripts/build-release.sh}" release build/tmp/s13-19-leak.env')  # BUILD_RELEASE: red run
    env = dict(os.environ, S13_19_MAKE_LOG=str(log), PHINIX='1', NO_BUILTIN='exp', LTO='1', PGO='use',
               PGO_PROFILE='nowhere', PHINIX_AUTOPAR='0')
    subprocess.run([shutil.which('bash') or 'bash', '-c', script], cwd=str(ROOT), env=env,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    line = log.read_text().splitlines()[0]
    for want in (' PHINIX=0 ', ' PHINIX_AUTOPAR=1 ', ' LTO=0 ', ' PGO= ', ' PGO_PROFILE= ', ' NO_BUILTIN= '):
        assert want in line + ' ', 'exported option leaked: {} not in {}'.format(want.strip(), line)
    print('PASS exported PHINIX/LTO/PGO/NO_BUILTIN do not leak: ' + line)
    print('PASS S13-19 round 2 point 2')


if __name__ == '__main__':
    main()
