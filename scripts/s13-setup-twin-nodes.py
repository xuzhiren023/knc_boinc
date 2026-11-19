"""S13-07 knc-twin run of the star-setup node kernel as linked for the card (df8_nodes of the
DF_AHEAD card binary, with crlibm log_rn/atan_rn taken into the region), on eight real node
blocks captured from the x86 core-small run (build/s13-setup/twin/nodes/blocks.bin).

One unit of work is one 8-node block. Expected results are the x86 run's eight integrand values."""
import json
from pathlib import Path
import struct
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
N = ROOT / 'build/s13-setup/twin/nodes'
TWIN = Path('C:/Users/xuzhi/.claude/skills/knc-twin/scripts')
ELF = ROOT / 'build/s13-setup/card/ahead/milkyway_nbody.mic'
CALLEES = ['log_rn', 'atan_rn', 'atan_quick.part.0', 'd8_cored_pot', 'd8_cored_den', 'd8_plummer_den.isra.0']
ledger = []


def twin(*args):
    start = time.monotonic()
    done = subprocess.run([sys.executable, *map(str, args)], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    ledger.append(dict(command=' '.join(Path(str(a)).name for a in args[:2]) + ' ' + ' '.join(str(a) for a in args[2:] if not str(a).startswith('C:')),
                       exit=done.returncode, host_seconds=round(time.monotonic() - start, 3)))
    return done


def summary(folder, command):
    path = folder / command / 'result.json'
    if not path.exists():
        return dict(status='no result')
    r = json.loads(path.read_text())
    keep = {k: r.get(k) for k in ('status', 'message', 'assumptions', 'unsupported', 'limiting_constraints')}
    prediction = r.get('prediction') or {}
    if isinstance(prediction, dict):
        for key in ('predicted_cycles', 'predicted_cycles_per_unit', 'dynamic_instructions', 'result_class', 'per_context', 'core_issue_utilization'):
            keep[key] = prediction.get(key)
    keep['assumed_or_derived'] = [p for p in (r.get('parameters_used') or []) if isinstance(p, dict) and p.get('status') in ('assumed', 'derived')]
    return keep


def main():
    data = (N / 'blocks.bin').read_bytes()
    size = struct.unpack_from('<q', data)[0]
    assert size == 240 and len(data) == 8 + 2 * size + 8 * 144
    (N / 'dwarf-a.bin').write_bytes(data[8:8 + size])
    (N / 'dwarf-b.bin').write_bytes(data[8 + size:8 + 2 * size])
    records = []
    for i in range(8):
        base = 8 + 2 * size + 144 * i
        (N / f'x{i}.bin').write_bytes(data[base:base + 64])
        energy, dark = struct.unpack_from('<Qq', data, base + 64)
        records.append(dict(energy=energy, dark=dark, f=list(struct.unpack_from('<8Q', data, base + 80))))
    def registers(i):
        return dict(rdi=hex(0x20000000 + 0x100 * i), rsi=8, rdx='0x20002000', rcx='0x20002100', r8=records[i]['dark'],
                    r9=hex(0x20001000 + 0x100 * i), zmm0=dict(u64_broadcast=records[i]['energy']))
    def memory(blocks):
        return ([dict(addr='0x20002000', file='dwarf-a.bin'), dict(addr='0x20002100', file='dwarf-b.bin')] +
                [dict(addr=hex(0x20000000 + 0x100 * i), file=f'x{i}.bin') for i in blocks])
    def expected(blocks):
        return [dict(addr=hex(0x20001000 + 0x100 * i), u64=records[i]['f']) for i in blocks]
    init = dict(name='df8_nodes, one real block', entry='function',
                unit_of_work=dict(description='one 8-node block of the star-setup integrand (5-point stencils, exact scalar log/atan per lane)', count=1),
                numerical_policy=dict(rounding='rn', ftz=False, daz=False, nan_compare='bits', x87_control_word='0x027f'),
                init=dict(registers=registers(0), memory=memory([0])), memory_default=0,
                expected=dict(memory=expected([0])))
    (N / 'init.json').write_text(json.dumps(init, indent=1))
    args = [TWIN / 'from_binary.py', ELF, '--function', 'df8_nodes', '--disassembly', N / 'ahead.dis']
    for callee in CALLEES:
        args += ['--with-callee', callee]
    # The one executed external call copies the 64 result bytes to the caller's array (memcpy@plt). No measured
    # cost exists for it; the stub cost below is an assumption, under 0.1% of the block.
    (N / 'calls.json').write_text(json.dumps(dict(memcpy=dict(cycles=40, cycles_per_byte=0.25, model='memcpy', status='assumed',
        source='S13-07 engineer assumption (the input-format.md example values); one 64-byte copy per block'))))
    convert = twin(*args, '--calls', N / 'calls.json', '--init', N / 'init.json', '--profile', 'card-7120-measured', '--out', N / 'kernel-1.json', '--report', N / 'report.json')
    print('convert', convert.returncode, convert.stdout[-700:])
    rows = dict(convert_exit=convert.returncode, convert_output=convert.stdout[-1500:])
    if convert.returncode == 0:
        kernel = json.loads((N / 'kernel-1.json').read_text())
        # The adapter lists registers its first-order scan sees read before written and gives them integer zero
        # placeholders; a zmm placeholder must be an object. Zero them explicitly (recorded here; the functional
        # check against the x86 results shows whether any of them matters).
        placeholders = []
        for scope in [kernel['init']] + [s.get('init', {}) for s in kernel['streams']]:
            for name, value in scope.get('registers', {}).items():
                if name.startswith('zmm') and not isinstance(value, (dict, str)):
                    scope['registers'][name] = dict(u64_broadcast=0)
                    placeholders.append(name)
        rows['zeroed_placeholder_registers'] = sorted(set(placeholders))
        (N / 'kernel-1.json').write_text(json.dumps(kernel))
        base_memory = [m for m in kernel['init']['memory'] if not str(m.get('file', '')).startswith(('x', 'dwarf'))]
        stream = kernel['streams'][0]

        def build(name, blocks):
            # One context per listed block: contexts of one core, as the card runs four threads per core.
            k = dict(kernel, name=f'df8_nodes, {len(blocks)} context(s), real blocks {blocks}')
            k['unit_of_work'] = dict(kernel['unit_of_work'], count=len(blocks))
            k['streams'] = [dict(stream, context=c, init=dict(registers=registers(b))) for c, b in enumerate(blocks)]
            k['init'] = dict(kernel['init'], registers={n: v for n, v in kernel['init']['registers'].items() if n not in registers(0)},
                             memory=base_memory + memory(blocks))
            k['expected'] = dict(memory=expected(blocks))
            (N / f'{name}.json').write_text(json.dumps(k))
            folder = N / name
            twin(TWIN / 'knc_twin.py', 'functional', N / f'{name}.json', '--force', '--out', folder / 'functional')
            twin(TWIN / 'knc_twin.py', 'simulate', N / f'{name}.json', '--profile', 'card-7120-measured', '--force', '--out', folder / 'simulate')
            rows[name] = dict(blocks=list(blocks), functional=summary(folder, 'functional'), simulate=summary(folder, 'simulate'))
            for command in ('functional', 'simulate'):
                r = rows[name][command]
                print(name, command, r.get('status'), (r.get('message') or '')[:300])
            return rows[name]['simulate'].get('status') == 'ok'

        good = [b for b in range(8) if build(f'block-{b}', [b])]
        if len(good) >= 4:
            build('contexts-2', good[:2])
            build('contexts-4', good[:4])
    (N / 'node-kernel.json').write_text(json.dumps(dict(engine='knc-twin 0.4.0', profile='card-7120-measured', elf_sha256=__import__('hashlib').sha256(ELF.read_bytes()).hexdigest(),
                                                         callees=CALLEES, rows=rows, ledger=ledger, twin_host_seconds=round(sum(x['host_seconds'] for x in ledger), 3)), indent=1) + chr(10))
    print('twin host seconds', round(sum(x['host_seconds'] for x in ledger), 3), 'commands', len(ledger))


if __name__ == '__main__':
    main()
