"""S13-15 shareable x86-64 build: sources, runs, comparisons, kit and package. Invoke through s13-15-x86.sh.

Binaries (build/s13-15/):
  x86-stock/capture.exe       pristine pinned 1.96 + the three Cygwin portability patches, upstream defaults (-O2),
                              with the test-only S8 capture hooks in nbody_mixeddwarf.c (generation time, body dump)
  x86-ours/milkyway_nbody.exe the shipped program: release options for x86 (config/release.env, WALK_PACKET=0),
                              BOINC 8.2.8 API (BOINC_APP=1); packaged as EXE_NAME
  x86-ours/capture.exe        the same objects and flags with the same capture hooks
Runs go to runs/s13-15/<binary>/<case>/ with provenance.json (binary SHA-256, argv, wall seconds).
Host load: OMP_NUM_THREADS=8, one run at a time.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
import tarfile
import time

ROOT = Path(__file__).resolve().parents[1]
B = ROOT / 'build/s13-15'
RUNS = ROOT / 'runs/s13-15'
DIST = ROOT / 'dist/milkyway-nbody-x86_64'
UPSTREAM = ROOT / 'third_party/milkywayathome_client_196'
PIN = '1e640779f1cabf88aaa49e4db569cfe7e09016c4'
BOINC_PIN = '0bb9686b9ea2cb26e342c715026d8059fa58b922'
GIT = os.environ.get('GIT', 'C:/Program Files/Git/cmd/git.exe')
CYGBIN = Path('C:/Users/xuzhi/Documents/gcc_knc/.work/_shared/toolchain/cygwin/bin')
VECMATH = Path('C:/Users/xuzhi/Documents/gcc_knc/contrib/knc-vecmath')
GCC_RUNTIME_EXCEPTION = Path('C:/Users/xuzhi/Documents/gcc_knc/.work/_shared/gcc/COPYING.RUNTIME')   # GCC source tree
S10_HOST_VMATH = Path('C:/Users/xuzhi/Documents/gcc_knc/.work/_shared/S10-02/host/libknc_vmath.a')
EXE_NAME = 'milkyway_nbody_1.96_x86_64_exact_fast.exe'
KIT_NAME = 'milkyway-nbody-1.96-exact-fast-src'
THREADS = 8
APP_THREADS = 8
PORTABILITY = ('popt-cygwin.patch', 'crlibm-config-path.patch', 'nbody-king-const.patch')
ARGS = '4.90652 1 0.386382 0.20556 1.74668 0.0420765 46.125 15.623 -215.279 114.242 181.825 353270 1.21041 2.87629'.split()
ARGS40 = '4.3299 1 0.122833 0.421507 2.68263 0.00869636 45.7938 15.7276 -214.591 108.515 182.023 348831 2.33257 2.38195'.split()
HIST = 'workunits/core-small/OCS_data_2025_north_194.hist'
HIST40 = 'workunits/40k/OCS_data_2025_north_194.hist'
# case: (lua, histogram, seed, parameters, bodies)
CASES = {
    'core-small': ('workunits/core-small/params.lua', HIST, '65477096', ARGS, 4000),
    'real-steps': ('workunits/real-steps/params.lua', HIST, '65477096', ARGS, 20000),
    '40k-steps': ('workunits/40k-steps/params.lua', HIST40, '133385385', ARGS40, 40000),
    '40k': ('workunits/40k/params.lua', HIST40, '133385385', ARGS40, 40000),
    '117676': ('workunits/117676/params.lua', HIST, '65477096', ARGS, 110000),
}
STEP_CASES = ('core-small', 'real-steps', '40k-steps')
GEN_CASES = ('40k', '117676')
FAKE_CASE = 'real-steps'   # 128 steps: long enough to quit at the first checkpoint and resume
S9_05 = 'd09e23bcd50852add7f7bea4f8c9e68f6d18e4d39b2a302503d4bceaad23209f'
BINARIES = {
    'stock': B / 'x86-stock/capture.exe',
    'stock-plain': B / 'x86-stock/milkyway_nbody.exe',
    'ours': DIST / 'windows' / EXE_NAME,
    'ours-capture': B / 'x86-ours/capture.exe',
    'ours-packet': B / 'x86-ours-packet/milkyway_nbody.exe',
}
TAG = re.compile(r'<(search_likelihood\w*)>([^<>]+)</\1>')
TAGS = {'search_likelihood' + s for s in ('', '_EMD', '_Mass', '_Beta', '_BetaAvg', '_VelAvg', '_Dist', '_Momentum')}
VMATH_FILES = ('libknc_vmath/knc_vmath.h', 'libknc_vmath/vmath_entry.h', 'libknc_vmath/vmath_exp.c',
               'libknc_vmath/vmath_pow.c',
               'native/translation/math_algorithms/e_width_experiment/e_algorithms.h',
               'native/translation/math_algorithms/e_width_experiment/e_exp.c',
               'native/translation/math_algorithms/pow_e8/pow_e8.c',
               'native/translation/math_algorithms/pow_e8/pow_e8.h',
               'native/translation/math_algorithms/pow_e8/upstream/LICENSE',
               'native/translation/math_algorithms/pow_e8/upstream/pow_log_data.c',
               'native/upstream/arm-optimized-routines-v26.01-dp/LICENSE',
               'native/upstream/arm-optimized-routines-v26.01-dp/math/exp_data.c',
               'native/upstream/arm-optimized-routines-v26.01-dp/math/log_data.c',
               'native/upstream/arm-optimized-routines-v26.01-dp/math/math_config.h',
               'PROVENANCE.md')
VMATH_UNITS = ('libknc_vmath/vmath_exp.c', 'libknc_vmath/vmath_pow.c',
               'native/upstream/arm-optimized-routines-v26.01-dp/math/exp_data.c',
               'native/upstream/arm-optimized-routines-v26.01-dp/math/log_data.c',
               'native/translation/math_algorithms/pow_e8/upstream/pow_log_data.c')
# tools/knc_vmath.py LIB_FLAGS (host), relative to the vmath root.
VMATH_FLAGS = ('-std=gnu11 -O2 -Wall -Ilibknc_vmath -Inative/upstream/arm-optimized-routines-v26.01-dp/math '
               '-Inative/translation/math_algorithms/e_width_experiment -Inative/translation/math_algorithms/pow_e8')


def sha(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def hook(text, pairs):
    for anchor, replacement in pairs:
        if text.count(anchor) != 1:
            raise ValueError(f'expected one occurrence of {anchor!r}')
        text = text.replace(anchor, replacement)
    return text


def write_changed(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    data = data if isinstance(data, bytes) else data.encode()
    if not path.exists() or path.read_bytes() != data:
        path.write_bytes(data)


def git(*args, **kw):
    return subprocess.run([GIT, '-c', 'safe.directory=*', '-c', 'core.autocrlf=false', '-C', str(UPSTREAM)] + list(args), check=True, **kw)


def capture_source(text):
    """The same two test-only hooks in the pristine and the patched generator."""
    return hook(text, [
        ('#include "nbody_king_model.h"', '#include "nbody_king_model.h"\n#include "quad_capture.h"'),
        ('        unsigned int i = 0;', '        unsigned int i = 0;\n        double s1515_start = s8_capture_start();'),
        ('        /* pushing the bodies */',
         '        s8_capture_end(s1515_start,nbody,x,y,z,vx,vy,vz,masses);\n        /* pushing the bodies */'),
    ])


def stock_source():
    """Pristine pinned 1.96 (git archive of the pinned commit), plus the three Cygwin portability patches."""
    dest = B / 'stock-src'
    if git('rev-parse', 'HEAD', capture_output=True, text=True).stdout.strip() != PIN:
        sys.exit('third_party clone is not at the pinned 1.96 commit')
    if dest.exists():
        shutil.rmtree(dest)
    dest.mkdir(parents=True)
    archive = B / 'stock-src.tar'
    git('archive', '--format=tar', '-o', str(archive), PIN, 'nbody', 'milkyway', 'lua', 'popt', 'dSFMT', 'crlibm', 'COPYING')
    with tarfile.open(archive) as t:
        t.extractall(dest, filter='tar')
    for name in PORTABILITY:
        subprocess.run([str(CYGBIN / 'patch'), '-d', str(dest), '-p1', '--batch', '--forward', '-i',
                        str(ROOT / 'patches' / name)], check=True)
    write_changed(B / 'stock-mixeddwarf-capture.c', capture_source((dest / 'nbody/src/nbody_mixeddwarf.c').read_text()))
    write_changed(B / 'ours-mixeddwarf-capture.c', capture_source((UPSTREAM / 'nbody/src/nbody_mixeddwarf.c').read_text()))
    print(f'stock source: {dest} (pinned {PIN[:12]} + {", ".join(PORTABILITY)})')


def vmath_build(out):
    """The two vector-math members the release uses (exp, pow) and their tables, from the kit's vmath copy."""
    src = B / 'kit-vmath'
    for name in VMATH_FILES:
        write_changed(src / name, (VECMATH / name).read_bytes())
    out = out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    objects = []
    for unit in VMATH_UNITS:
        obj = out / (Path(unit).stem + '.o')
        subprocess.run([str(CYGBIN / 'gcc')] + VMATH_FLAGS.split() + ['-c', unit, '-o', str(obj)], cwd=src, check=True,
                       stderr=subprocess.DEVNULL)
        objects.append(obj)
    # Byte-identical to the members of the S10-02 host archive that S13-07 validated.
    ref = out / 'ref'
    ref.mkdir(exist_ok=True)
    subprocess.run([str(CYGBIN / 'ar'), 'x', str(S10_HOST_VMATH)], cwd=ref, check=True)
    for obj in objects:
        if obj.read_bytes() != (ref / obj.name).read_bytes():
            sys.exit(f'FAIL {obj.name} differs from the S10-02 host archive member')
    lib = out / 'libknc_vmath_x86.a'
    lib.unlink(missing_ok=True)
    subprocess.run([str(CYGBIN / 'ar'), 'rcs', str(lib)] + [str(o) for o in objects], check=True)
    print(f'PASS vmath: {len(objects)} objects byte-identical to the S10-02 host archive members; {lib}')


# ---------------------------------------------------------------- runs

def run(binary, case, mode='full'):
    """mode full: whole run; gen: generation only (capture binaries); repN: another full run for the timing spread."""
    lua, hist, seed, args, bodies = CASES[case]
    exe = BINARIES[binary]
    out = RUNS / binary / {'full': case, 'gen': f'gen-{case}'}.get(mode, f'{case}-{mode}')
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    env = dict(os.environ, OMP_NUM_THREADS=str(THREADS), OMP_DYNAMIC='FALSE')
    for name in ('GOMP_CPU_AFFINITY', 'OMP_PLACES', 'OMP_PROC_BIND', 'KNC_WRAPPER_FILES', 'S8_GENERATION_ONLY',
                 'S8_INITIAL_BODIES', 'OMP_THREAD_LIMIT'):
        env.pop(name, None)
    if binary in ('stock', 'ours-capture'):
        env['S8_INITIAL_BODIES'] = str(out / 'initial-bodies.bin')
    if mode == 'gen':
        env['S8_GENERATION_ONLY'] = '1'
    binary_sha256 = sha(exe)
    cmd = [str(exe), '-f', str(ROOT / lua), '-h', str(ROOT / hist), '--seed', seed, '--nthreads', str(THREADS),
           '--ignore-checkpoint', '--checkpoint-interval=-1', '-np', '14', '-p'] + args
    start = time.monotonic()
    with (out / 'stdout.txt').open('w') as so, (out / 'process-stderr.txt').open('w') as se:
        code = subprocess.run(cmd, cwd=out, env=env, stdout=so, stderr=se).returncode
    wall = time.monotonic() - start
    # BOINC builds redirect stderr to the slot's stderr.txt; the standalone stock build writes the process stream.
    if not (out / 'stderr.txt').exists():
        shutil.copyfile(out / 'process-stderr.txt', out / 'stderr.txt')
    text = (out / 'stderr.txt').read_text(errors='replace')
    generation = re.search(r'S8_GENERATION_SECONDS=([\d.]+)', text)
    record = dict(binary=binary, binary_path=str(exe.relative_to(ROOT)), binary_sha256=binary_sha256, case=case,
                  mode=mode, argv=cmd, threads=THREADS, exit_code=code, wall_seconds=round(wall, 3),
                  generation_seconds=float(generation[1]) if generation else None)
    if (out / 'initial-bodies.bin').exists():
        record['bodies_sha256'] = sha(out / 'initial-bodies.bin')
    if sha(exe) != binary_sha256:
        sys.exit(f'FAIL {binary}/{case}: binary changed during the run')
    (out / 'provenance.json').write_text(json.dumps(record, indent=1) + '\n')
    gen = f', generation {record["generation_seconds"]:.2f} s' if generation else ''
    print(f'{binary} {case} {mode}: exit {code}, wall {wall:.2f} s{gen}', flush=True)
    if code:
        sys.exit(f'FAIL {binary}/{case}: exit {code}\n{text[-2000:]}')


def checked_run(binary, case, mode='full'):
    """The stderr capture of a retained run, refused unless the binary built or packaged now produced it."""
    out = RUNS / binary / (case if mode == 'full' else f'gen-{case}')
    record = json.loads((out / 'provenance.json').read_text())
    if record['binary_sha256'] != sha(BINARIES[binary]):
        raise ValueError(f'{out}: not produced by the current {BINARIES[binary].name}')
    if record['exit_code'] != 0 or record['threads'] != THREADS:
        raise ValueError(f'{out}: exit {record["exit_code"]}, threads {record["threads"]}')
    return out / 'stderr.txt'


def likelihoods(path):
    pairs = TAG.findall(Path(path).read_text(errors='replace'))
    values = dict(pairs)
    if len(pairs) != 8 or values.keys() != TAGS:
        raise ValueError(f'{path}: expected eight distinct likelihood tags')
    return values


def compare_bodies(case):
    sys.path.insert(0, str(ROOT / 'tests'))
    from compare_initial_bodies import compare
    bodies = CASES[case][4]
    paths = []
    for binary in ('stock', 'ours-capture'):
        paths.append(checked_run(binary, case, 'gen').parent / 'initial-bodies.bin')
    digest = compare(paths[0], paths[1], bodies, reference=(case == '117676'))
    extra = ' (= S9-05 reference)' if case == '117676' else ''
    return f'PASS {case}: {bodies} initial bodies byte-identical to pristine stock 1.96, SHA-256 {digest}{extra}'


def fake_client(exe):
    """Slot layout as the client makes it: soft links to project files, init_data.xml from the fake client."""
    out = RUNS / 'fake-client'
    if out.exists():
        shutil.rmtree(out)
    project = out / 'slot/project'
    project.mkdir(parents=True)
    lua, hist, seed, args, _ = CASES[FAKE_CASE]
    shutil.copyfile(ROOT / lua, project / 'EMD_v196_real_steps.lua')
    shutil.copyfile(ROOT / hist, project / 'OCS_data_2025_north_194.hist')
    for logical, physical in (('nbody_parameters.lua', 'EMD_v196_real_steps.lua'),
                              ('histogram.txt', 'OCS_data_2025_north_194.hist')):
        (out / 'slot' / logical).write_text(f'<soft_link>project/{physical}</soft_link>\n')
    # Workunit command line, then the app version's (app_info.xml) command line.
    task = (f'-f nbody_parameters.lua -h histogram.txt --seed {seed} -np 14 -p ' + ' '.join(args)
            + f' --nthreads {APP_THREADS}')
    env = dict(os.environ, KNC_TASK_ARGS=task, OMP_DYNAMIC='FALSE')
    for name in ('OMP_NUM_THREADS', 'KNC_WRAPPER_FILES', 'S8_GENERATION_ONLY', 'S8_INITIAL_BODIES'):
        env.pop(name, None)
    # The fake client is itself a Cygwin program and needs the toolchain's DLLs on PATH; the app loads the
    # packaged DLLs beside it (Windows searches the executable's directory first).
    client = ROOT / 'build/boinc/boinc_fake_client.exe'
    start = time.monotonic()
    result = subprocess.run([str(client), str(exe.resolve()), 'local', 'science'], cwd=out / 'slot', env=env,
                            capture_output=True, text=True)
    record = dict(exe=str(exe.relative_to(ROOT)), exe_sha256=sha(exe), client_sha256=sha(client), task=task,
                  exit_code=result.returncode, stdout=result.stdout, stderr=result.stderr,
                  wall_seconds=round(time.monotonic() - start, 1))
    (out / 'result.json').write_text(json.dumps(record, indent=1) + '\n')
    print(result.stdout + result.stderr, end='')
    print(fake_client_result(exe))


def fake_client_result(exe):
    out = RUNS / 'fake-client'
    record = json.loads((out / 'result.json').read_text())
    if record['exe_sha256'] != sha(exe):
        raise ValueError('fake-client run was not made with the packaged executable')
    if record['exit_code'] != 0 or 'PASS science' not in record['stdout']:
        raise ValueError(f'fake client failed: {record["stdout"]} {record["stderr"]}')
    got = likelihoods(out / 'slot/stderr.txt')
    if got != likelihoods(ROOT / 'workunits' / FAKE_CASE / 'reference.txt'):
        raise ValueError(f'fake-client likelihoods differ from the {FAKE_CASE} stock reference')
    threads = re.findall(r'Using OpenMP (\d+) max threads', (out / 'slot/stderr.txt').read_text(errors='replace'))
    return (record['stdout'].strip() + f'; eight likelihoods equal the {FAKE_CASE} stock reference; '
            f'OpenMP threads reported {sorted(set(threads))}')


# ---------------------------------------------------------------- package

def missing_imports(directory):
    directory = Path(directory)
    pending = [p for p in directory.iterdir() if p.suffix in ('.exe', '.dll')]
    seen, missing = set(), []
    while pending:
        f = pending.pop()
        if f.name in seen:
            continue
        seen.add(f.name)
        dump = subprocess.run([str(CYGBIN / 'objdump'), '-p', str(f)], capture_output=True, text=True, check=True).stdout
        for dll in re.findall(r'DLL Name: (cyg\S+\.dll)', dump):
            if (directory / dll).exists():
                pending.append(directory / dll)
            else:
                missing.append(dll)
    return sorted(set(missing))


def app_info(names, main=EXE_NAME, platform='windows_x86_64'):
    lines = ['<app_info>', '  <app>', '    <name>milkyway_nbody</name>', '  </app>']
    for name in names:
        lines += ['  <file_info>', f'    <name>{name}</name>'] + (['    <executable/>'] if name == main else []) + [
            '  </file_info>']
    lines += ['  <app_version>', '    <app_name>milkyway_nbody</app_name>', '    <version_num>196</version_num>',
              f'    <platform>{platform}</platform>', '    <plan_class>mt</plan_class>',
              f'    <avg_ncpus>{APP_THREADS}</avg_ncpus>', f'    <max_ncpus>{APP_THREADS}</max_ncpus>',
              f'    <cmdline>--nthreads {APP_THREADS}</cmdline>']
    for name in names:
        lines += ['    <file_ref>', f'      <file_name>{name}</file_name>',
                  '      <main_program/>' if name == main else '      <copy_file/>', '    </file_ref>']
    lines += ['  </app_version>', '</app_info>', '']
    return '\n'.join(lines)


def strip_debug(built, dst):
    """objcopy --strip-debug, made reproducible: objcopy writes the current time into the PE header (and a checksum
    over it); the copy takes the build's own link timestamp and a recomputed PE checksum."""
    subprocess.run([str(CYGBIN / 'objcopy'), '--strip-debug', str(built), str(dst)], check=True)
    data, source = bytearray(Path(dst).read_bytes()), Path(built).read_bytes()
    pe, pe_source = struct.unpack_from('<I', data, 0x3c)[0], struct.unpack_from('<I', source, 0x3c)[0]
    data[pe + 8:pe + 12] = source[pe_source + 8:pe_source + 12]       # COFF TimeDateStamp
    field = pe + 24 + 64                                               # optional header CheckSum
    data[field:field + 4] = bytes(4)
    total = 0
    for (word,) in struct.iter_unpack('<H', bytes(data) + b'\0' * (len(data) % 2)):
        total += word
        total = (total & 0xFFFF) + (total >> 16)
    struct.pack_into('<I', data, field, ((total & 0xFFFF) + (total >> 16)) + len(data))
    Path(dst).write_bytes(data)


CYGWIN_RUNTIME = (
    "Runtime DLLs (Cygwin packages of the toolchain used; versions read from the DLLs' own build paths):\n"
    '  cygwin1.dll          package cygwin 3.6.11-1            LGPL-3.0 with the Cygwin linking exception (CYGWIN_LICENSE)\n'
    '  cyggcc_s-seh-1.dll   package libgcc1 (gcc 14.4.0-1)     GPL-3.0 with the GCC Runtime Library Exception\n'
    '  cyggomp-1.dll        package libgomp1 (gcc 14.4.0-1)    GPL-3.0 with the GCC Runtime Library Exception\n'
    '  cygstdc++-6.dll      package libstdc++6 (gcc 14.4.0-1)  GPL-3.0 with the GCC Runtime Library Exception\n'
    '  cygintl-8.dll        package libintl8 (gettext 0.22.5)  LGPL-2.1-or-later (GCC-COPYING.LIB is the LGPL-2.1 text)\n'
    '  cygiconv-2.dll       package libiconv2 (GNU libiconv; release not recorded in this toolchain) LGPL-2.1-or-later\n'
    'Sources: https://cygwin.com/packages/ (cygwin, gcc, gettext and libiconv source packages), https://gcc.gnu.org.\n'
    'GCC Runtime Library Exception 3.1: COPYING.RUNTIME (https://www.gnu.org/licenses/gcc-exception-3.1.html).\n')
PACKAGE_RECORD = B / 'package-provenance.json'


def package(readme):
    if DIST.exists():
        shutil.rmtree(DIST)
    windows = DIST / 'windows'
    windows.mkdir(parents=True)
    built, capture = B / 'x86-ours/milkyway_nbody.exe', B / 'x86-ours/capture.exe'
    # Debug info holds build-machine paths; the shipped program is the same build without it.
    strip_debug(built, windows / EXE_NAME)
    PACKAGE_RECORD.write_text(json.dumps(dict(
        built_exe_sha256=sha(built), capture_exe_sha256=sha(capture), shipped_exe_sha256=sha(windows / EXE_NAME),
        build_options_sha256=sha(B / 'x86-ours/.build-options'),
        note='shipped = strip_debug(built): objcopy --strip-debug, link timestamp kept, PE checksum recomputed; capture.exe linked from the same objects and flags'), indent=1) + '\n')
    pending = [windows / EXE_NAME]
    while pending:
        dump = subprocess.run([str(CYGBIN / 'objdump'), '-p', str(pending.pop())], capture_output=True, text=True,
                              check=True).stdout
        for dll in re.findall(r'DLL Name: (cyg\S+\.dll)', dump):
            if not (windows / dll).exists():
                shutil.copyfile(CYGBIN / dll, windows / dll)
                pending.append(windows / dll)
    names = sorted(p.name for p in windows.iterdir())
    (windows / 'app_info.xml').write_text(app_info(names), newline='\n')
    licences = windows / 'LICENSES'
    licences.mkdir()
    doc = CYGBIN.parent / 'usr/share/doc'
    for src, dst in ((UPSTREAM / 'COPYING', 'COPYING'), (ROOT / 'third_party/boinc/COPYING.LESSER', 'BOINC-COPYING.LESSER'),
                     (doc / 'Cygwin/CYGWIN_LICENSE', 'CYGWIN_LICENSE'), (doc / 'common-licenses/LGPL-3.0', 'LGPL-3.0'),
                     (doc / 'gcc/COPYING.LIB', 'GCC-COPYING.LIB'), (GCC_RUNTIME_EXCEPTION, 'COPYING.RUNTIME'),
                     (UPSTREAM / 'popt/COPYING', 'POPT-COPYING'), (UPSTREAM / 'dSFMT/LICENSE.txt', 'DSFMT-LICENSE.txt'),
                     (UPSTREAM / 'lua/COPYRIGHT', 'LUA-COPYRIGHT'), (UPSTREAM / 'crlibm/COPYING', 'CRLIBM-COPYING')):
        shutil.copyfile(src, licences / dst)
    (licences / 'README.txt').write_text(
        'milkyway_nbody (this build): GPL-3.0-or-later, as MilkyWay@home N-body 1.96 (COPYING). Its complete source is the\n'
        'kit in ../linux/ (pinned 1.96 with our patches applied, our headers, the vector-math sources, and the Cygwin\n'
        'BOINC build files; BUILDING.md "Windows (Cygwin) BOINC executable" rebuilds this program).\n'
        'Bundled in the program (statically linked), with their notices: popt (POPT-COPYING, MIT-style), dSFMT\n'
        '(DSFMT-LICENSE.txt, BSD-3-Clause), Lua 5.1 (LUA-COPYRIGHT, MIT), crlibm (CRLIBM-COPYING, LGPL-2.1-or-later).\n'
        'BOINC 8.2.8 API library (statically linked): LGPL-3.0-or-later (BOINC-COPYING.LESSER, LGPL-3.0); source at\n'
        f'https://github.com/BOINC/boinc commit {BOINC_PIN} plus patches/boinc/cygwin-win32.patch (in the kit).\n'
        'Vector exp/pow (statically linked): from GCC-KNC libknc_vmath, derived from Arm optimized-routines\n'
        '(MIT OR Apache-2.0 WITH LLVM-exception); licences in the kit under vmath/.\n' + CYGWIN_RUNTIME, newline='\n')
    linux = DIST / 'linux'
    linux.mkdir()
    shutil.copyfile(B / (KIT_NAME + '.tar.gz'), linux / (KIT_NAME + '.tar.gz'))
    shutil.copyfile(readme, DIST / 'README.md')
    sums = sorted(p for p in DIST.rglob('*') if p.is_file())
    (DIST / 'SHA256SUMS').write_text(''.join(f'{sha(p)}  {p.relative_to(DIST).as_posix()}\n' for p in sums), newline='\n')
    print((DIST / 'SHA256SUMS').read_text(), end='')
    missing = missing_imports(windows)
    if missing:
        sys.exit(f'FAIL missing DLLs: {missing}')


def shipped_is_current_build():
    """The packaged exe is the stripped current build, and capture.exe (the body runs) is its sibling from package time."""
    record = json.loads(PACKAGE_RECORD.read_text())
    built, capture = B / 'x86-ours/milkyway_nbody.exe', B / 'x86-ours/capture.exe'
    if record['built_exe_sha256'] != sha(built) or record['capture_exe_sha256'] != sha(capture):
        raise ValueError('build/s13-15/x86-ours was rebuilt after packaging')
    if record['shipped_exe_sha256'] != sha(DIST / 'windows' / EXE_NAME):
        raise ValueError('packaged exe differs from the one recorded at packaging')
    stripped = B / 'strip-check.exe'
    strip_debug(built, stripped)
    same = stripped.read_bytes() == (DIST / 'windows' / EXE_NAME).read_bytes()
    stripped.unlink()
    if not same:
        raise ValueError('packaged exe is not objcopy --strip-debug of the current build')
    return record


# ---------------------------------------------------------------- kit

def defines(build_options):
    """The -D options of a real mk/Makefile build (its recorded CPPFLAGS), without BOINC and include paths."""
    cpp = (build_options).read_text().splitlines()[0].split()
    keep = [f for f in cpp if f.startswith('-DNBODY_')]
    if len(keep) < 20:
        raise ValueError(f'{build_options}: unexpected option set {keep}')
    return ' '.join(keep)


def kit():
    """Source kit: pinned 1.96 with our patches applied, our headers, vector-math subset, a GNU make build."""
    stage = B / 'kit' / KIT_NAME
    if stage.parent.exists():
        shutil.rmtree(stage.parent)
    stage.mkdir(parents=True)
    files = git('ls-files', '-z', 'nbody/src', 'nbody/include', 'milkyway/src', 'milkyway/include', 'lua/src',
                'lua/include', 'lua/COPYRIGHT', 'popt/src', 'popt/include', 'popt/COPYING', 'dSFMT', 'crlibm',
                'COPYING', 'README.md',
                capture_output=True).stdout.decode().split('\0')
    # Files the patches add (untracked in the clone).
    files += git('ls-files', '-z', '--others', '--exclude-standard', 'nbody', 'milkyway',
                 capture_output=True).stdout.decode().split('\0')
    for name in sorted(set(f for f in files if f and not f.endswith(('.orig', '.rej')))):
        dst = stage / 'upstream' / name
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(UPSTREAM / name, dst)
    (stage / 'local').mkdir()
    for path in sorted((ROOT / 'src').glob('nbody_*')) + [ROOT / 'src/knc_graphics_format.h']:
        shutil.copyfile(path, stage / 'local' / path.name)
    (stage / 'config').mkdir()
    for name in ('milkyway_config.h', 'nbody_config.h', 'crlibm_config.h', 'luaconf.h', 'popt_config.h',
                 'milkyway_git_version.h'):
        shutil.copyfile(ROOT / 'config' / name, stage / 'config' / name)
    # Windows (Cygwin) BOINC build: the configuration headers of mk/boinc.mk's BOINC library build.
    shutil.copytree(ROOT / 'config/boinc', stage / 'config/boinc')
    for name in VMATH_FILES:
        write_changed(stage / 'vmath' / name, (VECMATH / name).read_bytes())
    shutil.copyfile(VECMATH.parents[1] / 'LICENSE', stage / 'vmath/LICENSE.gcc-knc')
    shutil.copytree(ROOT / 'patches', stage / 'patches')
    # Paths in patches/README.md are relative to the project's patches/ directory; point them at the kit layout.
    readme = (stage / 'patches/README.md').read_text()
    readme = hook(readme, [('`../mk/Makefile` `BOINC_APP`, `../config/milkyway_config.h` (no patch)',
                            '`../Makefile` `BOINC_SRC` in this kit (`mk/Makefile` `BOINC_APP` in the project), '
                            '`../config/milkyway_config.h` (no patch)')])
    (stage / 'patches/README.md').write_text(readme.replace('`../src/', '`../local/'), newline='\n')
    shutil.copyfile(ROOT / 'mk/sources.mk', stage / 'sources.mk')
    for case in STEP_CASES:
        lua, hist, seed, args, _ = CASES[case]
        (stage / 'cases' / case).mkdir(parents=True)
        shutil.copyfile(ROOT / lua, stage / 'cases' / case / 'params.lua')
        shutil.copyfile(ROOT / hist, stage / 'cases' / case / 'input.hist')
        (stage / 'cases' / case / 'args').write_text(f'--seed {seed} -np 14 -p {" ".join(args)}\n', newline='\n')
        (stage / 'expected').mkdir(exist_ok=True)
        shutil.copyfile(ROOT / 'workunits' / case / 'reference.txt', stage / 'expected' / f'{case}.txt')
    template = (ROOT / 'packaging/x86/kit').resolve()
    for path in template.iterdir():
        text = path.read_text()
        text = text.replace('@RELEASE_DEFS@', defines(B / 'x86-ours/.build-options'))
        text = text.replace('@STOCK_DEFS@', defines(B / 'x86-defaults/.build-options'))
        text = text.replace('@PIN@', PIN).replace('@BOINC_PIN@', BOINC_PIN).replace('@VMATH_FLAGS@', VMATH_FLAGS)
        (stage / path.name).write_text(text, newline='\n')
    (stage / 'boinc').mkdir()
    (stage / 'boinc/app_info.xml.linux-example').write_text(
        app_info(['milkyway_nbody'], 'milkyway_nbody', 'x86_64-pc-linux-gnu'), newline='\n')
    (stage / 'build.sh').chmod(0o755)
    (stage / 'check.sh').chmod(0o755)
    out = B / (KIT_NAME + '.tar.gz')

    def normal(info):
        info.uid = info.gid = 0
        info.uname = info.gname = ''
        info.mtime = 1795046400   # 2026-11-19 00:00 UTC: reproducible archive
        info.mode = 0o755 if info.isdir() or info.name.endswith('.sh') else 0o644
        return info
    import gzip
    with open(out, 'wb') as raw, gzip.GzipFile(fileobj=raw, mode='wb', mtime=0, filename='') as gz, \
            tarfile.open(fileobj=gz, mode='w', format=tarfile.PAX_FORMAT) as t:
        for path in sorted(stage.parent.rglob('*')):
            t.add(path, arcname=path.relative_to(stage.parent).as_posix(), recursive=False, filter=normal)
    print(f'kit {out} {sha(out)} ({sum(1 for p in stage.rglob("*") if p.is_file())} files)')


def kit_check(tarball):
    """Unpack the kit and run its own build.sh and check.sh (POSIX gcc of Cygwin standing in for Linux)."""
    out = RUNS / 'kit-check'
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    with tarfile.open(tarball) as t:
        t.extractall(out, filter='tar')
    root = out / KIT_NAME
    env = dict(os.environ, OMP_NUM_THREADS=str(THREADS), OMP_DYNAMIC='FALSE')
    env['PATH'] = str(CYGBIN) + os.pathsep + env['PATH']
    bash = str(CYGBIN / 'bash')
    build = subprocess.run([bash, './build.sh', '-j8'], cwd=root, env=env, capture_output=True, text=True)
    (out / 'build.log').write_text(build.stdout + build.stderr)
    check = build
    if build.returncode == 0:
        # The shipped profile and the exact-by-construction profile; the stock profile is built, not run (slow setup).
        runs = [subprocess.run([bash, './check.sh', 'core-small'], cwd=root, env=dict(env, PROFILE=profile),
                               capture_output=True, text=True) for profile in ('release', 'exact')]
        # The Windows (Cygwin) BOINC executable from the kit (BUILDING.md), against the project's pinned BOINC
        # 8.2.8 checkout, which scripts/fetch.sh already patched with patches/boinc/cygwin-win32.patch.
        boinc_src = subprocess.run([str(CYGBIN / 'cygpath'), '-u', '-a', str(ROOT / 'third_party/boinc')],
                                   capture_output=True, text=True, check=True).stdout.strip()
        boinc = subprocess.run([str(CYGBIN / 'make'), '-j8', 'PROFILE=release', f'BOINC_SRC={boinc_src}'], cwd=root,
                               env=env, capture_output=True, text=True)
        (out / 'build-boinc.log').write_text(boinc.stdout + boinc.stderr)
        runs.append(boinc if boinc.returncode else subprocess.run(
            [bash, './check.sh', 'core-small'], cwd=root, env=dict(env, BUILD_DIR='build/release-boinc'),
            capture_output=True, text=True))
        check = subprocess.CompletedProcess(runs[0].args, max(r.returncode for r in runs),
                                            ''.join(r.stdout for r in runs), ''.join(r.stderr for r in runs))
    record = dict(kit_sha256=sha(tarball), builder='Cygwin gcc ' + subprocess.run(
        [str(CYGBIN / 'gcc'), '-dumpfullversion'], capture_output=True, text=True).stdout.strip(),
        threads=THREADS, exit_code=check.returncode, check_output=check.stdout + check.stderr)
    (out / 'result.json').write_text(json.dumps(record, indent=1) + '\n')
    print(record['check_output'])
    if check.returncode:
        sys.exit(f'FAIL kit check (see {out})')


# ---------------------------------------------------------------- table

def records(binary, case):
    """Every retained full run of binary on case (the first run and its repeats), from the current binary."""
    rows = []
    for out in sorted((RUNS / binary).glob(f'{case}*')):
        if out.name != case and not re.fullmatch(re.escape(case) + r'-rep\d+', out.name):
            continue
        r = json.loads((out / 'provenance.json').read_text())
        if r['binary_sha256'] != sha(BINARIES[binary]) or r['exit_code'] != 0:
            raise ValueError(f'{out}: not a passing run of the current {BINARIES[binary].name}')
        if likelihoods(out / 'stderr.txt') != likelihoods(ROOT / 'workunits' / case / 'reference.txt'):
            raise ValueError(f'{out}: likelihoods differ from the stock reference')
        rows.append(r)
    if not rows:
        raise ValueError(f'no run of {binary} on {case}')
    return rows


def median(values):
    values = sorted(values)
    n = len(values)
    return values[n // 2] if n % 2 else (values[n // 2 - 1] + values[n // 2]) / 2


def table():
    def fmt(values):
        return f'{median(values):.1f}' + (f' ({", ".join(f"{v:.1f}" for v in values)})' if len(values) > 1 else '')
    print(f'x86-64 workstation (48 logical CPUs, shared), OMP_NUM_THREADS={THREADS} and --nthreads {THREADS}. '
          'Wall seconds; median of the runs in parentheses where repeated.')
    print('Setup = star generation, timed inside the program by the same test hook in both builds; '
          'rest = whole run minus setup (Lua, orbits, tree, forces, steps, likelihood).')
    print()
    print('| Case | Stock setup | Ours setup | Setup speed-up | Stock rest | Ours rest | Rest speed-up | Stock whole | '
          'Ours whole (shipped exe) | Whole speed-up |')
    print('| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |')
    for case in STEP_CASES:
        sc, oc = records('stock', case), records('ours-capture', case)
        sg, og = [r['generation_seconds'] for r in sc], [r['generation_seconds'] for r in oc]
        srest = [r['wall_seconds'] - r['generation_seconds'] for r in sc]
        orest = [r['wall_seconds'] - r['generation_seconds'] for r in oc]
        sw, ow = [r['wall_seconds'] for r in sc], [r['wall_seconds'] for r in records('ours', case)]
        print(f'| {case} | {fmt(sg)} | {fmt(og)} | {median(sg) / median(og):.1f}x | {fmt(srest)} | {fmt(orest)} | '
              f'{median(srest) / median(orest):.2f}x | {fmt(sw)} | {fmt(ow)} | {median(sw) / median(ow):.1f}x |')
    rows = []
    for case in GEN_CASES:
        try:
            s = json.loads((RUNS / 'stock' / f'gen-{case}' / 'provenance.json').read_text())
            o = json.loads((RUNS / 'ours-capture' / f'gen-{case}' / 'provenance.json').read_text())
        except OSError:
            continue
        rows.append(f'| {case} ({CASES[case][4]:,} bodies) | {s["generation_seconds"]:.1f} | '
                    f'{o["generation_seconds"]:.1f} | {s["generation_seconds"] / o["generation_seconds"]:.1f}x |')
    if rows:
        print()
        print('Star setup of the full workunits (generation-only runs of the body-identity check):')
        print()
        print('| Input | Stock setup | Ours setup | Speed-up |')
        print('| --- | ---: | ---: | ---: |')
        print(chr(10).join(rows))
    print()
    for binary, what in (('stock-plain', 'stock without the capture hook'), ('ours-packet', 'ours with WALK_PACKET=1')):
        for case in STEP_CASES:
            try:
                values = [r['wall_seconds'] for r in records(binary, case)]
            except (ValueError, OSError):
                continue
            print(f'- {what}, {case}: whole {fmt(values)} s (eight likelihoods equal the stock reference)')


if __name__ == '__main__':
    command, rest = sys.argv[1], sys.argv[2:]
    if command == 'stock-src':
        stock_source()
    elif command == 'vmath':
        vmath_build(Path(rest[0]))
    elif command == 'run':
        run(*rest)
    elif command == 'compare':
        for case in STEP_CASES:
            ref = likelihoods(ROOT / 'workunits' / case / 'reference.txt')
            for binary in ('stock', 'ours', 'ours-capture'):
                got = likelihoods(checked_run(binary, case))
                if got != ref:
                    sys.exit(f'FAIL {binary}/{case}: likelihoods differ from the frozen stock reference')
            print(f'PASS {case}: all eight likelihoods of ours (shipped exe and capture) equal pristine stock 1.96 '
                  f'and the frozen reference')
        for case in GEN_CASES:
            print(compare_bodies(case))
    elif command == 'fake-client':
        fake_client(BINARIES['ours'])
    elif command == 'kit':
        kit()
    elif command == 'kit-check':
        kit_check(DIST / 'linux' / (KIT_NAME + '.tar.gz'))
    elif command == 'package':
        package(ROOT / 'packaging/x86/README.md')
    elif command == 'table':
        table()
    else:
        sys.exit(__doc__)
