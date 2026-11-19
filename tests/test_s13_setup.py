"""S13-07 acceptance: DF_AHEAD and DF_HOIST bodies and RNG states equal the exact scalar release profile.

Reads the retained x86 generation-only runs (scripts/s13-setup.sh). Set S13_SETUP_CASES to a
space-separated subset while iterating; the default is every case the ticket names."""
import importlib.util
import json
import os
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('s13_setup', ROOT / 'scripts/s13-setup.py')
s13 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(s13)
SHORT = ['core-small', 'real-steps', '40k-steps']
CASES = os.environ.get('S13_SETUP_CASES', ' '.join(SHORT + [f'seed-{s}' for s in s13.SEEDS])).split()


def counts(case, variant):
    row = json.loads((s13.B / 'results' / f'{case}-{variant}.json').read_text())
    c = row['counts']
    return c['wasted'] / c['evaluated'], c['waves'] / row['bodies']


class Acceptance(unittest.TestCase):
    def test_bodies_and_rng_identical(self):
        for case in CASES:
            with self.subTest(case=case):
                print(s13.compare(case, 'ahead'))

    def test_hoisted_kernel_identical(self):
        # DF_HOIST=1: same bodies, and every node block of one generation agrees bit for bit with the S10-09 kernel.
        for case in CASES:
            with self.subTest(case=case):
                print(s13.compare(case, 'hoist'))
        row = json.loads((s13.B / 'results' / 'core-small-hoist-check-notrace.json').read_text())
        self.assertGreater(row['hoist_check_blocks'], 2000000)
        self.assertEqual(row['bodies_sha256'], json.loads((s13.B / 'results' / 'core-small-exact.json').read_text())['bodies_sha256'])

    def test_fault_is_detected(self):
        # The memo key of the fault build ignores the radius.
        with self.assertRaises(ValueError) as caught:
            s13.compare('core-small', 'fault')
        self.assertIn('first differing body', str(caught.exception))

    def test_less_waste_and_fewer_waves_than_batch(self):
        for case in [c for c in CASES if c in ('core-small', 'real-steps')]:
            with self.subTest(case=case):
                (waste, waves), (old_waste, old_waves) = counts(case, 'ahead'), counts(case, 'batch')
                self.assertLess(waste, old_waste)
                self.assertLess(waves, old_waves)


if __name__ == '__main__':
    unittest.main()
