"""Run identical spatial groups through the two complete linked card functions."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import time

from twin_s10_memory_common import load_tree, spatial_order, walk

ROOT = Path(__file__).resolve().parents[1]
B = ROOT / 'build/s13-walk'
OUT = B / 'twin'
CAP = ROOT / 'runs/s13-walk/release/40k-steps/initial'
CYG = Path('/cygdrive/c/Users/xuzhi')
SKILL = CYG / '.claude/skills/knc-twin/scripts'
OBJDUMP = CYG / 'Documents/gcc_knc/.work/_shared/toolchain/cross/bin/k1om-mpss-linux-objdump'


def run(label, argv):
    start = time.monotonic()
    with (OUT / (label + '.log')).open('w') as f:
        cmd = subprocess.run(argv, stdout=f, stderr=subprocess.STDOUT,
                             env=dict(os.environ, PYTHONDONTWRITEBYTECODE='1'))
    with (OUT / 'commands.jsonl').open('a') as f:
        print(json.dumps(dict(label=label, argv=list(map(str, argv)), status=cmd.returncode,
                              seconds=time.monotonic()-start)), file=f)
    if cmd.returncode:
        raise RuntimeError((OUT / (label + '.log')).read_text())


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('packets', type=int, nargs='*', help='indices of spatial packets to replay')
    parser.add_argument('--contexts', type=int, choices=(1, 4),
                        help='hardware threads per core for the selected packets')
    args = parser.parse_args()
    experiments = ([(p, args.contexts or 1) for p in args.packets] if args.packets
                   else [(0, args.contexts or 1), (2500, args.contexts or 4)])
    OUT.mkdir(parents=True, exist_ok=True)
    if not (OUT / 'capabilities/capabilities.json').exists():
        run('capabilities', [sys.executable, SKILL / 'knc_twin.py', 'capabilities',
                             '--out', OUT / 'capabilities'])
    raw, data, layout, get = load_tree(CAP, B / 'layout-x86.s')
    assert layout == load_tree(CAP, B / 'layout-card.s')[2]
    order = spatial_order(raw, layout, get)
    assert 'core' in json.loads((OUT / 'capabilities/capabilities.json').read_text())['scales']
    body_base = int(raw['bodies'], 0)
    root = get(int(raw['state'], 0) + layout[10], '<Q')
    table, output = 0x600000000, 0x600001000
    adapters = {}
    for variant, symbol in [('release', 'nbGravity'), ('walk', 'nbPacketGravity')]:
        binary = B / ('card-' + variant) / 'milkyway_nbody.mic'
        adapter = OUT / (variant + '-adapter.json')
        run('adapt-' + variant, [sys.executable, SKILL / 'from_binary.py', binary, '--function', symbol,
            '--objdump', OBJDUMP, '--out', adapter, '--report', OUT / (variant + '-coverage.json')])
        adapters[variant] = (binary, adapter)

    for packet, contexts in experiments:
        case = f'{packet}-{contexts}ctx'
        for variant, (binary, adapter) in adapters.items():
            kernel = json.loads(adapter.read_text())
            memory = kernel['init'].setdefault('memory', [])
            # Real tree addresses, including both links of every threaded cell.
            for block in raw['blocks']:
                if block:
                    i = block['offset']
                    memory.append(dict(addr=block['addr'], hex=data[i:i+block['length']].hex()))
            kernel['init']['registers'] = {}
            template, = kernel['streams']
            streams, expected, indices = [], [], []
            for thread in range(contexts):
                # Dynamic scheduling uses chunks of four packets. Sample the
                # first packet of each neighboring chunk on this core.
                start = 8 * (packet + 4*thread)
                batch = order[start:start+8]
                if len(batch) != 8 or start < 0:
                    raise ValueError(f'packet {packet} exceeds the capture for {contexts} contexts')
                targets = [body_base + i*raw['body_bytes'] for i in batch]
                pointers = table + 64*thread
                out = output + 256*thread
                memory.append(dict(addr=hex(pointers), hex=struct.pack('<8Q', *targets).hex()))
                if variant == 'release':
                    regs = [dict(rdi=hex(out+32*i), rsi=raw['ctx'], rdx=raw['state'], rcx=hex(p))
                            for i, p in enumerate(targets)]
                else:
                    regs = [dict(rdi=hex(out), rsi=raw['ctx'], rdx=hex(root), rcx=hex(pointers), r8=8)]
                streams.append(dict(template, context=thread, init=dict(registers={}),
                                    calls_table=[dict(registers=r) for r in regs]))
                expected.extend(dict(addr=hex(out+32*i), hex=struct.pack('<3d', *walk(raw, layout, get, j)[0]).hex())
                                for i, j in enumerate(batch))
                indices.extend(batch)
            kernel['streams'] = streams
            kernel['expected'] = dict(memory=expected)
            if variant == 'walk':
                kernel['expected']['registers'] = {str(t): {'rax': 0} for t in range(contexts)}
            kernel.pop('memory_default', None)
            kernel.update(entry='function', numerical_policy=dict(rounding='rn', ftz=False, daz=False,
                x87_control_word='0x027f'), scenario=dict(memory=dict(type='line_tracking', cold_level='memory'),
                branch=dict(type='all_predicted')), unit_of_work=dict(count=len(indices),
                description=f'{case} initial 40k-steps spatial targets'))
            kernel['provenance']['walk_packet'] = dict(indices=indices, binary_sha256=digest(binary),
                snapshot_sha256=digest(CAP.with_suffix('.bin')), expected='independent binary64 scalar walk')
            key = f'{variant}-{case}'
            path = OUT / (key + '.json')
            path.write_text(json.dumps(kernel))
            run(key, [sys.executable, SKILL / 'knc_twin.py', 'simulate', path, '--profile',
                'card-7120-measured', '--scale', 'core', '--max-seconds', '600', '--max-steps',
                '4000000', '--no-issue-log', '--out', OUT / key, '--force'])
            result = json.loads((OUT / key / 'result.json').read_text())
            print(key, result['message'], result['functional_check'], flush=True)
            if result['status'] != 'ok' or result['functional_check']['status'] != 'ok':
                raise RuntimeError('incomplete simulation or failed independent oracle: ' + key)
        label = f'compare-{case}'
        run(label, [sys.executable, SKILL / 'knc_twin.py', 'compare',
            OUT / f'release-{case}/result.json', OUT / f'walk-{case}/result.json',
            '--out', OUT / label, '--force'])


if __name__ == '__main__':
    main()
