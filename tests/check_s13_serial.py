"""S13-17: attribute the serial gaps of one STEP_OVERHEAD log by source location.

Usage: python tests/check_s13_serial.py LOG [--binary BIN] [--steps N]
The log must carry OVERHEAD_SERIAL lines (src/nbody_step_overhead.c, S13-17 markers). Checks that the
serial labels of the steps scope add up exactly to steps wall - region wall, then prints one row per
label (ms per step, calls, share of the serial time). Labels `after:0x...` are the serial code that
follows a parallel region up to the next marker; they are named from the binary's symbols when given.
"""
import argparse
import os
from pathlib import Path
import re
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from check_s13_overhead import fields, SCOPE  # noqa: E402

SERIAL = re.compile(r'^OVERHEAD_SERIAL (.*)$', re.M)
CYGWIN_BIN = 'C:/Users/xuzhi/Documents/gcc_knc/.work/_shared/toolchain/cygwin/bin'
CARD_NM = 'C:/Users/xuzhi/Documents/gcc_knc/.work/_shared/toolchain/cross/bin/k1om-mpss-linux-nm'


def symbols(binary):
    if not binary:
        return {}
    nm = CARD_NM if str(binary).endswith('.mic') else 'nm'
    env = dict(os.environ, PATH=CYGWIN_BIN + os.pathsep + os.environ.get('PATH', ''))
    try:
        out = subprocess.run([nm, str(binary)], capture_output=True, text=True, check=True, env=env).stdout
    except (OSError, subprocess.CalledProcessError):
        return {}
    table = {}
    for line in out.splitlines():
        parts = line.split()
        if len(parts) == 3 and parts[1] in 'tT':
            table.setdefault(int(parts[0], 16), parts[2])
    return table


def serial_rows(log, binary=None, steps=None):
    text = Path(log).read_text(errors='replace')
    scopes = {f['scope']: f for f in map(fields, SCOPE.findall(text))}
    st = scopes['steps']
    n = int(st['steps'])
    if steps is not None and n != steps:
        raise ValueError(f'{log}: {n} steps, expected {steps}')
    rows = []
    for line in SERIAL.findall(text):
        pairs = dict(item.split('=', 1) for item in line.split())
        rows.append((pairs['label'], int(pairs['calls']), float(pairs['s'])))
    if not rows:
        raise ValueError(f'{log}: no OVERHEAD_SERIAL lines (S13-17 serial markers missing)')
    serial = st['wall_s'] - st['region_wall_s']
    total = sum(r[2] for r in rows)
    if abs(total - serial) > 1e-6 + 1e-6 * serial:
        raise ValueError(f'{log}: serial labels add up to {total:.9f} s, steps scope serial is {serial:.9f} s')
    names = symbols(binary)
    named = []
    for label, calls, s in rows:
        if label.startswith('after:'):
            address = int(label[6:], 16)
            label = 'after:' + names.get(address, label[6:])
        named.append((label, calls, s))
    named.sort(key=lambda r: -r[2])
    return n, serial, named


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('log')
    parser.add_argument('--binary')
    parser.add_argument('--steps', type=int)
    args = parser.parse_args()
    try:
        n, serial, rows = serial_rows(args.log, args.binary, args.steps)
    except (OSError, ValueError, KeyError) as error:
        sys.exit(f'FAIL {error}')
    print(f'SERIAL_TOTAL {args.log} steps={n} serial_ms={serial * 1e3 / n:.3f}')
    for label, calls, s in rows:
        print(f'SERIAL {label:40s} ms_per_step={s * 1e3 / n:9.3f} calls={calls:7d} '
              f'ms_per_call={s * 1e3 / max(calls, 1):9.3f} share={100 * s / serial if serial else 0:5.1f}%')
    print(f'PASS {args.log}: serial labels add up to the steps-scope serial time')


if __name__ == '__main__':
    main()
