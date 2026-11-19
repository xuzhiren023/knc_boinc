"""S13-16: validate one card job directory and print its figures.

Usage: python scripts/s13-overhead-validate.py JOB_DIR VARIANT
t240/t120/t60/pairA/pairB: all eight 40k-steps likelihoods equal the stock reference, 128 instrumented steps,
consistent accounting (tests/check_s13_overhead.py); then the per-region-site table with symbol names.
micro: every (label, wait policy) run printed all constructs.
"""
import os
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tests'))
from check_s13_overhead import check, fields, SITE  # noqa: E402

REFERENCE = ROOT / 'workunits/40k-steps/reference.txt'
BINARY = ROOT / 'build/s13-overhead/card/milkyway_nbody.mic'
CYGWIN_BIN = 'C:/Users/xuzhi/Documents/gcc_knc/.work/_shared/toolchain/cygwin/bin'
NM = 'C:/Users/xuzhi/Documents/gcc_knc/.work/_shared/toolchain/cross/bin/k1om-mpss-linux-nm'
THREADS = {'t240': 240, 't120': 120, 't60': 60, 'pairA': 120, 'pairB': 120}
STEPS = 128
LABELS = ('t240', 't120', 't60', 'h120')
WAITS = ('default', 'active', 'passive')


def symbols(binary=BINARY):
    try:
        env = dict(os.environ, PATH=CYGWIN_BIN + os.pathsep + os.environ.get('PATH', ''))
        out = subprocess.run([NM, str(binary)], capture_output=True, text=True, check=True, env=env).stdout
    except (OSError, subprocess.CalledProcessError):
        return {}
    table = {}
    for line in out.splitlines():
        parts = line.split()
        if len(parts) == 3 and parts[1] in 'tT':
            table.setdefault(int(parts[0], 16), parts[2])
    return table


def sites(log, names):
    rows = [fields(s) for s in SITE.findall(Path(log).read_text(errors='replace'))]
    rows.sort(key=lambda r: -r['wall_s'])
    lines = []
    for r in rows:
        name = names.get(int(r['fn'], 16), r['fn'])
        lines.append(f"SITE {name} calls={int(r['calls'])} wall_s={r['wall_s']:.4f} "
                     f"busy_s={r['busy_s']:.4f} overhead_s={r['wall_s'] - r['busy_s']:.4f} "
                     f"fork_s={r['fork_s']:.4f} wait_s={r['wait_s']:.4f} sched_s={r['sched_s']:.4f} "
                     f"endidle_s={r['endidle_s']:.4f} join_s={r['join_s']:.4f}")
    return lines


def app(job, name):
    log = job / f'claude-{name}.log'
    print(check(log, REFERENCE, STEPS, THREADS[name]))
    for line in sites(log, symbols()):
        print(line)
    print(f'PASS {name}: eight likelihoods exact, {STEPS} steps accounted')


def micro(job):
    text = (job / 'claude-micro.log').read_text(errors='replace')
    rows = re.findall(r'^OMPBENCH label=(\S+) threads=(\d+) wait=(\S+) construct=(\S+) us=(\S+)', text, re.M)
    constructs = sorted({r[3] for r in rows})
    for label in LABELS:
        for wait in WAITS:
            got = [r for r in rows if r[0] == label and r[2] == wait]
            if len(got) != len(constructs) or len(constructs) < 19:
                raise ValueError(f'micro {label}/{wait}: {len(got)} of {len(constructs)} constructs')
    for construct in constructs:
        cells = ' '.join(f'{label}/{wait}={float(r[4]):.2f}' for label in LABELS for wait in WAITS
                         for r in rows if r[0] == label and r[2] == wait and r[3] == construct)
        print(f'MICRO {construct} us: {cells}')
    print(f'PASS micro: {len(LABELS) * len(WAITS)} runs x {len(constructs)} constructs')


def main():
    job, variant = Path(sys.argv[1]), sys.argv[2]
    try:
        if variant == 'micro':
            micro(job)
        elif variant == 'pair':
            pair = (job / 'claude-pair.log').read_text()
            start = int(re.search(r'S13_16_PAIR start=(\d+)', pair).group(1))
            m = re.search(r'S13_16_PAIR end=(\d+) statusA=(\d+) statusB=(\d+)', pair)
            if not m or m.group(2) != '0' or m.group(3) != '0':
                raise ValueError('pair: a run failed or did not finish')
            for name in ('pairA', 'pairB'):
                app(job, name)
            print(f'PAIR wall_s={int(m.group(1)) - start} (two 40k-steps results)')
        else:
            app(job, variant)
    except (OSError, ValueError, KeyError, AttributeError) as error:
        sys.exit(f'FAIL {variant}: {error}')


if __name__ == '__main__':
    main()
