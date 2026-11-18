"""Replay the card threading helper on a captured subtree with both boundary arguments."""
import hashlib
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import time

BASE = Path('build/s13-tree')
OUT = BASE / 'twin'
SKILL = Path('/cygdrive/c/Users/xuzhi/.claude/skills/knc-twin/scripts')
OBJDUMP = Path('/cygdrive/c/Users/xuzhi/Documents/gcc_knc/.work/_shared/toolchain/cross/bin/k1om-mpss-linux-objdump')


def run(name, arguments):
    start = time.monotonic()
    with (OUT / (name + '.log')).open('w') as log:
        result = subprocess.run([sys.executable, *arguments], stdout=log, stderr=subprocess.STDOUT,
                                env=dict(os.environ, PYTHONDONTWRITEBYTECODE='1'))
    with (OUT / 'replay-times.txt').open('a') as times:
        print(name, result.returncode, time.monotonic() - start, file=times)
    result.check_returncode()


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    if not (OUT / 'capabilities/capabilities.json').exists():
        run('capabilities', [SKILL / 'knc_twin.py', 'capabilities', '--out', OUT / 'capabilities'])
    case = Path(os.environ.get('RUN_ROOT', 'runs/s13-tree')) / 'release/40k-steps'
    meta = json.loads((case / 'initial.json').read_text())
    data = (case / 'initial.bin').read_bytes()
    offsets = {int(b['addr'], 0): b['offset'] for b in meta['blocks'] if b}
    body_base, body_size = int(meta['bodies'], 0), meta['body_bytes']
    offsets.update((body_base + i * body_size, offsets[body_base] + i * body_size) for i in range(meta['nbody']))
    layout = meta['layout']
    # The linked helper loads/stores Next, type, More and Subp at these offsets.
    assert [layout[i] for i in (5, 6, 8, 9)] == [32, 48, 72, 80]
    node, = struct.unpack_from('<Q', data, offsets[int(meta['state'], 0)] + layout[10])
    with (case / 'nodes.bin').open('rb') as file:
        cells, count = struct.unpack('<QQ', file.read(16))
        masks = iter(file.read(cells))
        ends = struct.unpack(f'<{count}Q', file.read(8 * count))

    order, shapes, body_prefix = [], [], [0]
    while node:
        offset = offsets[node]
        kind, = struct.unpack_from('<h', data, offset + layout[6])
        order.append(node)
        shapes.append(None if kind else next(masks))
        body_prefix.append(body_prefix[-1] + bool(kind))
        node, = struct.unpack_from('<Q', data, offset + layout[5 if kind else 8])
    assert len(order) == count and body_prefix[-1] == 40000

    # First real tree5 frontier above the old cutoff with a non-null successor.
    first = 0
    while first < count:
        end = ends[first]
        bodies = body_prefix[end] - body_prefix[first]
        if bodies > 166:
            first += 1
        elif bodies > 41 and end < count:
            break
        else:
            first = end
    else:
        raise ValueError('no matching 240-thread frontier')
    successor = order[end]
    print(f'frontier={first}, successor={end}, bodies={bodies}, nodes={end-first}', flush=True)

    for variant in ('release', 'tree'):
        executable = BASE / ('card-' + variant) / 'milkyway_nbody.mic'
        adapter = OUT / (variant + '-adapter.json')
        run('adapt-' + variant, [SKILL / 'from_binary.py', executable, '--function', 'threadTree.part.0',
                                 '--objdump', OBJDUMP, '--out', adapter])
        kernel = json.loads(adapter.read_text())
        memory = kernel['init'].setdefault('memory', [])
        expected = []
        boundaries = 0
        for index in range(first, end):
            addr = order[index]
            mask = shapes[index]
            offset = offsets[addr]
            size = layout[2] if mask is not None else body_size
            buf = bytearray(data[offset:offset + size])
            after, = struct.unpack_from('<Q', buf, layout[5])
            assert after == order[ends[index]]
            boundaries += after == successor
            answer = 0 if variant == 'release' and after == successor else after
            # GCC moves the root Next store into the caller of .part.0.
            struct.pack_into('<Q', buf, layout[5], answer if index == first else 0xdeadbeef)
            expected.append(dict(addr=hex(addr + layout[5]), hex=struct.pack('<Q', answer).hex()))
            if mask is not None:
                children = [0] * 8
                child = index + 1
                for octant in range(8):
                    if mask & (1 << octant):
                        children[octant] = order[child]
                        child = ends[child]
                assert child == ends[index]
                struct.pack_into('<8Q', buf, layout[9], *children)
                struct.pack_into('<Q', buf, layout[8], 0xdeadbeef)
                expected.append(dict(addr=hex(addr + layout[8]), hex=struct.pack('<Q', order[index + 1]).hex()))
            memory.append(dict(addr=hex(addr), hex=buf.hex()))
        kernel.update(entry='function', expected=dict(memory=expected),
                      unit_of_work=dict(count=1, description='thread one captured 40k frontier subtree'))
        kernel['init']['registers'] = dict(rdi=hex(order[first]), rsi=hex(0 if variant == 'release' else successor))
        kernel.pop('memory_default', None)
        path = OUT / (variant + '-kernel.json')
        path.write_text(json.dumps(kernel))
        label = 'functional-' + variant
        run(label, [SKILL / 'knc_twin.py', 'functional', path, '--out', OUT / label, '--force'])
        result = json.loads((OUT / label / 'result.json').read_text())
        if result['status'] != 'ok' or result['functional_check']['status'] != 'ok':
            raise ValueError(result['message'])
        print(variant, hashlib.sha256(executable.read_bytes()).hexdigest(), f'{boundaries} boundary links,',
              result['message'], flush=True)


if __name__ == '__main__':
    main()
