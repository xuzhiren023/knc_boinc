"""S13-16: check one STEP_OVERHEAD log: eight likelihood tags and a consistent OpenMP accounting.

Usage: python tests/check_s13_overhead.py LOG --reference REF --steps N [--threads T]
Prints one SUMMARY line with the per-step figures used by the model (docs/research/s13-16-step-overhead.md).
"""
import argparse
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_40k_steps import likelihoods  # noqa: E402

SCOPE = re.compile(r'^OVERHEAD_SCOPE (.*)$', re.M)
SITE = re.compile(r'^OVERHEAD_SITE (.*)$', re.M)
CLOCK = re.compile(r'^OVERHEAD_CLOCK ticks_per_s=([0-9.eE+-]+)$', re.M)
PHASE_STEPS = re.compile(r'^PHASE steps \S+ (\d+)$', re.M)
PARTS = ('fork_s', 'busy_s', 'wait_s', 'sched_s', 'endidle_s', 'join_s')


def fields(text):
    pairs = (item.split('=', 1) for item in text.split())
    return {k: (v if k in ('scope', 'fn') else float(v)) for k, v in pairs}


def check(log, reference, steps, threads=None, window_regions=0):
    text = Path(log).read_text(errors='replace')
    expected = likelihoods(Path(reference))
    actual = likelihoods(Path(log))
    if actual != expected:
        raise ValueError(f'{log}: likelihoods differ from {reference}')
    clock = CLOCK.findall(text)
    if len(clock) != 1 or float(clock[0]) <= 0:
        raise ValueError(f'{log}: missing OVERHEAD_CLOCK')
    scopes = {f['scope']: f for f in map(fields, SCOPE.findall(text))}
    for name in ('setup', 'steps', 'tail'):
        if name not in scopes:
            raise ValueError(f'{log}: missing OVERHEAD_SCOPE scope={name}')
    st = scopes['steps']
    if int(st['steps']) != steps:
        raise ValueError(f'{log}: {int(st["steps"])} instrumented steps, expected {steps}')
    phase = PHASE_STEPS.findall(text)
    if phase and int(phase[-1]) != steps:
        raise ValueError(f'{log}: PHASE steps {phase[-1]} disagrees with {steps}')
    for name, f in scopes.items():
        total = sum(f[p] for p in PARTS)
        if abs(total - f['region_wall_s']) > 1e-6 + 1e-6 * f['region_wall_s']:
            raise ValueError(f'{log}: {name} parts {total} != region wall {f["region_wall_s"]}')
        if f['region_wall_s'] > f['wall_s'] * (1 + 1e-9) + 1e-9 or min(f[p] for p in PARTS) < -1e-9:
            raise ValueError(f'{log}: {name} inconsistent times')
        if threads is not None and f['regions'] and not (1 <= f['team_avg'] <= threads):
            raise ValueError(f'{log}: {name} team {f["team_avg"]} outside 1..{threads}')
    # S13-17: SERIAL_GAPS adds one region per likelihood-window step (window_regions of them).
    if st['regions'] <= 0 or (st['regions'] - window_regions) % steps:
        raise ValueError(f'{log}: steps scope has {st["regions"]} regions for {steps} steps')
    sites = [fields(s) for s in SITE.findall(text)]
    if not sites or abs(sum(s['calls'] for s in sites) - st['regions'] - scopes['tail']['regions']) > 0:
        raise ValueError(f'{log}: per-site calls do not add up to the step and tail regions')
    ms = 1e3 / steps
    summary = (f"SUMMARY {log} steps={steps} step_ms={st['wall_s'] * ms:.3f} "
               f"regions_per_step={st['regions'] / steps:g} barriers_per_step={st['barriers'] / steps:g} "
               f"serial_ms={(st['wall_s'] - st['region_wall_s']) * ms:.3f} "
               + ' '.join(f"{p[:-2]}_ms={st[p] * ms:.3f}" for p in PARTS)
               + f" setup_s={scopes['setup']['wall_s']:.3f}")
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('log')
    parser.add_argument('--reference', required=True)
    parser.add_argument('--steps', type=int, required=True)
    parser.add_argument('--threads', type=int)
    parser.add_argument('--window-regions', type=int, default=0)
    args = parser.parse_args()
    try:
        print(check(args.log, args.reference, args.steps, args.threads, args.window_regions))
    except (OSError, ValueError, KeyError) as error:
        sys.exit(f'FAIL {error}')


if __name__ == '__main__':
    main()
