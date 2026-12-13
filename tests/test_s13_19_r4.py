"""Round 4 regressions. Run from the repository root after staging the S13-19 baseline."""
import contextlib
import importlib.util
import io
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
STAGE = ROOT / 'build/s13-19/card'
CONFIG = ROOT / 'build/s13-19/A.env'


def module(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


pkg = module('pkg', 'packaging/check_package.py')
symbols = module('symbols', 'scripts/s13-19-symbols.py')
compare = module('compare', 'scripts/s13-19-compare.py')
driver = module('driver', 'tests/test_s13_19_driver.py')


class Round4(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(dir=os.environ.get('S13_TEST_TMP', ROOT / 'build/tmp'))
        self.addCleanup(temp.cleanup)
        self.tmp = Path(temp.name)

    def flags(self, arm):
        return pkg.split_record((STAGE / arm / 'compiler.txt').read_text())[1]

    def test_program_swap(self):
        stage = self.tmp / 'swap'
        shutil.copytree(STAGE / 'A', stage)
        shutil.copyfile(STAGE / 'PL/milkyway_nbody.mic', stage / 'milkyway_nbody.mic')
        with self.assertRaisesRegex(ValueError, 'program|milkyway_nbody.mic'):
            pkg.check_compiler(stage, [p.name for p in stage.glob('*.so*')], CONFIG)
        with self.assertRaisesRegex(ValueError, 'program|milkyway_nbody.mic'):
            pkg.check_reference(stage, CONFIG, self.tmp / 'out')
        shutil.copyfile(STAGE / 'A/milkyway_nbody.mic', stage / 'milkyway_nbody.mic')
        flags = self.flags('A')
        flags['program_sha256'] = pkg.sha256((stage / 'milkyway_nbody.mic').read_bytes())
        pkg.check_program(stage, flags)
        shutil.copyfile(STAGE / 'PL/milkyway_nbody.mic', stage / 'milkyway_nbody.mic')
        with self.assertRaisesRegex(ValueError, 'sha256'):
            pkg.check_program(stage, flags)

    def test_extra_optimization(self):
        config = self.tmp / 'extra.env'
        config.write_text(CONFIG.read_text() + 'export EXTRA_CFLAGS=-O0\n')
        self.assertNotEqual(pkg.options_line(pkg.load_config(CONFIG)), pkg.options_line(pkg.load_config(config)))
        flags = self.flags('A')
        flags['cflags'] += ' -O0'
        with self.assertRaisesRegex(ValueError, '-O0'):
            pkg.check_flags(flags, pkg.load_config(CONFIG), CONFIG)

    def test_crlibm(self):
        header = (ROOT / 'third_party/milkywayathome_client_196/crlibm/crlibm.h').read_text()
        for name in re.findall(r'\b(\w+_r[nduz]|crlibm_init|crlibm_exit)\b', header):
            self.assertRegex(name, symbols.MATH)

    def test_package_math_and_link(self):
        config = self.tmp / 'bad.env'
        config.write_text(CONFIG.read_text() + 'export OPTFLAGS="-O3 -mdaz-ftz"\n')
        with self.assertRaisesRegex(ValueError, '-mdaz-ftz'):
            pkg.check_options(config)
        flags = self.flags('PnL')
        flags['ldflags'] = flags['ldflags'].replace('-fno-tree-parallelize-loops', '')
        with self.assertRaisesRegex(ValueError, 'ldflags.*-fno-tree-parallelize-loops'):
            pkg.check_flags(flags, pkg.load_config(ROOT / 'build/s13-19/PnL.env'), CONFIG)

    def test_profile_copy_overlap(self):
        profile = module('feedback', 'scripts/s13_19_profile.py')
        nested = self.tmp / 'saved'
        nested.mkdir()
        unit = nested / 'a.gcda'
        unit.write_bytes(b'only copy')
        profile.stage(nested, nested)
        for source, destination in ((nested, self.tmp), (self.tmp, nested)):
            with self.assertRaisesRegex(ValueError, 'overlap'):
                profile.stage(source, destination)
        self.assertEqual(unit.read_bytes(), b'only copy')

    def test_missing_feedback_is_fatal(self):
        makefile = (ROOT / 'mk/Makefile').read_text()
        use = re.search(r'^PGO_OPTION_FLAGS := -fprofile-use .*', makefile, re.M).group(0)
        self.assertIn('-Werror=missing-profile', use)

    def test_empty_counter(self):
        (self.tmp / 'a.o').touch()
        with tarfile.open(self.tmp / 'p.tar', 'w') as archive:
            archive.addfile(tarfile.TarInfo('gcda/a.gcda'))
        with self.assertRaisesRegex(ValueError, 'empty'):
            compare.install_profile(self.tmp / 'p.tar', ['a.gcda'], self.tmp / 'p', self.tmp)
        self.assertFalse((self.tmp / 'p').exists())

    def test_make_environment(self):
        result = subprocess.run([shutil.which('bash'), '-c',
            'source scripts/s13-19-build-env.sh; make() { env | grep -E "^(MAKEFLAGS|CFLAGS_DF8)=" || :; }; '
            'config_make build/s13-19/A.env'],
            env=dict(os.environ, MAKEFLAGS='-- WALK_PACKET=0', CFLAGS_DF8='-O0'),
            capture_output=True, text=True, check=True)
        self.assertNotRegex(result.stdout, r'(?m)^(MAKEFLAGS|CFLAGS_DF8)=')

    def test_driver_checks_all_stages(self):
        flags = driver.CORRECTNESS + ['-fprofile-use', '-Werror=coverage-mismatch', '-Werror=missing-profile',
                                      '-fno-builtin-exp', '-mphinix', '-flto']
        opts = self.tmp / '.build-options'
        opts.write_text('\n'.join(['gcc', 'g++', '', ''] + [' '.join(flags)] * 3))
        actual = flags + ['-mknc-adaptive-autopar']
        for stage, drop in [('cc1', '-fno-builtin-exp'), ('cc1plus', '-fno-builtin-exp'),
                            ('WPA', '-fprofile-use'), ('LTRANS', '-mknc-adaptive-autopar')]:
            def output(program, args, cwd):
                def line(tool, phase):
                    return '/bin/' + tool + ' ' + ' '.join(f for f in actual if (phase, f) != (stage, drop))
                if '-v' in args:
                    return line('lto1', 'WPA') + ' -fwpa\n' + line('lto1', 'LTRANS') + ' -fltrans'
                tool = 'cc1' if program == 'gcc' else 'cc1plus'
                return line(tool, tool)
            with patch.object(driver, 'driver', output), self.assertRaisesRegex(AssertionError, drop):
                driver.check(stage, self.tmp, self.tmp)

    def test_capture_serialization(self):
        import struct
        text = self.tmp / 'bodies.txt'
        row = (-0.0, 1.0000000000000002, -1.25, 5e-324, 1.5, 2.0, 1e-19)
        text.write_text(' '.join('%.17g' % x for x in row) + '\n')
        binary = self.tmp / 'bodies.bin'
        compare.convert_capture(text, binary, 1)
        self.assertEqual(binary.read_bytes(), struct.pack('<7d', *row))
        with self.assertRaisesRegex(ValueError, 'rows'):
            compare.convert_capture(text, binary, 2)

    def test_profile_digest(self):
        config = self.tmp / 'use.env'
        config.write_text(CONFIG.read_text() + 'export PGO=use\nexport PGO_PROFILE=' + self.tmp.as_posix() + '\n')
        (self.tmp / 'a.gcda').write_bytes(b'one')
        values = pkg.load_config(config)
        flags = self.flags('A')
        flags.update(options=pkg.options_line(values)[8:], pgo_profile='0' * 64)
        for key in ('cflags', 'cxxflags', 'ldflags'):
            flags[key] += ' -fprofile-use -Werror=coverage-mismatch -Werror=missing-profile'
        with self.assertRaisesRegex(ValueError, 'digest|sha256'):
            pkg.check_flags(flags, values, config)
        flags['pgo_profile'] = pkg.profile_digest(self.tmp)
        pkg.check_flags(flags, values, config)
        (self.tmp / 'a.gcda').write_bytes(b'two')
        with self.assertRaisesRegex(ValueError, 'digest|sha256'):
            pkg.check_flags(flags, values, config)

    def test_lto_pin(self):
        config = self.tmp / 'lto.env'
        baseline = [line for line in CONFIG.read_text().splitlines() if not line.startswith('export KNC_SHA256_LTO1=')]
        config.write_text('\n'.join(baseline + ['export LTO=1', '']))
        with self.assertRaisesRegex(ValueError, 'LTO1'):
            pkg.pinned(config)

    def test_training_prefix(self):
        # The stale stage lacks compiler.txt. Never invoke the card job.
        script = (ROOT / 'scripts/card-s13-19.sh').read_text()
        function = script[script.index('check_staged()'):script.index('case $mode')]
        result = subprocess.run([shutil.which('bash'), '-ec', function +
            '\nprefix=/does/not/exist; check_staged build/s13-19/card/train "$1"', 'bash', str(self.tmp)],
            capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('compiler.txt', result.stdout + result.stderr)

    def test_default_baseline(self):
        script = (ROOT / 'tests/s13-19-default-identity.sh').read_text()
        rev = re.search(r'BASE_REV:-([^}]+)', script).group(1)
        actual = subprocess.check_output(['git', 'rev-parse', rev + ':mk/Makefile'], text=True).strip()
        self.assertEqual(actual, 'b2e7e79aa31d7ec7e3f2110791111e4ad7ade1d2')

    def test_finalization(self):
        ref = (ROOT / 'workunits/40k-steps/reference.txt').read_text()
        for i, arm in enumerate('ABBA'):
            (self.tmp / f'claude-timing-{i}-{arm}.log').write_text(
                ref + f'\n<run_time> 10 </run_time>\nS13_19_WALL {arm} 0 {13 if arm == "A" else 12}\n')
        with contextlib.redirect_stdout(io.StringIO()) as output:
            compare.timing(self.tmp)
        self.assertNotIn('setup', output.getvalue())
        self.assertIn('steps: A median 10.00 s, B median 10.00 s', output.getvalue())

    def test_binding_auto_accept(self):
        def facts(calls, imports=(), vmath=()):
            return dict(sites={'a.c:2': calls}, undefined=set(imports), vmath=list(vmath),
                        profiling=[], needed=[], rpath=[], unreferenced=set())
        base = facts({'exp_rn': 2, 'exp@plt': 1}, ['exp@GLIBC_2.14'])
        for options, target, vmath, passes in [('LTO=1', 'ceil', [], True), ('PGO=use', 'trunc', [], True),
                                               ('LTO=0', 'ceil', [], False), ('PGO=use', 'sqrtf', [], False),
                                               ('LTO=1', 'exp_rd', [], False),
                                               ('LTO=1', 'ceil', ['__knc_vmath_x_8'], False)]:
            mine = facts({'exp_rn': 1, 'exp@plt': 1, target + '@plt': 1},
                         ['exp@GLIBC_2.14', target + '@GLIBC_2.14'], vmath)
            (self.tmp / 'compiler.txt').write_text(f'options={options}\n')
            with patch.object(symbols, 'facts', side_effect=[mine, base]), contextlib.redirect_stdout(io.StringIO()) as out:
                status = symbols.report('custom', self.tmp, STAGE / 'A', 'A', [])
            self.assertEqual(status == 0, passes, out.getvalue())
            if passes:
                self.assertIn('Auto-accepted', out.getvalue())


if __name__ == '__main__':
    unittest.main(verbosity=2)
