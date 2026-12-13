"""S13-18 item 4: which functions change between the release (-4) and the candidate build, by science domain,
whether the candidate keeps -ffp-contract=off (and no reassociation), and whether the linked vector-math library
members differ. Run with Cygwin python3.12 after scripts/build-s13-18.sh; writes build/s13-18/static/."""
import argparse
from collections import Counter
import csv
from pathlib import Path
import re
import runpy
import subprocess

HERE = Path(__file__).resolve().parent
functions = runpy.run_path(str(HERE / 's13-o3-static.py'))['functions']
fast = runpy.run_path(str(HERE / 's13-fast-static.py'))
metrics, calls, changes, DOMAIN, FUSED = fast['metrics'], fast['calls'], fast['changes'], fast['DOMAIN'], fast['FUSED']
SHARED = '/cygdrive/c/Users/xuzhi/Documents/gcc_knc/.work/_shared'
CROSS = SHARED + '/toolchain/cross/bin/k1om-mpss-linux-'
SCIENCE = ('math', 'RNG', 'generation', 'potential/orbit', 'force/walk', 'tree', 'coordinates/likelihood')
OUT = Path('build/s13-18/static')
VMATH = ('vmath_exp.o', 'vmath_pow.o', 'exp_data.o', 'pow_log_data.o')


# Units S13-14's map lacks (it listed only units with changed functions then).
EXTRA = {'nbody_orbit_integrator': 'potential/orbit', 'nbody_hernq': 'potential/orbit',
         'nbody_plain': 'force/walk', 'nbody_manual_bodies': 'generation', 'milkyway_lua_dsfmt': 'RNG',
         'milkyway_lua_vector': 'setup/validation', 'milkyway_lua_util': 'setup/validation'}


def domain(obj):
    unit = obj.name.split('.c')[0]
    top = obj.parts[0]
    if unit in DOMAIN or unit in EXTRA:
        return DOMAIN.get(unit) or EXTRA[unit]
    if top == 'crlibm':
        return 'math'
    if top == 'dSFMT':
        return 'RNG'
    if 'nbody_lua_types' in obj.parts:
        return 'setup/validation'
    return 'control/IO'  # Lua interpreter, popt, output, checkpoint, timing, main


def audit(release, candidate):
    # capture.o is the test-only generation hook (scripts/build-s13-18.sh), not part of the shipped program.
    objects = sorted(p.relative_to(release) for p in release.rglob('*.o') if p.name != 'capture.o')
    if not objects or set(objects) != {p.relative_to(candidate) for p in candidate.rglob('*.o') if p.name != 'capture.o'}:
        raise ValueError('object sets differ between the two builds')
    changed, totals, names = Counter(), Counter(), {}
    with (OUT / 'functions.tsv').open('w', newline='') as out:
        table = csv.writer(out, delimiter='\t', lineterminator='\n')
        table.writerow(('domain', 'object', 'symbol', 'release insn/x87/vectorFP/fused', 'candidate',
                        'calls removed', 'calls added'))
        for obj in objects:
            left, right = functions(release / obj), functions(candidate / obj)
            symbols = left.keys() | right.keys()
            totals[domain(obj)] += len(symbols)
            diff = [name for name in sorted(symbols)
                    if [r[:2] for r in left.get(name, [])] != [r[:2] for r in right.get(name, [])]]
            for name in diff:
                rows = [left.get(name), right.get(name)]
                table.writerow((domain(obj), obj.as_posix(), name, *(metrics(r) for r in rows),
                                *changes(*(calls(r, name) for r in rows))))
            changed[domain(obj)] += len(diff)
            if diff:
                names.setdefault(domain(obj), []).append((obj.as_posix(), diff))
    print(f'{sum(changed.values())}/{sum(totals.values())} functions changed in {len(objects)} objects')
    for d in SCIENCE + tuple(sorted(set(totals) - set(SCIENCE))):
        print(f'  {d}: {changed[d]}/{totals[d]}')
    with (OUT / 'science.md').open('w') as out:
        for d in SCIENCE:
            for obj, diff in names.get(d, []):
                out.write(f'| {d} | `{obj}` | {", ".join("`" + n + "`" for n in diff)} |\n')


def check_flags(release, candidate):
    for folder in (release, candidate):
        lines = (folder / '.build-options').read_text().splitlines()
        # Line layout differs with and without the round-2 identity line; find the flag lines by their dialect.
        cc, cxx = lines[0], lines[1]
        cflags = next(line for line in lines if ' -std=gnu99' in line)
        cxxflags = next(line for line in lines if ' -std=gnu++' in line)
        for driver, flags, language in ((cc, cflags, 'c'), (cxx, cxxflags, 'c++')):
            flags = flags.split()
            if '-O3' not in flags or '-ffp-contract=off' not in flags:
                raise ValueError(f'{folder} {driver}: {flags}')
            resolved = subprocess.check_output(
                [driver, *flags, '-x', language, '-Q', '--help=optimizers', '-S', '-', '-o', '/dev/null'],
                text=True, input='')
            for option, value in [('ffp-contract', 'off'), ('fassociative-math', '[disabled]'),
                                  ('funsafe-math-optimizations', '[disabled]'),
                                  ('freciprocal-math', '[disabled]')]:
                if not re.search(r'^\s*-' + option + r'(?:=\S*)?\s+' + re.escape(value) + r'\s*$', resolved, re.M):
                    raise ValueError(f'{folder} {driver}: {option} should be {value}')
        if folder == candidate:
            source, assembly = OUT / 'contract.c', OUT / 'contract.s'
            source.write_text('typedef double v8df __attribute__((vector_size(64)));\n'
                              'v8df muladd(v8df x, v8df y, v8df z) { return x*y+z; }\n'
                              'double scalar(double x, double y, double z) { return x*y+z; }\n')
            subprocess.run([cc, *cflags.split(), '-S', str(source), '-o', str(assembly)], check=True)
            ops = re.findall(r'^\s+(\w+)\s', assembly.read_text(), re.M)
            if (any(FUSED.match(op) for op in ops) or not {'vmulpd', 'vaddpd'} <= set(ops)
                    or not any(op.startswith('fmul') for op in ops) or not any(op.startswith('fadd') for op in ops)):
                raise ValueError('candidate contracts x*y+z (see contract.s)')
    print('PASS -O3 -ffp-contract=off, no associative/unsafe/reciprocal math (C and C++), both builds; '
          'candidate x*y+z stays vmulpd+vaddpd (vector) and x87 fmul+fadd (scalar)')


def vmath(release_root, candidate_root):
    for side, root in (('release', release_root), ('candidate', candidate_root)):
        folder = OUT / ('vmath-' + side)
        folder.mkdir(exist_ok=True)
        archive = root + '/lib/gcc/k1om-mpss-linux/16.2.0/libknc_vmath.a'
        subprocess.run([CROSS + 'ar', 'x', archive, *VMATH], cwd=folder, check=True)
        for member in VMATH:
            subprocess.run([CROSS + 'objcopy', '--strip-debug', member, member + '.s'], cwd=folder, check=True)
    for member in VMATH:
        same = (OUT / 'vmath-release' / (member + '.s')).read_bytes() == (OUT / 'vmath-candidate' / (member + '.s')).read_bytes()
        left, right = (functions(OUT / f'vmath-{side}' / member) for side in ('release', 'candidate'))
        sizes = {name: (len(left.get(name, [])), len(right.get(name, []))) for name in sorted(left.keys() | right.keys())}
        print(f'  libknc_vmath {member}: {"identical" if same else "differs"} after strip-debug; '
              f'instructions release/candidate {sizes}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--release', type=Path, default=Path('build/s10/card-release'))
    parser.add_argument('--candidate', type=Path, default=Path('build/s10/card-release-candidate'))
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    roots = [(folder / '.build-options').read_text().splitlines()[0].rsplit('/bin/', 1)[0]
             for folder in (args.release, args.candidate)]
    audit(args.release, args.candidate)
    check_flags(args.release, args.candidate)
    vmath(*roots)
