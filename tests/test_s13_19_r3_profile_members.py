"""S13-19 round 3, point 5: the profile import counts distinct normalised targets and accepts only the expected
units: an alias (gcda/./a.gcda beside gcda/a.gcda) is a duplicate and refused, a member outside the expected unit
set is refused, and the profile is left unchanged."""
import importlib.util
import io
import pathlib
import tarfile
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('compare', ROOT / 'scripts/s13-19-compare.py')
compare = importlib.util.module_from_spec(spec)
spec.loader.exec_module(compare)


def tar(path, names):
    with tarfile.open(str(path), 'w') as archive:
        for name in names:
            info = tarfile.TarInfo(name)
            info.size = 4
            archive.addfile(info, io.BytesIO(b'data'))


def main():
    (ROOT / 'build/tmp').mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=str(ROOT / 'build/tmp')) as scratch:
        scratch = pathlib.Path(scratch)
        train = scratch / 'train'
        for unit in ('a.o', 'sub/b.o', 'extra.o'):
            (train / unit).parent.mkdir(parents=True, exist_ok=True)
            (train / unit).write_bytes(b'')
        profile = scratch / 'profile'
        expected = {'a.gcda', 'sub/b.gcda'}
        for name, members, needle in (('alias', ['gcda/a.gcda', 'gcda/./a.gcda'], 'twice'),
                                      ('outside', ['gcda/a.gcda', 'gcda/extra.gcda'], 'not an instrumented unit')):
            tar(scratch / (name + '.tar'), members)
            try:
                compare.install_profile(scratch / (name + '.tar'), expected, profile, train)
            except ValueError as exc:
                assert needle in str(exc), exc
                assert not profile.exists() and [p.name for p in scratch.iterdir() if 'import' in p.name] == []
                print('PASS {} refused: {}'.format(name, exc))
                continue
            raise AssertionError(name + ' was imported')
        tar(scratch / 'ok.tar', ['gcda/./a.gcda', 'gcda/sub/b.gcda'])
        compare.install_profile(scratch / 'ok.tar', expected, profile, train)
        print('PASS the expected units import (normalised paths)')
    print('PASS S13-19 round 3 point 5')


if __name__ == '__main__':
    main()
