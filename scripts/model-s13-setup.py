"""S13-07 card-time model of star setup. Arithmetic on reported card figures and x86 counters;
not a measurement. Usage: python scripts/model-s13-setup.py [case] (default 40k-steps)."""
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
B = ROOT / 'build/s13-setup'
case = sys.argv[1] if len(sys.argv) > 1 else '40k-steps'

# Card inputs (reported, 7120, 240 threads).
SETUP_US_PER_BODY = 350.0e6 / 40000   # ticket S13-07: 40k-steps setup about 350 s with the release (batch) build
ROOT_SEARCH_US = 10.9e6 / 59181       # S10-03 window 6: root/search on the caller, per integral
QUAD_SERIAL_US = 2.3e6 / 59181        # same run: node recurrence plus ordered sum on the caller, per integral
TWIN = json.loads((B / 'twin/ordered-sum.json').read_text())['rows']
SUM_TWIN_US = tuple(next(r['simulate']['cycles'] for r in TWIN if (r['form'], r['opt'], r['data']) == ('sum_original', 'O2', d)) / 1238.0
                    for d in ('l1', 'cold-memory'))   # knc-twin, 112 intervals, data in L1 .. cold from memory
SERIAL_RATIO = 12.0                   # S10-03: one card thread runs this scalar code about 12x slower than a host core
INTERVALS = 112                       # quadrature intervals per integral (S10-10: 42 eight-lane blocks, 336 nodes)
BLOCKS = 3 * INTERVALS / 8.0
THREADS = 240


def load(variant):
    for tag in (variant + '-notrace', variant):
        path = B / 'results' / f'{case}-{tag}.json'
        if path.exists():
            return json.loads(path.read_text())
    raise SystemExit(f'missing result for {case}/{variant}')


def per_body(row):
    c = row['counts']
    n = row['bodies']
    return dict(waves=c['waves'] / n, evaluated=c['evaluated'] / n, used=c['used'] / n,
                outside_us=1e6 * (row['generation_seconds'] - c['wave_seconds']) / n)


def max_blocks(hist, rule):
    """Mean over waves of the largest per-thread block count."""
    total = sum(hist.values())
    return sum(count * rule(int(n)) for n, count in hist.items()) / total


def batch_rule(n):   # dfb_range: 60 four-thread groups, group g serves integral g mod n
    threads = 4 * (60 // n)
    return -(-BLOCKS // threads)


def ahead_rule(n):   # equal contiguous shares of all blocks
    return -(-(n * BLOCKS) // THREADS)


batch, ahead = load('batch'), load('ahead')
# x86 node thread-seconds with and without DF_HOIST (core-small, same blocks): scales the fitted block time.
kinds = [json.loads((B / 'results' / f'core-small-{v}-notrace.json').read_text())['node_class'] for v in ('ahead-class', 'hoist-class')]
HOIST_RATIO = (kinds[1]['inner_seconds'] + kinds[1]['cut_seconds']) / (kinds[0]['inner_seconds'] + kinds[0]['cut_seconds'])
b, a = per_body(batch), per_body(ahead)
out = {}
# Three scenarios for the per-wave costs nobody has measured apart: the team start, mid-wave barrier and join
# (assumed 0, 150, 600 us) trade against the fitted node-block time.
SCENARIOS = ('node-bound', 'central', 'overhead-bound')
for name, prep, sum_us, join in [('node-bound', ROOT_SEARCH_US, SUM_TWIN_US[0], 0.0), ('central', 250.0, 25.0, 150.0),
                                 ('overhead-bound', 2 * ROOT_SEARCH_US, QUAD_SERIAL_US, 600.0)]:
    # Fit the one unknown, the time of one node block on a card thread, to the release build.
    n_b = b['evaluated'] / b['waves']
    outside_b = SERIAL_RATIO * b['outside_us']
    wave_b = (SETUP_US_PER_BODY - outside_b) / b['waves']
    k_b = max_blocks(batch['wave_histogram'], batch_rule)
    t_block = (wave_b - prep - join - sum_us * n_b) / k_b

    def body(waves, integrals, k, serial_sums, outside, block=None):
        n = integrals / waves
        return waves * (prep + join + k * (t_block if block is None else block) + (sum_us * n if serial_sums else sum_us)) + outside

    k_a = max_blocks(ahead['wave_histogram'], ahead_rule)
    outside_a = SERIAL_RATIO * a['outside_us']
    rows = {
        'release (fit)': body(b['waves'], b['evaluated'], k_b, True, outside_b),
        '(a) no integral wasted, same waves': body(b['waves'], b['used'], max(1.0, -(-(b['used'] / b['waves'] * BLOCKS) // THREADS)), True, outside_b),
        '(b) every wave fills 60 cores (3 blocks per thread, used integrals only)':
            body(b['used'] * BLOCKS / (3 * THREADS), b['used'], 3, True, outside_b),
        '(c) serial part beside the waves': body(b['waves'], b['evaluated'], k_b, False, 0.0) - b['waves'] * sum_us,
        '(a)+(b)+(c)': body(b['used'] * BLOCKS / (3 * THREADS), b['used'], 3, False, 0.0),
        'DF_AHEAD (x86 counters)': body(a['waves'], a['evaluated'], k_a, False, outside_a),
        'DF_AHEAD + DF_HOIST (node time x %.3f)' % HOIST_RATIO: body(a['waves'], a['evaluated'], k_a, False, outside_a, HOIST_RATIO * t_block),
    }
    out[name] = dict(prep_us=prep, sum_us=sum_us, join_us=join, node_block_us=t_block, batch_blocks_per_thread=k_b,
                     ahead_blocks_per_thread=k_a, us_per_body=rows)
(B / f'model-{case}.json').write_text(json.dumps(dict(case=case, batch=b, ahead=a, hoist_node_ratio=HOIST_RATIO, model=out), indent=1) + '\n')
print(f"{case}: per body, release waves {b['waves']:.2f}, integrals {b['evaluated']:.1f} (used {b['used']:.1f}), x86 outside-wave {b['outside_us']:.1f} us; "
      f"DF_AHEAD waves {a['waves']:.2f}, integrals {a['evaluated']:.1f}, x86 outside-wave {a['outside_us']:.1f} us")
print('| Term | node-bound | central | overhead-bound |\n| --- | ---: | ---: | ---: |')
for key, label in [('prep_us', 'preparation per wave, us (input)'), ('sum_us', 'ordered sum per integral, us (input)'),
                   ('join_us', 'team start, barrier and join per wave, us (assumed)'), ('node_block_us', 'one node block on a card thread, us (fitted)'),
                   ('batch_blocks_per_thread', 'release: largest per-thread block count, wave mean'),
                   ('ahead_blocks_per_thread', 'DF_AHEAD: largest per-thread block count, wave mean')]:
    print(f"| {label} | " + ' | '.join(f"{out[n][key]:.1f}" for n in SCENARIOS) + ' |')
print('\n| Card model, ms per body (share of release) | node-bound | central | overhead-bound |\n| --- | ---: | ---: | ---: |')
for label in out['central']['us_per_body']:
    cells = []
    for n in SCENARIOS:
        rows = out[n]['us_per_body']
        cells.append(f"{rows[label] / 1000:.2f} ({100 * rows[label] / rows['release (fit)']:.0f}%)")
    print(f'| {label} | ' + ' | '.join(cells) + ' |')
