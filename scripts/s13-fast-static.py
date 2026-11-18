"""Audit the S13-13 same-level function changes alongside the staged combined build."""
import argparse
from collections import Counter
import csv
from pathlib import Path
import re
import runpy
import subprocess

# Use the same symbol bounds, instruction bytes and relocations as S13-13.
functions = runpy.run_path(str(Path(__file__).with_name('s13-o3-static.py')))['functions']
FAST = Path('build/s13-fast')
OUT = FAST / 'static'
FUSED = re.compile(r'vf(?:n?madd|n?msub)')
VECTOR_FP = re.compile(r'v(?:add|sub|mul|div|max|min|sqrt|rsqrt|rcp|cmp|cvt|f[nm]).*(?:pd|ps)')
DOMAINS = {
    'generation': 'nbody_mixeddwarf nbody_dwarf_potential nbody_lua_models nbody_virial '
                  'nbody_king_model nbody_isotropic nbody_nfw nbody_plummer nbody_particle_data',
    'potential/orbit': 'nbody_potential nbody_density nbody_bessel nbody_friction nbody_caustic nbody_lua',
    'coordinates/likelihood': 'nbody_coordinates nbody_histogram nbody_mass nbody_chisq nbody_emd nbody_likelihood',
    'force/walk': 'nbody_grav',
    'tree': 'nbody_tree',
    'math': 'asincos expm1-standalone expm1 addition_scs lmathlib milkyway_lua_math',
    'RNG': 'dSFMT',
    'setup/validation': 'nbody_check_params nbody_lua_util milkyway_lua_marshal',
    'control/IO': 'ldebug lgc liolib loslib milkyway_util nbody nbody_io nbody_types nbody_util popt poptparse',
}
DOMAIN = {unit: domain for domain, units in DOMAINS.items() for unit in units.split()}


def metrics(rows):
    if rows is None:
        return 'absent'
    ops = [row[2].split()[0] for row in rows]
    return '/'.join(map(str, (len(ops), sum(op.startswith('f') for op in ops),
                              sum(bool(VECTOR_FP.match(op)) for op in ops),
                              sum(bool(FUSED.match(op)) for op in ops))))


def calls(rows, name):
    targets = Counter()
    for _, reloc, asm, _ in rows or ():
        op = asm.split()[0]
        if op not in ('callq', 'jmpq'):
            continue
        local = re.search(r'<([^+>]+)', asm)
        if op == 'jmpq' and '*' in asm:
            continue  # An indirect switch dispatch can carry a .rodata relocation.
        if reloc:
            target = re.split(r'[+-]0x', reloc[-1])[0]
        elif local and local[1] != name:
            target = local[1]
        elif op == 'callq':
            target = '(indirect)'
        else:
            continue
        targets[target] += 1
    return targets


def changes(before, after):
    def fmt(counts):
        return ','.join(f'{k}*{v}' for k, v in sorted(counts.items())) or '-'
    return fmt(before - after), fmt(after - before)


def audit(previous):
    old, new = previous / 'O2-old', previous / 'O2-new'
    objects = sorted(p.relative_to(old) for p in old.rglob('*.o'))
    if len(objects) != 124 or set(objects) != {p.relative_to(new) for p in new.rglob('*.o')}:
        raise ValueError('expected the 124 matched S13-13 old/new -O2 object pairs')
    OUT.mkdir(exist_ok=True)
    summary = Counter()
    total = 0
    with (OUT / 'functions.tsv').open('w', newline='') as out:
        table = csv.writer(out, delimiter='\t', lineterminator='\n')
        table.writerow(('domain', 'object', 'symbol', 'old-O2 insn/x87/vectorFP/fused',
                        'new-O2', 'fast-O3', 'O2 calls removed', 'O2 calls added',
                        'fast calls removed vs new-O2', 'fast calls added vs new-O2'))
        for obj in objects:
            left, right = functions(old / obj), functions(new / obj)
            symbols = left.keys() | right.keys()
            total += len(symbols)
            diff = [name for name in sorted(symbols)
                    if [r[:2] for r in left.get(name, [])] != [r[:2] for r in right.get(name, [])]]
            if not diff:
                continue
            domain = DOMAIN[obj.name.split('.c.o')[0]]
            fast = functions(FAST / 'fast' / obj)
            for name in diff:
                variants = [funcs.get(name) for funcs in (left, right, fast)]
                c0, c1, c2 = [calls(rows, name) for rows in variants]
                table.writerow((domain, obj, name, *(metrics(rows) for rows in variants),
                                *changes(c0, c1), *changes(c1, c2)))
            summary[domain] += len(diff)
    if total != 1357 or sum(summary.values()) != 133:
        raise ValueError(f'unexpected population: {summary}, {total}')
    print(f'{sum(summary.values())}/{total} changed:', dict(summary))


def check_muladd(driver, flags):
    source = OUT / 'contract.c'
    assembly = OUT / 'contract.s'
    source.write_text("""typedef double v8df __attribute__((vector_size(64)));
v8df muladd(v8df x, v8df y, v8df z) { return x*y+z; }
double scalar(double x, double y, double z) { return x*y+z; }
""")
    subprocess.run([driver, *flags, '-S', source, '-o', assembly], check=True)
    ops = re.findall(r'^\s+(\w+)\s', assembly.read_text(), re.M)
    if any(FUSED.match(op) for op in ops) or not {'vmulpd', 'vaddpd', 'fmull', 'faddl'} <= set(ops):
        raise ValueError('unexpected scalar or vector multiply/add lowering in contract.s')


def check_flags():
    # Query each language driver with the options make used for this variant.
    for variant in ('release', 'fast', 'fast-timers'):
        folder = FAST / variant
        prefix = Path((folder / 'compiler.txt').read_text().splitlines()[0])
        cflags, cxxflags = (folder / '.build-options').read_text().splitlines()[1:3]
        opt = '-O2' if variant == 'release' else '-O3'
        for compiler, flags in [('gcc', cflags), ('g++', cxxflags)]:
            flags = flags.split()
            if opt not in flags or '-ffp-contract=off' not in flags:
                raise ValueError(f'{variant} {compiler}: {flags}')
            driver = str(prefix / 'bin' / ('k1om-mpss-linux-' + compiler))
            language = 'c' if compiler == 'gcc' else 'c++'
            resolved = subprocess.check_output(
                [driver, *flags, '-x', language, '-Q', '--help=optimizers', '-S', '-', '-o', '/dev/null'],
                text=True, input='')
            for option, value in [('ffp-contract', 'off'), ('fassociative-math', '[disabled]'),
                                  ('funsafe-math-optimizations', '[disabled]'),
                                  ('freciprocal-math', '[disabled]')]:
                if not re.search(r'^\s*-' + option + r'(?:=\S*)?\s+' + re.escape(value) + r'\s*$',
                                 resolved, re.M):
                    raise ValueError(f'{variant} {compiler}: {option} should be {value}')
            (OUT / f'{variant}-{compiler}-optimizer.txt').write_text(resolved)
            if variant == 'fast' and compiler == 'gcc':
                check_muladd(driver, flags)
    print('PASS effective C/C++ optimization and FP options in all three builds')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('previous', nargs='?', type=Path, default=Path('../S13-13/build/s13-o3'))
    args = parser.parse_args()
    audit(args.previous)
    check_flags()
