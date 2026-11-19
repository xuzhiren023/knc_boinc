"""S13-16 model: per-step fixed cost, scaling and task throughput from the card logs.

Usage: python scripts/s13-overhead-model.py [RESULTS_DIR]   (default runs/card/s13-overhead)
Reads claude-{t240,t120,t60,pairA,pairB}.log (any present) and claude-micro.log, prints:
  1. per variant: step ms split into busy, runtime (fork+sched+join), barrier wait, end imbalance, serial gap;
  2. per region family (force/tree/integration/other) the same split for t240;
  3. libgomp micro costs at each team size and wait policy;
  4. predicted minutes per 40k and 110k task, one task at 240 threads vs two at 120 (pair), and results/day;
  5. ranked shares of the 240-thread step (what the next speed tickets should target).
Task inputs (assumptions, stated in docs/research/s13-16-step-overhead.md): 40k task 54,644 steps and
setup 15.0 min at 240 threads (S13-14). Work that scales with the walk (busy, end imbalance) maps to the real
task by K = 71 min / 13.55 s (S13-10/S13-11: the real 40k step phase vs 40k-steps post-setup, same build);
per-step fixed costs (runtime, barrier wait, serial gaps) are charged once per real step. 110k task:
setup 17.0 min and post-setup 4.5 min at 240 threads (S13-09/S13-14 split of the 1,294 s card task), scaled
by the 40k-steps step ratio. Setup at other thread counts is scaled by the measured 40k-steps setup ratio.
"""
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tests'))
sys.path.insert(0, str(ROOT / 'scripts'))
from check_s13_overhead import fields, SCOPE, SITE  # noqa: E402

STEPS_40K, SETUP_40K_MIN, K_MIN_PER_S = 54644, 15.0, 71.0 / 13.55
STEPS_110K, SETUP_110K_MIN, POST_110K_MIN = 1568, 17.0, 4.5
FAMILY = (('force', ('nbMapForceBody',)),
          ('tree', ('expandBox', 'nbParallelPartition', 'nbPoolInsert', 'nbBalanced', 'nbMakeTree')),
          ('integration', ('advancePosVel', 'advanceVelocities')))
PHASE = re.compile(r'^PHASE (\S+) (\S+) (\d+)$', re.M)


def load(log):
    text = log.read_text(errors='replace')
    scopes = {f['scope']: f for f in map(fields, SCOPE.findall(text))}
    phases = {name: (float(sec), int(calls)) for name, sec, calls in PHASE.findall(text)}
    sites = [fields(s) for s in SITE.findall(text)]
    return scopes, phases, sites


def split(f, steps):
    ms = 1e3 / steps
    runtime = f['fork_s'] + f['sched_s'] + f['join_s']
    return {'step': f['wall_s'] * ms, 'busy': f['busy_s'] * ms, 'runtime': runtime * ms,
            'wait': f['wait_s'] * ms, 'endidle': f['endidle_s'] * ms,
            'serial': (f['wall_s'] - f['region_wall_s']) * ms,
            'regions': f['regions'] / steps, 'barriers': f['barriers'] / steps}


def family(name):
    for fam, keys in FAMILY:
        if any(name.startswith(k) for k in keys):
            return fam
    return 'other'


def main():
    results = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / 'runs/card/s13-overhead'
    logs = {name: results / sub / f'claude-{name}.log'
            for name, sub in (('t240', 't240'), ('t120', 't120'), ('t60', 't60'),
                              ('pairA', 'pair'), ('pairB', 'pair'))}
    data = {name: load(path) for name, path in logs.items() if path.exists()}
    if 't240' not in data:
        sys.exit('FAIL need at least the t240 log')
    print('1. Step split (ms per step; runtime = fork + scheduling calls + join)')
    print('variant  step   busy  runtime  wait  endidle serial regions barriers setup_s')
    per = {}
    for name, (scopes, phases, _) in data.items():
        st = scopes['steps']
        s = split(st, int(st['steps']))
        per[name] = s | {'setup': phases.get('setup', (scopes['setup']['wall_s'], 0))[0]}
        print(f"{name:7} {s['step']:6.2f} {s['busy']:6.2f} {s['runtime']:7.3f} {s['wait']:6.3f} "
              f"{s['endidle']:6.3f} {s['serial']:6.3f} {s['regions']:6.1f} {s['barriers']:7.1f} "
              f"{per[name]['setup']:8.1f}")

    print('\n2. t240 by region family (ms per step)')
    try:
        import importlib.util
        spec = importlib.util.spec_from_file_location('v', ROOT / 'scripts/s13-overhead-validate.py')
        v = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(v)
        names = v.symbols()
    except Exception:  # symbol table is optional
        names = {}
    scopes, phases, sites = data['t240']
    steps = int(scopes['steps']['steps'])
    fams = {}
    for site in sites:
        fam = family(names.get(int(site['fn'], 16), site['fn']))
        acc = fams.setdefault(fam, dict.fromkeys(('calls', 'wall', 'busy', 'runtime', 'wait', 'endidle'), 0.0))
        acc['calls'] += site['calls']
        acc['wall'] += site['wall_s']
        acc['busy'] += site['busy_s']
        acc['runtime'] += site['fork_s'] + site['sched_s'] + site['join_s']
        acc['wait'] += site['wait_s']
        acc['endidle'] += site['endidle_s']
    ms = 1e3 / steps
    for fam, acc in sorted(fams.items(), key=lambda kv: -kv[1]['wall']):
        print(f"{fam:12} regions/step {acc['calls'] / steps:5.2f} wall {acc['wall'] * ms:7.3f} busy "
              f"{acc['busy'] * ms:7.3f} runtime {acc['runtime'] * ms:6.3f} wait {acc['wait'] * ms:6.3f} "
              f"endidle {acc['endidle'] * ms:6.3f}")

    micro = results / 'micro/claude-micro.log'
    if micro.exists():
        print('\n3. libgomp micro (us per construct, median of 7)')
        rows = re.findall(r'^OMPBENCH label=(\S+) threads=\d+ wait=(\S+) construct=(\S+) us=(\S+)',
                          micro.read_text(errors='replace'), re.M)
        table = {}
        for label, wait, construct, us in rows:
            table.setdefault(construct, {})[f'{label}/{wait}'] = float(us)
        cols = sorted({k for r in table.values() for k in r})
        print('construct'.ljust(36) + ' '.join(c.rjust(15) for c in cols))
        for construct, r in table.items():
            print(construct.ljust(36) + ' '.join(f'{r.get(c, float("nan")):15.2f}' for c in cols))

    print('\n4. Task predictions (minutes; results/day on the card)')
    b = per['t240']

    def task(v):
        steps = 128
        variable = (v['busy'] + v['endidle']) * steps / 1e3
        fixed = v['runtime'] + v['wait'] + v['serial']
        m40 = (SETUP_40K_MIN * v['setup'] / b['setup'] + K_MIN_PER_S * variable
               + STEPS_40K * fixed / 6e4)
        m110 = SETUP_110K_MIN * v['setup'] / b['setup'] + POST_110K_MIN * v['step'] / b['step']
        return m40, m110
    rows = [('1 x 240 threads', 1, *task(b))]
    for name in ('t120', 't60'):
        if name in per:
            rows.append((f'1 x {name[1:]} threads (whole card)', 1, *task(per[name])))
    if 'pairA' in per and 'pairB' in per:
        slow = max(('pairA', 'pairB'), key=lambda n: per[n]['setup'] + per[n]['step'])
        rows.append(('2 x 120 threads (half card each)', 2, *task(per[slow])))
    for label, tasks, m40, m110 in rows:
        print(f'{label:34} 40k {m40:6.1f} min ({tasks * 1440 / m40:5.1f}/day)   '
              f'110k {m110:6.1f} min ({tasks * 1440 / m110:5.1f}/day)')

    print('\n5. Shares of the 240-thread step (rank for the next speed tickets)')
    shares = {'busy (useful region work)': b['busy'], 'serial gaps between regions': b['serial'],
              'barrier wait inside regions': b['wait'], 'end-of-region imbalance': b['endidle'],
              'OpenMP runtime fork/sched/join': b['runtime']}
    for key, value in sorted(shares.items(), key=lambda kv: -kv[1]):
        fixed = key in ('serial gaps between regions', 'barrier wait inside regions',
                        'OpenMP runtime fork/sched/join')
        minutes = STEPS_40K * value / 6e4 if fixed else K_MIN_PER_S * value * 128 / 1e3
        print(f'{key:34} {value:7.3f} ms  {100 * value / b["step"]:5.1f}%  '
              f'{minutes:5.1f} min per 40k task ({"per-step fixed" if fixed else "scales with walk"})')


if __name__ == '__main__':
    main()
