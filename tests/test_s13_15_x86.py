"""S13-15 acceptance: shareable x86-64 MilkyWay N-body 1.96 build with the exact speed-ups.

Reads the package in dist/milkyway-nbody-x86_64/ and the retained runs in runs/s13-15/ (scripts/s13-15-x86.sh).
Every run is refused unless its provenance names the binary that is built or packaged now.
"""
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import tarfile
import unittest
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / 'dist/milkyway-nbody-x86_64'
RUNS = ROOT / 'runs/s13-15'
spec = importlib.util.spec_from_file_location('x86', ROOT / 'scripts/s13-15-x86.py')
x86 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(x86)
spec = importlib.util.spec_from_file_location('s13_setup', ROOT / 'scripts/s13-setup.py')
s13 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(s13)


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


class Acceptance(unittest.TestCase):
    def test_package_inventory_app_info_and_sums(self):
        listed = {}
        for line in (DIST / 'SHA256SUMS').read_text().splitlines():
            digest, name = line.split('  ', 1)
            listed[name] = digest
        present = {p.relative_to(DIST).as_posix() for p in DIST.rglob('*') if p.is_file()} - {'SHA256SUMS'}
        self.assertEqual(set(listed), present)
        for name, digest in listed.items():
            self.assertEqual(sha(DIST / name), digest, name)
        windows = DIST / 'windows'
        app = ET.parse(windows / 'app_info.xml').getroot()
        version = app.find('app_version')
        self.assertEqual(app.find('app/name').text, 'milkyway_nbody')
        self.assertEqual((version.findtext('app_name'), version.findtext('version_num'), version.findtext('platform'),
                          version.findtext('plan_class')), ('milkyway_nbody', '196', 'windows_x86_64', 'mt'))
        declared = sorted(f.findtext('name') for f in app.findall('file_info'))
        shipped = sorted(p.name for p in windows.iterdir() if p.suffix in ('.exe', '.dll'))
        self.assertEqual(declared, shipped)
        mains = [r.findtext('file_name') for r in version.findall('file_ref') if r.find('main_program') is not None]
        self.assertEqual(mains, [x86.EXE_NAME])
        threads = int(version.findtext('avg_ncpus'))
        self.assertEqual(version.findtext('cmdline'), f'--nthreads {threads}')
        # Every Cygwin DLL the executable imports (transitively) ships beside it.
        self.assertEqual(x86.missing_imports(windows), [])
        for name in ('README.md', 'linux/' + x86.KIT_NAME + '.tar.gz', 'windows/LICENSES/COPYING'):
            self.assertTrue((DIST / name).is_file(), name)

    def test_fake_client_run(self):
        # The packaged exe under the BOINC 8.2.8 fake client: progress, checkpoint, suspend/resume, quit, restart
        # from its checkpoint, completion with boinc_finish, and all eight likelihoods of real-steps exact.
        result = x86.fake_client_result(DIST / 'windows' / x86.EXE_NAME)
        print(result)
        self.assertIn('PASS science', result)

    def test_likelihoods_equal_stock(self):
        for case in x86.STEP_CASES:
            with self.subTest(case=case):
                stock = x86.likelihoods(x86.checked_run('stock', case))
                ours = x86.likelihoods(x86.checked_run('ours', case))
                frozen = x86.likelihoods(ROOT / 'workunits' / case / 'reference.txt')
                self.assertEqual(len(ours), 8)
                self.assertEqual(ours, stock)
                self.assertEqual(stock, frozen)

    def test_initial_bodies_equal_stock(self):
        # The body runs come from capture.exe; it must be the sibling of the build whose stripped copy is shipped.
        record = x86.shipped_is_current_build()
        self.assertEqual(record['capture_exe_sha256'], sha(x86.BINARIES['ours-capture']))
        for case in x86.GEN_CASES:
            with self.subTest(case=case):
                print(x86.compare_bodies(case))
        # S13-07 harness on the same inputs: every body and every dSFMT state of DF_AHEAD+DF_HOIST equals the
        # exact scalar profile, whose 117676 bodies equal the S9-05 stock reference.
        for case in ('40k-steps', 'seed-34086709'):
            with self.subTest(harness=case):
                print(s13.compare(case, 'hoist'))

    def test_linux_kit_builds_and_checks(self):
        # The kit's own build.sh and check.sh, run with the POSIX gcc of Cygwin as a stand-in for Linux.
        record = json.loads((RUNS / 'kit-check/result.json').read_text())
        self.assertEqual(record['kit_sha256'], sha(DIST / 'linux' / (x86.KIT_NAME + '.tar.gz')))
        self.assertEqual(record['exit_code'], 0)
        for profile, directory in (('release', 'release'), ('exact', 'exact'), ('release', 'release-boinc')):
            self.assertIn(f'PASS core-small: all eight likelihoods equal stock 1.96 ({profile} build, {directory},',
                          record['check_output'])
        with tarfile.open(DIST / 'linux' / (x86.KIT_NAME + '.tar.gz')) as kit:
            names = set(kit.getnames())
        for name in ('build.sh', 'check.sh', 'Makefile', 'expected/core-small.txt', 'upstream/COPYING',
                     'upstream/popt/COPYING', 'upstream/lua/COPYRIGHT', 'upstream/dSFMT/LICENSE.txt',
                     'config/boinc/config.h', 'patches/boinc/cygwin-win32.patch'):
            self.assertIn(f'{x86.KIT_NAME}/{name}', names)


if __name__ == '__main__':
    unittest.main()
