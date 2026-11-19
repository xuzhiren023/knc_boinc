"""S13-07 acceptance: DF_AHEAD and DF_HOIST bodies and RNG states equal the exact scalar release profile.

Reads the retained x86 generation-only runs (scripts/s13-setup.sh). Set S13_SETUP_CASES to a
space-separated subset while iterating; the default is every case the ticket names."""
import importlib.util
import json
import os
from pathlib import Path
import shutil
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('s13_setup', ROOT / 'scripts/s13-setup.py')
s13 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(s13)
spec = importlib.util.spec_from_file_location('s13_setup_card', ROOT / 'scripts/s13-setup-card.py')
card = importlib.util.module_from_spec(spec)
spec.loader.exec_module(card)
SHORT = ['core-small', 'real-steps', '40k-steps']
CASES = os.environ.get('S13_SETUP_CASES', ' '.join(SHORT + [f'seed-{s}' for s in s13.SEEDS])).split()


def counts(case, variant):
    row = s13.result(case, variant)
    c = row['counts']
    return c['wasted'] / c['evaluated'], c['waves'] / row['bodies']


class Acceptance(unittest.TestCase):
    def test_bodies_and_rng_identical(self):
        for case in CASES:
            with self.subTest(case=case):
                result = s13.compare(case, 'ahead')
                print(result)
                self.assertIn('RNG states identical', result)

    def test_hoisted_kernel_identical(self):
        # DF_HOIST=1: same bodies, and every node block of one generation agrees bit for bit with the S10-09 kernel.
        for case in CASES:
            with self.subTest(case=case):
                result = s13.compare(case, 'hoist')
                print(result)
                self.assertIn('RNG states identical', result)
        row = s13.result('core-small', 'hoist-check', trace='0')
        self.assertGreater(row['hoist_check_blocks'], 2000000)
        self.assertEqual(row['bodies_sha256'], s13.result('core-small', 'exact')['bodies_sha256'])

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

    def test_shipped_builds_print_setup_hashes(self):
        # The shipped program (make program, DF_AHEAD=1 [DF_HOIST=1] SETUP_HASH=1) built for x86 prints the body and
        # generator-state hashes that the card -check jobs compare; they must equal the x86 exact profile's.
        for case in ('core-small', '40k-steps'):
            for variant in ('ahead', 'hoist'):
                with self.subTest(case=case, variant=variant):
                    print(card.check_setup_hash(s13.shipped_log(case, variant), case))


class HarnessGuards(unittest.TestCase):
    """compare() on synthetic dumps: a missing generator trace and a dump from another binary must fail."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(dir=ROOT / 'build/tmp'))
        self.saved = s13.RUNS, s13.B, dict(s13.CASES)
        s13.RUNS, s13.B = self.tmp / 'runs', self.tmp / 'b'
        s13.CASES['tiny'] = ('unused.lua', 'unused.hist', '1', [], 2)
        for variant in ('exact', 'ahead'):
            exe = s13.B / 'x86' / f'{variant}.exe'
            exe.parent.mkdir(parents=True, exist_ok=True)
            exe.write_bytes(variant.encode())
            out = s13.RUNS / 'tiny' / variant
            out.mkdir(parents=True)
            (out / 'initial-bodies.bin').write_bytes(bytes(112))
            (out / 'rng-hash.bin').write_bytes(bytes(16))
            (out / 'provenance.json').write_text(json.dumps(
                dict(binary=exe.name, binary_sha256=s13.sha(exe), trace='hash')))

    def tearDown(self):
        s13.RUNS, s13.B, cases = self.saved
        s13.CASES.clear()
        s13.CASES.update(cases)
        shutil.rmtree(self.tmp)

    def test_synthetic_pair_passes(self):
        self.assertIn('2 RNG states identical', s13.compare('tiny', 'ahead'))

    def test_missing_trace_fails(self):
        (s13.RUNS / 'tiny/ahead/rng-hash.bin').unlink()
        with self.assertRaises(ValueError) as caught:
            s13.compare('tiny', 'ahead')
        self.assertIn('generator trace', str(caught.exception))

    def test_dump_from_other_binary_fails(self):
        (s13.B / 'x86/ahead.exe').write_bytes(b'rebuilt')
        with self.assertRaises(ValueError) as caught:
            s13.compare('tiny', 'ahead')
        self.assertIn('not produced by the current', str(caught.exception))


if __name__ == '__main__':
    unittest.main()
