"""S13-07 knc-twin comparison of the ordered quadrature sum forms (probes/s13_07_ordered_sum.c).

One unit of work is one integral: 112 intervals, inputs resident as the host reference wrote them.
Writes build/s13-setup/twin/<form>-<opt>/ and build/s13-setup/twin/ordered-sum.json."""
import json
from pathlib import Path
import struct
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
P = ROOT / 'build/s13-setup/probes'
OUT = ROOT / 'build/s13-setup/twin'
TWIN = Path('C:/Users/xuzhi/.claude/skills/knc-twin/scripts')
COUNT = 112
ledger = []


def twin(*args):
    start = time.monotonic()
    done = subprocess.run([sys.executable, *map(str, args)], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    ledger.append(dict(command=' '.join(Path(str(a)).name if str(a).startswith(str(TWIN)) else str(a) for a in args),
                       exit=done.returncode, host_seconds=round(time.monotonic() - start, 3)))
    return done


def main():
    data = (P / 'ordered_sum_input.bin').read_bytes()
    sizes = [56 * COUNT, 8 * COUNT, 8 * COUNT, 8 * COUNT, 8 * COUNT, 8]
    assert len(data) == sum(sizes)
    names = ['nodes', 'f0', 'f1', 'f2', 'coef']
    offset = 0
    for name, size in zip(names, sizes):
        (OUT / f'{name}.bin').write_bytes(data[offset:offset + size]); offset += size
    result = struct.unpack('<d', data[offset:])[0]
    addr = dict(nodes='0x100000', f0='0x200000', f1='0x201000', f2='0x202000', coef='0x203000')
    forms = {
        'sum_original': (dict(rdi=addr['nodes'], rsi=COUNT), ['nodes']),
        'sum_distributed': (dict(rdi=addr['nodes'], rsi=COUNT), ['nodes']),
        'sum_strided': (dict(rdi=addr['nodes'], rsi=COUNT), ['nodes']),
        'sum_flat': (dict(rdi=addr['f0'], rsi=addr['f1'], rdx=addr['f2'], rcx=addr['coef'], r8=COUNT), ['f0', 'f1', 'f2', 'coef']),
    }
    rows = []
    # Data level when the summing thread reaches the node records: resident in its L1, or first
    # touched from its L2 or from memory (the records were written by other cores; the twin does
    # not model cache-to-cache transfers, so the two cold scenarios only bracket that cost).
    scenarios = {'l1': dict(type='fixed_level', level='l1'), 'cold-l2': dict(type='line_tracking', cold_level='l2'),
                 'cold-memory': dict(type='line_tracking', cold_level='memory')}
    for opt, level in [(o, s) for o in ('O2', 'O3') for s in scenarios]:
        for form, (registers, arrays) in forms.items():
            if opt == 'O3' and level != 'l1':
                continue
            folder = OUT / f'{form}-{opt}-{level}'
            folder.mkdir(parents=True, exist_ok=True)
            # The vectorized product loop reads zmm7 before writing it (a don't-care merge source).
            live = dict(zmm7=dict(u64_broadcast=0)) if form == 'sum_flat' else {}
            init = dict(name=f'{form} {opt} {level}', entry='function',
                        unit_of_work=dict(description='one ordered quadrature sum of 112 intervals', count=1),
                        numerical_policy=dict(rounding='rn', ftz=False, daz=False, nan_compare='any_nan', x87_control_word='0x027f'),
                        scenario=dict(memory=scenarios[level], branch=dict(type='all_predicted')),
                        init=dict(registers=dict(registers, **live), memory=[dict(addr=addr[a], file=f'../{a}.bin') for a in arrays]),
                        memory_default=0,
                        expected=dict(registers={'0': dict(zmm0=dict(u64=[struct.unpack('<Q', struct.pack('<d', result))[0]] * 8))}))
            (folder / 'init.json').write_text(json.dumps(init, indent=1))
            kernel = folder / 'kernel.json'
            convert = twin(TWIN / 'from_binary.py', P / f'ordered_sum.{opt}.o', '--function', form,
                           '--disassembly', P / f'ordered_sum.{opt}.dis', '--init', folder / 'init.json',
                           '--profile', 'card-7120-measured', '--out', kernel, '--report', folder / 'report.json')
            row = dict(form=form, opt=opt, data=level, convert_exit=convert.returncode)
            if convert.returncode or not kernel.exists():
                row['convert_output'] = convert.stdout[-600:]
                rows.append(row); continue
            for command in ('functional', 'simulate'):
                extra = ['--profile', 'card-7120-measured'] if command == 'simulate' else []
                run = twin(TWIN / 'knc_twin.py', command, kernel, *extra, '--force', '--out', folder / command)
                path = folder / command / 'result.json'
                if not path.exists():
                    row[command] = dict(status='no result', output=run.stdout[-600:]); continue
                r = json.loads(path.read_text())
                keep = {k: r.get(k) for k in ('status', 'message', 'result_class', 'assumptions', 'unsupported', 'limiting_constraints', 'calibration_status')}
                if command == 'simulate':
                    prediction = r.get('prediction') or {}
                    keep['cycles'] = prediction.get('predicted_cycles')
                    keep['dynamic_instructions'] = prediction.get('dynamic_instructions')
                    keep['result_class'] = prediction.get('result_class')
                    keep['message'] = r.get('message')
                    keep['assumed_or_derived'] = [p for p in (r.get('parameters_used') or [])
                                                  if isinstance(p, dict) and p.get('status') in ('assumed', 'derived')]
                row[command] = keep
            rows.append(row)
    (OUT / 'ordered-sum.json').write_text(json.dumps(dict(engine='knc-twin 0.4.0', profile='card-7120-measured', rows=rows, ledger=ledger,
                                                           twin_host_seconds=round(sum(x['host_seconds'] for x in ledger), 3)), indent=1) + '\n')
    for row in rows:
        f, s = row.get('functional', {}), row.get('simulate', {})
        print(row['form'], row['opt'], row['data'], 'convert', row['convert_exit'], 'functional', f.get('status'), 'simulate', s.get('status'),
              (s.get('result_class') or {}).get('class'), s.get('cycles'), f.get('status') != 'ok' and f.get('message') or '', s.get('unsupported') or row.get('convert_output', ''))
    print('twin host seconds', sum(x['host_seconds'] for x in ledger), 'commands', len(ledger))


def invariant():
    """Dynamic library-call counts of the forms in probes/s13_07_invariant_math.c, as compiled for the card.

    The twin executes the KNC code; pow, exp and log are host-library stubs and q_steps has no model, so only the
    call counts are read (the stub cycle figures are placeholders and no timing is reported)."""
    folder = OUT / 'invariant'
    folder.mkdir(parents=True, exist_ok=True)
    (folder / 'model.bin').write_bytes(struct.pack('<5d', 30.0, 9.0, 1.25, 3.0e-4, 2.5))
    (folder / 'r.bin').write_bytes(struct.pack('<64d', *[30.5 + 1.75 * i for i in range(64)]))
    note = 'placeholder: only call counts are read from this run'
    calls = {n: dict(cycles=1, model='libm.f64.' + n, status='assumed', source=note) for n in ('log', 'exp', 'pow')}
    calls['q_steps'] = dict(cycles=1, model='none', status='assumed', source=note)
    (folder / 'calls.json').write_text(json.dumps(calls))
    init = dict(name='cut-off potential, 64 evaluations', entry='function',
                unit_of_work=dict(description='64 cut-off potential evaluations', count=64),
                numerical_policy=dict(rounding='rn', ftz=False, daz=False, nan_compare='any_nan', x87_control_word='0x027f'),
                init=dict(registers=dict(rdi='0x100000', rsi='0x101000', rdx='0x102000', rcx=64),
                          memory=[dict(addr='0x100000', file='model.bin'), dict(addr='0x101000', file='r.bin')]), memory_default=0)
    (folder / 'init.json').write_text(json.dumps(init))
    rows = []
    for form in ('nodes_original', 'nodes_restrict', 'nodes_hoisted'):
        kernel = folder / f'{form}.json'
        convert = twin(TWIN / 'from_binary.py', P / 'invariant.O2.o', '--function', form, '--disassembly', P / 'invariant.O2.dis',
                       '--calls', folder / 'calls.json', '--init', folder / 'init.json', '--profile', 'card-7120-measured', '--out', kernel)
        run = twin(TWIN / 'knc_twin.py', 'simulate', kernel, '--profile', 'card-7120-measured', '--force', '--out', folder / form)
        r = json.loads((folder / form / 'result.json').read_text())
        stubs = (r.get('prediction') or {}).get('stub_calls') or {}
        row = dict(form=form, convert_exit=convert.returncode, status=r['status'],
                   dynamic_instructions=(r.get('prediction') or {}).get('dynamic_instructions'),
                   calls={name: stubs[name]['calls'] for name in sorted(stubs)})
        rows.append(row)
        print(form, row['status'], row['dynamic_instructions'], row['calls'])
    (OUT / 'invariant.json').write_text(json.dumps(dict(engine='knc-twin 0.4.0', note='call counts only; stub costs are placeholders, no timing claimed',
                                                         rows=rows, ledger=ledger, twin_host_seconds=round(sum(x['host_seconds'] for x in ledger), 3)), indent=1) + chr(10))


if __name__ == '__main__':
    invariant() if sys.argv[1:] == ['invariant'] else main()
