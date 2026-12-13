"""S13-19 round 2, point 9: (a) the timing verdict needs at least two A/B pairs; (b) card-s13-19.sh (CARD_SCRIPT=<file>: the script under test) validates its
inputs before creating a job directory (train and timing modes).
"""
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
LOG = ROOT / 'runs/card/s13-18/candidate/claude-40k-steps.log'
if not LOG.is_file():
    LOG = pathlib.Path('E:/knc-boinc/runs/card/s13-18/candidate/claude-40k-steps.log')


def fake(job, order):
    job.mkdir()
    for i, arm in enumerate(order, 1):
        wall, steps = (68.0, 5.0) if arm == 'A' else (66.0, 4.8)
        (job / 'claude-timing-{}-{}.log'.format(i, arm)).write_text(
            LOG.read_text() + '<run_time> {} </run_time>\nS13_19_WALL {} 100.00 {:.2f}\n'.format(steps, arm, 100 + wall))


def main():
    (ROOT / 'build/tmp').mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=str(ROOT / 'build/tmp')) as scratch:
        scratch = pathlib.Path(scratch)
        fake(scratch / 'one', 'AB')
        result = subprocess.run([sys.executable, 'scripts/s13-19-compare.py', 'timing', str(scratch / 'one')],
                                cwd=str(ROOT), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True)
        assert 'gain exceeds pair spread' not in result.stdout and 'at least two' in result.stdout, result.stdout
        print('PASS one A/B pair: no gain verdict ({})'.format(
            [l for l in result.stdout.splitlines() if 'steps' in l and 'median' in l][0][-60:]))
        fake(scratch / 'two', 'ABBA')
        result = subprocess.run([sys.executable, 'scripts/s13-19-compare.py', 'timing', str(scratch / 'two')],
                                cwd=str(ROOT), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True)
        assert result.returncode == 0 and 'gain exceeds pair spread' in result.stdout, result.stdout
        print('PASS two A/B pairs: verdict given')
        results = scratch / 'results'
        bash = shutil.which('bash') or 'bash'
        for env in (dict(MODE='timing', VARIANT='NoSuchVariant'), dict(MODE='timing', VARIANT='A', ORDER='AXB'),
                    dict(MODE='train', STAGE_DIR=str(scratch / 'no-stage'))):
            result = subprocess.run([bash, os.environ.get('CARD_SCRIPT', 'scripts/card-s13-19.sh')], cwd=str(ROOT), stdout=subprocess.PIPE,
                                    stderr=subprocess.STDOUT, universal_newlines=True,
                                    env=dict(os.environ, RESULTS_DIR=str(results), PYTHON=sys.executable, **env))
            made = sorted(p.name for p in results.iterdir()) if results.is_dir() else []
            assert result.returncode != 0 and not made, (env, result.stdout, made)
            print('PASS {} refused before any job directory: {}'.format(env, result.stdout.strip().splitlines()[-1]))
    print('PASS S13-19 round 2 point 9')


if __name__ == '__main__':
    main()
