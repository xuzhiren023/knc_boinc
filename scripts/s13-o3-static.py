"""Compare K1OM function bytes and code relocations; tabulate the hot disassembly."""
from bisect import bisect_left
from collections import Counter
from pathlib import Path
import re
import subprocess

BUILD = Path('build/s13-o3')
OBJDUMP = '/cygdrive/c/Users/xuzhi/Documents/gcc_knc/.work/_shared/toolchain/cross/bin/k1om-mpss-linux-objdump'
HOT = ('nbPacketGravity', 'nbMapForceBody._omp_fn.0', 'nbMakeTree', 'nbBuildTree.constprop.0',
       'nbPoolInsert._omp_fn.0', 'nbParallelPartition._omp_fn.0', 'nbExtAcceleration')


def functions(obj):
    dump = subprocess.check_output([OBJDUMP, '-tdrwz', obj], text=True)
    symbols = {}
    disassembly = {}
    section = None
    for line in dump.splitlines():
        match = re.fullmatch(r'([0-9a-f]+)\s+\w*\s+F\s+(\S+)\s+([0-9a-f]+) (.+)', line)
        if match:
            address, sec, size, sym = match.groups()
            sym = sym.removeprefix(".hidden ")
            symbols[sym] = (sec, int(address, 16), int(size, 16))
        elif line.startswith('Disassembly of section '):
            section = line.split()[-1].rstrip(':')
            disassembly[section] = {}
        elif section and re.match(r'^\s*[0-9a-f]+:	', line):
            address, raw, asm, *reloc = line.strip().split('\t')
            pc = int(address[:-1], 16)
            if reloc:
                site, kind = reloc[0].split(': ')
                reloc = (int(site, 16) - pc, kind, *reloc[1:])
            disassembly[section][pc] = (raw.strip(), tuple(reloc), asm, line)
    addresses = {sec: sorted(lines) for sec, lines in disassembly.items()}
    bodies = {}
    for name, (sec, start, size) in symbols.items():
        pcs = addresses[sec]
        keys = pcs[bisect_left(pcs, start):bisect_left(pcs, start + size)]
        rows = [disassembly[sec][pc] for pc in keys]
        if sum(len(bytes.fromhex(row[0])) for row in rows) != size:
            raise ValueError(f'{obj}: incomplete disassembly of {name}')
        bodies[name] = rows
    return bodies


def main():
    old = BUILD / 'O2-old'
    new = BUILD / 'O2-new'
    objects = sorted(p.relative_to(old) for p in old.rglob('*.o'))
    assert objects and set(objects) == {p.relative_to(new) for p in new.rglob('*.o')}
    changed = total = 0
    for obj in objects:
        before, after = functions(old / obj), functions(new / obj)
        keys = before.keys() | after.keys()
        total += len(keys)
        differences = [k for k in sorted(keys)
                       if [r[:2] for r in before.get(k, [])] != [r[:2] for r in after.get(k, [])]]
        if differences:
            print(obj, ', '.join(differences), sep='\t')
            changed += len(differences)
    print(f'{len(objects)} object pairs, {changed}/{total} function bodies differ')
    for variant in ('O2-new', 'O3-new', 'O3-phinix'):
        folder = BUILD / variant
        for unit in ('grav', 'tree', 'potential'):
            for name, rows in functions(folder / f'nbody/src/nbody_{unit}.c.o').items():
                if name not in HOT:
                    continue
                (folder / (name + '.asm')).write_text('\n'.join(r[3] for r in rows) + '\n')
                ops = Counter(r[2].split()[0] for r in rows)
                x87 = sum(n for op, n in ops.items() if op.startswith('f'))
                imci = sum(n for op, n in ops.items() if op.startswith(('v', 'k', 'jk')))
                print(variant, name, len(rows), x87, imci, ops['callq'], sep='\t')


if __name__ == '__main__':
    main()
