"""S13-19 driver check: for every built variant, cc1, cc1plus and (LTO) lto1 actually receive our correctness flags
and the PGO flags, and none of them receives a flag that relaxes floating point (-ffast-math and its parts,
-ffp-contract=fast, -mdaz-ftz, -Ofast, ...). A GCC-KNC -mphinix driver rule once dropped -fprofile-use,
-fno-strict-aliasing and other flags (S17C-58), so the expanded command lines are checked, not assumed.

    python tests/test_s13_19_driver.py [VARIANT ...]     (default: every build/s10/card-release-*/ built by
                                                           scripts/build-s13-19.sh, plus the training build)
Flags come from each build's .build-options (lines 1-2 drivers, 5-7 C, C++ and link flags), so the check runs the
exact driver and flags the build used. DROP_FLAG=<flag> removes that flag from the driver's output first, and
ADD_FLAG=<flag> adds it to every cc1, cc1plus and lto1 line, ADD_LINK_FLAG=<flag> to the non-LTO link's options
(self-tests of the check: the red runs).
"""
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
CYGWIN_BIN = 'C:/Users/xuzhi/Documents/gcc_knc/.work/_shared/toolchain/cygwin/bin'
ENV = dict(os.environ, PATH=CYGWIN_BIN + os.pathsep + os.environ.get('PATH', ''))
CORRECTNESS = ['-fopenmp', '-fno-strict-aliasing', '-ffp-contract=off', '-fno-math-errno']
DROP = os.environ.get('DROP_FLAG')
ADD = os.environ.get('ADD_FLAG')
ADD_LINK = os.environ.get('ADD_LINK_FLAG')  # self-test of the non-LTO link check: added to the link's options
# Flags that let the compiler change floating-point results (round 2). For our correctness flags, any other spelling
# (-ffp-contract=fast or =on, -fstrict-aliasing, -fmath-errno, -fno-openmp) is refused wherever it appears.
RELAXING = re.compile(r'^(-Ofast|-ffast-math|-funsafe-math-optimizations|-fassociative-math|-freciprocal-math|'
                      r'-ffinite-math-only|-fno-signed-zeros|-fno-trapping-math|-fexcess-precision=fast|'
                      r'-fcx-limited-range|-fcx-fortran-rules|-mdaz-ftz|-mrecip(=.*)?|-mfpmath=.*|'
                      r'-fsingle-precision-constant|'
                      # Round 3: x87 precision and IEEE-compliance controls (the card's scalar double is x87).
                      r'-mno-ieee-fp|-mpc(32|64|80)|-f(no-)?float-store|-fexcess-precision=.*|-mno-fancy-math-387|'
                      r'-mfancy-math-387|-mno-80387|-msoft-float)$')
OURS = [(re.compile(r'^-ffp-contract='), '-ffp-contract=off'),
             (re.compile(r'^-f(no-)?strict-aliasing$'), '-fno-strict-aliasing'),
             (re.compile(r'^-f(no-)?math-errno$'), '-fno-math-errno'),
             (re.compile(r'^-f(no-)?openmp$'), '-fopenmp')]


def windows(path):
    match = re.fullmatch(r'/(?:cygdrive/)?([A-Za-z])(/.*)', path)
    return match.group(1).upper() + ':' + match.group(2) + '.exe' if match else path


def driver(program, args, cwd):
    result = subprocess.run([windows(program)] + args, cwd=str(cwd), env=ENV, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, universal_newlines=True, errors='replace')
    if result.returncode != 0:
        raise AssertionError('{} {} failed:\n{}'.format(program, ' '.join(args), result.stdout))
    text = result.stdout
    if ADD:
        text = re.sub(r'(/(?:cc1|cc1plus|lto1)(?:\.exe)?"? )', lambda m: m.group(1) + ADD + ' ', text)
    if ADD_LINK:
        text = re.sub(r"^(COLLECT_GCC_OPTIONS=)", lambda m: m.group(1) + "'" + ADD_LINK + "' ", text, flags=re.M)
    if DROP:
        text = re.sub(r'(?<=\s)["\']?{}["\']?(?=\s)'.format(re.escape(DROP)), '', text)
    return text


def tool_line(text, tool):
    """Tokens of the last command line that runs TOOL (cc1, cc1plus, lto1) in -### or -v output."""
    lines = [line for line in text.splitlines() if re.search(r'/{}(\.exe)?"? '.format(tool), line)]
    assert lines, 'no {} command in driver output:\n{}'.format(tool, text[-2000:])
    return [shlex.split(line) for line in lines]


def relaxed(cmd):
    """Relaxing flags on a tool's command line, and any other spelling of our correctness flags."""
    bad = [t for t in cmd if RELAXING.match(t)]
    for pattern, want in OURS:
        bad += [t for t in cmd if pattern.match(t) and t != want]
    return bad


def expected(cflags):
    want = list(CORRECTNESS)
    if '-fprofile-use' in cflags:
        want += ['-fprofile-use', '-Werror=coverage-mismatch']
    if '-fprofile-generate' in cflags:
        want += ['-fprofile-generate', '-fprofile-update=atomic']
    if '-fno-tree-parallelize-loops' in cflags:
        want += ['-ftree-parallelize-loops=1']
    elif '-mphinix' in cflags:
        want += ['-mknc-adaptive-autopar']
    if '-flto' in cflags:
        want += ['-flto']
    return want


def check(name, build, scratch):
    lines = (build / '.build-options').read_text().splitlines()
    cc, cxx, cflags, cxxflags, ldflags = lines[0], lines[1], lines[4].split(), lines[5].split(), lines[6].split()
    work = scratch / name
    work.mkdir()
    (work / 'probe.c').write_text('#include <math.h>\ndouble probe(double *x, int n)\n{ double s = 0; int i;\n'
                                  '#pragma omp parallel for reduction(+:s)\nfor (i = 0; i < n; i++) s += exp(x[i]);\n'
                                  'return s; }\n')
    (work / 'main.cc').write_text('#include <cmath>\nextern "C" double probe(double *, int);\nextern "C" int main()\n'
                                  '{ double x[4] = {1, 2, 3, 4}; return (int)(probe(x, 4) + std::exp(x[0])); }\n')
    report = []
    for program, flags, source, tool in ((cc, cflags, 'probe.c', 'cc1'), (cxx, cxxflags, 'main.cc', 'cc1plus')):
        cmd = tool_line(driver(program, ['-###'] + flags + ['-c', source], work), tool)[-1]
        missing = [f for f in expected(flags) if f not in cmd]
        assert not missing, '{}: {} does not receive {} from {}'.format(name, tool, missing, ' '.join(flags))
        assert not relaxed(cmd), '{}: {} receives relaxing flags {}'.format(name, tool, relaxed(cmd))
        report.append('{} {}'.format(tool, len(cmd)))
    if '-flto' in cflags:
        # LTO generates the code at link time: compile the probes and link with -v to see lto1's options.
        driver(cc, cflags + ['-c', 'probe.c', '-o', 'probe.o'], work)
        driver(cxx, cxxflags + ['-c', 'main.cc', '-o', 'main.o'], work)
        text = driver(cxx, ldflags + ['-v', 'probe.o', 'main.o', '-lm', '-o', 'probe.mic'], work)
        for cmd in tool_line(text, 'lto1'):
            mode = 'WPA' if any(t.startswith('-fwpa') for t in cmd) else 'LTRANS'
            missing = [f for f in CORRECTNESS + (['-ftree-parallelize-loops=1'] if '-fno-tree-parallelize-loops'
                                                  in cflags else []) if f not in cmd]
            assert not missing, '{}: lto1 ({}) does not receive {}'.format(name, mode, missing)
            assert not relaxed(cmd), '{}: lto1 ({}) receives relaxing flags {}'.format(name, mode, relaxed(cmd))
        report.append('lto1 WPA+LTRANS')
    else:
        text = driver(cxx, ['-###'] + ldflags + ['probe.o', '-o', 'probe.mic'], work)
        collect = [l for l in text.splitlines() if l.startswith('COLLECT_GCC_OPTIONS=')][-1]
        assert "'-fopenmp'" in collect, '{}: link driver lacks -fopenmp: {}'.format(name, collect)
        # Round 3: the link line too (-ffast-math or -mdaz-ftz at link time pulls in crtfastmath.o: FTZ/DAZ on).
        link = shlex.split(collect[len('COLLECT_GCC_OPTIONS='):])
        assert not relaxed(link), '{}: link receives relaxing flags {}'.format(name, relaxed(link))
        report.append('link')
    print('PASS {}: {} carry {}, no relaxing flag'.format(name, ', '.join(report), ' '.join(expected(cflags))))


def main():
    names = sys.argv[1:] or sorted(p.name[len('card-release-'):] for p in (ROOT / 'build/s10').glob('card-release-*')
                                   if (ROOT / 'build/s13-19/card' / p.name[len('card-release-'):]).is_dir()
                                   and not p.name.endswith('-timers')) + ['train']
    (ROOT / 'build/tmp').mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=str(ROOT / 'build/tmp')) as scratch:
        for name in names:
            build = ROOT / ('build/s13-19/train' if name == 'train' else 'build/s10/card-release-' + name)
            check(name, build, Path(scratch))
    print('PASS S13-19 driver check: {} builds'.format(len(names)))


if __name__ == '__main__':
    main()
