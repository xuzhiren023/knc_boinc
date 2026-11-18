"""Replay S13-11's measured first packet with each freshly linked packet function."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time

BUILD = Path('build/s13-o3')
OUT = BUILD / 'twin'
USER = Path('/cygdrive/c/Users/xuzhi')
SKILL = USER / '.claude/skills/knc-twin/scripts'
OBJDUMP = USER / 'Documents/gcc_knc/.work/_shared/toolchain/cross/bin/k1om-mpss-linux-objdump'


def run(label, script, *args):
    cmd = [sys.executable, '-B', SKILL / script, *args]
    start = time.monotonic()
    with (OUT / (label + '.log')).open('w') as log:
        result = subprocess.run(cmd, stdout=log, stderr=subprocess.STDOUT)
    row = dict(command=list(map(str, cmd)), status=result.returncode, seconds=time.monotonic()-start)
    with (OUT / 'commands.jsonl').open('a') as log:
        print(json.dumps(row), file=log)
    print(label, result.returncode, round(row['seconds'], 2), flush=True)
    return result.returncode


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / 'commands.jsonl').write_text('')
    if run('capabilities', 'knc_twin.py', 'capabilities', '--out', OUT/'capabilities', '--force'):
        return 1
    capabilities = json.loads((OUT/'capabilities/capabilities.json').read_text())
    assert 'core' in capabilities['scales']
    fixture = Path(sys.argv[1]) if sys.argv[1:] else Path('../S13-11/build/s13-walk/twin/walk-0-1ctx.json')
    sample = json.loads(fixture.read_text())
    source_stream, = sample['streams']
    # Keep only captured inputs. Each new adapter supplies its own ELF sections,
    # symbols and complete instruction stream, including its in-function NOPs.
    packet = sample['provenance']['walk_packet']
    results = []
    for variant in ('O2-new', 'O3-new'):
        exe = BUILD / variant / 'milkyway_nbody.mic'
        adapter = OUT / (variant + '-adapter.json')
        if run('adapt-' + variant, 'from_binary.py', exe, '--function', 'nbPacketGravity',
               '--objdump', OBJDUMP, '--out', adapter, '--report', OUT / (variant+'-coverage.json')):
            continue
        kernel = json.loads(adapter.read_text())
        stream, = kernel['streams']
        for key in ('context', 'init', 'calls_table'):
            stream[key] = source_stream[key]
        kernel['init']['registers'] = sample['init']['registers']
        kernel['init']['memory'].extend(m for m in sample['init']['memory'] if 'comment' not in m)
        for key in ('entry', 'numerical_policy', 'expected', 'scenario', 'unit_of_work'):
            kernel[key] = sample[key]
        kernel.pop('memory_default', None)
        kernel['provenance']['walk_packet'] = dict(packet, binary_sha256=hashlib.sha256(exe.read_bytes()).hexdigest())
        path = OUT / (variant + '.json')
        path.write_text(json.dumps(kernel))
        if run('simulate-' + variant, 'knc_twin.py', 'simulate', path, '--profile', 'card-7120-measured',
               '--scale', 'core', '--max-seconds', '600', '--max-steps', '4000000',
               '--no-issue-log', '--out', OUT / variant, '--force'):
            continue
        result = OUT / variant / 'result.json'
        data = json.loads(result.read_text())
        if data['status'] == 'ok' and data['functional_check']['status'] == 'ok':
            results.append(result)
    if len(results) == 2:
        return run('compare', 'knc_twin.py', 'compare', *results, '--out', OUT/'compare', '--force')
    return 1


if __name__ == '__main__':
    sys.exit(main())
