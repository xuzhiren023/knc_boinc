"""S13-19 round 3 (lead, 12:02 ET): `s13-19-compare.py identity RESULTS VARIANT --record STATUS` works on a saved
card job. Round 2 had deleted identity() and record() (NameError: name 'record' is not defined). The saved job
(default runs/card/s13-19/L, or SAVED_JOB=<dir>) is copied to a scratch RESULTS directory and recorded there; the
saved job itself is only read (its file hashes are checked unchanged).
"""
import hashlib
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[1]


def digests(directory):
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(directory.iterdir()) if p.is_file()}


def main():
    saved = pathlib.Path(os.environ.get('SAVED_JOB', str(ROOT / 'runs/card/s13-19/L')))
    variant = saved.name
    before = digests(saved)
    (ROOT / 'build/tmp').mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=str(ROOT / 'build/tmp')) as scratch:
        results = pathlib.Path(scratch) / 'results'
        shutil.copytree(str(saved), str(results / variant))
        result = subprocess.run([sys.executable, 'scripts/s13-19-compare.py', 'identity', str(results), variant,
                                 '--record', '0'], cwd=str(ROOT), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                universal_newlines=True)
        print(result.stdout.strip())
        assert result.returncode == 0, 'identity --record failed'
        receipt = json.loads((results / variant / 'receipt.json').read_text())
        assert receipt['identity'] == 'identical' and receipt['validation_exit_code'] == 0, receipt
        print('PASS recorded copy: identity={} variant={} options={}'.format(
            receipt['identity'], receipt['variant'], receipt['build_flags'].get('options')))
    assert digests(saved) == before, 'the saved job changed'
    print('PASS saved job {} unchanged ({} files)'.format(saved.as_posix(), len(before)))
    print('PASS S13-19 round 3: identity --record on a saved job')


if __name__ == '__main__':
    main()
