"""Exercise the host gates using independent logs and synthetic downloaded files."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
CASES = ('core-small', 'real-steps', '40k-steps')


class FastValidation(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory(dir=ROOT / 'build/tmp')
        self.addCleanup(scratch.cleanup)
        self.results = Path(scratch.name)
        for variant in ('release', 'fast'):
            job = self.results / variant
            job.mkdir()
            (job / 'receipt.json').write_text(json.dumps(dict(exit_code=0, job_id=variant)))
            for case in CASES:
                shutil.copyfile(ROOT / 'workunits' / case / 'reference.txt', job / f'claude-{case}.log')
            for case, count in [('117676', 110000), ('40k', 40000)]:
                (job / f'claude-{case}.bin').write_bytes(bytes(count * 56))

    def verify(self, variant='fast'):
        return subprocess.run([sys.executable, str(ROOT / 'scripts/s13-fast-compare.py'),
                               str(self.results), variant], capture_output=True, text=True)

    def test_eight_tags_against_frozen_and_peer(self):
        self.assertEqual(self.verify().returncode, 0)
        path = self.results / 'fast/claude-real-steps.log'
        original = path.read_text()
        tag = '<search_likelihood_Momentum>'
        for fault in (original.replace(tag + '-', tag + '-1'), original.split(tag)[0], original + original):
            path.write_text(fault)
            with self.subTest(fault=fault[-80:]):
                self.assertNotEqual(self.verify().returncode, 0)
        # A well-formed shared regression still agrees between builds.
        fault = original.replace(tag + '-', tag + '-1')
        path.write_text(fault)
        (self.results / 'release/claude-real-steps.log').write_text(fault)
        self.assertNotEqual(self.verify().returncode, 0)

    def test_both_downloads_have_expected_size_and_bytes(self):
        self.assertEqual(self.verify('release').returncode, 0)
        for case in ('40k', '117676'):
            path = self.results / 'release' / f'claude-{case}.bin'
            with path.open('r+b') as file:
                file.seek(-1, 2)
                file.write(b'X')
            result = self.verify()
            self.assertNotEqual(result.returncode, 0)
            self.assertIn('body ', result.stderr)
            path.write_bytes(b'')
            (self.results / 'fast' / path.name).write_bytes(b'')
            self.assertNotEqual(self.verify().returncode, 0)
            for variant in ('release', 'fast'):
                (self.results / variant / path.name).write_bytes(bytes((40000 if case == '40k' else 110000) * 56))


if __name__ == '__main__':
    unittest.main()
