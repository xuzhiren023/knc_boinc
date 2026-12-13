"""S13-19 round 3, point 6: card-s13-19.sh timing mode books only an ORDER with at least two A/B pairs as the
comparer pairs runs (consecutive runs 1-2, 3-4, ...): AABB, BBAA, AAAA and ABA are refused before any job directory,
ABBA and ABAB pass the ORDER check."""
import os
import pathlib
import shutil
import subprocess
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[1]


def main():
    bash = shutil.which('bash') or 'bash'
    (ROOT / 'build/tmp').mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=str(ROOT / 'build/tmp')) as scratch:
        results = pathlib.Path(scratch) / 'results'
        for order, ok in (('AABB', False), ('BBAA', False), ('AAAA', False), ('ABA', False), ('ABBA', True),
                          ('ABAB', True)):
            # STAGE_DIR has no variants: an ORDER that passes stops at the staged-variant check, still before booking.
            result = subprocess.run([bash, os.environ.get('CARD_SCRIPT', 'scripts/card-s13-19.sh')], cwd=str(ROOT),
                                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True,
                                    env=dict(os.environ, MODE='timing', VARIANT='L', ORDER=order,
                                             STAGE_DIR=str(pathlib.Path(scratch) / 'nostage'),
                                             RESULTS_DIR=str(results)))
            last = result.stdout.strip().splitlines()[-1]
            assert result.returncode != 0 and not results.exists(), (order, result.stdout)
            assert ('ORDER' in last) != ok, (order, last)
            print('PASS {}: {}'.format(order, last))
    print('PASS S13-19 round 3 point 6')


if __name__ == '__main__':
    main()
