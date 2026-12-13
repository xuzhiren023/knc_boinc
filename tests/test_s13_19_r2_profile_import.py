"""S13-19 round 2, point 6: a failed or partial profile import never leaves a profile behind, and the PGO variants
are built only from a completed import.

(a) s13-19-compare.py's install_profile refuses a corrupt tar (tarfile.ReadError) and a tar with fewer .gcda files
    than pgo-path.env's unit count, leaving the existing profile and no temporary directory; a complete tar is
    installed with its completion marker.
(b) scripts/build-s13-19.sh selects the PGO variants only when the profile carries the marker (S13_19_LIST=1 prints
    the default variant list and exits; PROFILE_DIR names the profile directory).
"""
import importlib.util
import io
import os
import pathlib
import shutil
import subprocess
import sys
import tarfile
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
UNITS = {'a.gcda', 'sub/b.gcda'}  # the training program's instrumented units (round 3: by name)
spec = importlib.util.spec_from_file_location('compare', ROOT / 'scripts/s13-19-compare.py')
compare = importlib.util.module_from_spec(spec)
spec.loader.exec_module(compare)


def tar(path, names):
    with tarfile.open(str(path), 'w') as archive:
        for name in names:
            data = ('counters ' + name).encode()
            info = tarfile.TarInfo(name)
            info.size = len(data)
            archive.addfile(info, io.BytesIO(data))


def refused(call, needle):
    try:
        call()
    except ValueError as exc:
        assert needle in str(exc), exc
        print('PASS refused: {}'.format(exc))
        return
    raise AssertionError('not refused: ' + needle)


def main():
    (ROOT / 'build/tmp').mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=str(ROOT / 'build/tmp')) as scratch:
        scratch = pathlib.Path(scratch)
        train = scratch / 'train'
        for unit in ('a.o', 'sub/b.o'):
            (train / unit).parent.mkdir(parents=True, exist_ok=True)
            (train / unit).write_bytes(b'')
        profile = scratch / 'profile'
        profile.mkdir()
        (profile / 'old.gcda').write_text('old')
        (profile / compare.COMPLETE).write_text('old')
        before = sorted(p.relative_to(scratch).as_posix() for p in scratch.rglob('*'))
        (scratch / 'corrupt.tar').write_bytes(b'not a tar file' * 100)
        refused(lambda: compare.install_profile(scratch / 'corrupt.tar', UNITS, profile, train), 'not a readable tar')
        tar(scratch / 'partial.tar', ['gcda/a.gcda'])
        refused(lambda: compare.install_profile(scratch / 'partial.tar', UNITS, profile, train), '1 of the 2')
        after = sorted(p.relative_to(scratch).as_posix() for p in scratch.rglob('*'))
        assert after == before + ['corrupt.tar', 'partial.tar'] or sorted(after) == sorted(
            before + ['corrupt.tar', 'partial.tar']), (before, after)
        print('PASS failed imports left the previous profile and no temporary directory')
        tar(scratch / 'full.tar', ['gcda/a.gcda', 'gcda/sub/b.gcda'])
        compare.install_profile(scratch / 'full.tar', UNITS, profile, train)
        got = sorted(p.relative_to(profile).as_posix() for p in profile.rglob('*') if p.is_file())
        assert got == sorted([compare.COMPLETE, 'a.gcda', 'sub/b.gcda']), got
        print('PASS complete import installed with its marker: ' + ' '.join(got))
        bash = shutil.which('bash') or 'bash'

        def listed(directory):
            result = subprocess.run([bash, 'scripts/build-s13-19.sh'], cwd=str(ROOT), stdout=subprocess.PIPE,
                                    stderr=subprocess.STDOUT, universal_newlines=True,
                                    env=dict(os.environ, S13_19_LIST='1', PROFILE_DIR=str(directory)))
            assert result.returncode == 0, result.stdout
            return result.stdout.split()
        unmarked = scratch / 'unmarked'
        shutil.copytree(str(profile), str(unmarked))
        (unmarked / compare.COMPLETE).unlink()
        assert 'G' not in listed(unmarked) and 'LG' not in listed(unmarked), listed(unmarked)
        assert {'G', 'LG', 'PnLG', 'PLG'} <= set(listed(profile)), listed(profile)
        print('PASS build-s13-19.sh: PGO variants only with a completed profile ({})'.format(' '.join(listed(profile))))
    print('PASS S13-19 round 2 point 6')


if __name__ == '__main__':
    main()
