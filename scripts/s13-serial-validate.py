"""S13-17: validate one card job directory, or summarize a results directory.

Usage: python scripts/s13-serial-validate.py JOB_DIR VARIANT
       python scripts/s13-serial-validate.py --summary RESULTS_DIR
Every variant: all eight 40k-steps likelihoods equal the stock reference; post-setup seconds from the
phase timers (whole_run - setup) and the step-loop phases. *-overhead variants also: 128 instrumented
steps with a consistent accounting (tests/check_s13_overhead.py) and the serial attribution by label
(tests/check_s13_serial.py), region labels named from the variant's binary.
Summary: per-step figures of each present variant and the minutes per real 40k task: 54,644 steps, of
which 2,142 (3.92%, BestLikeStart 0.98/1.02) run the likelihood; 40k-steps runs it in 6 of 128 steps, so the
likelihood is charged per call and the rest per step.
"""
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tests'))
from test_40k_steps import likelihoods  # noqa: E402
from check_s13_overhead import check  # noqa: E402
from check_s13_serial import serial_rows  # noqa: E402

REFERENCE = ROOT / 'workunits/40k-steps/reference.txt'
STEPS = 128
REAL_STEPS = 54644
REAL_LIKELIHOOD_CALLS = 2142
VARIANTS = ('release-timers', 'new-timers', 'release-overhead', 'new-overhead')
PHASE = re.compile(r'^PHASE (\S+) (\S+) (\d+)$', re.M)


def phases(log):
    return {name: (float(s), int(n)) for name, s, n in PHASE.findall(Path(log).read_text(errors='replace'))}


def validate(job, variant):
    log = job / f'claude-{variant}.log'
    if likelihoods(log) != likelihoods(REFERENCE):
        raise ValueError(f'{log}: likelihoods differ from the stock reference')
    ph = phases(log)
    post = ph['whole_run'][0] - ph['setup'][0]
    lines = [f'TIMERS {variant} setup_s={ph["setup"][0]:.3f} post_setup_s={post:.3f} '
             f'post_setup_ms_per_step={post * 1e3 / STEPS:.3f} '
             + ' '.join(f'{k}={ph[k][0]:.4f}/{ph[k][1]}' for k in
                        ('nbMakeTree', 'nbMapForceBody', 'get_likelihood', 'tree_threadTree', 'checkpoint_write')
                        if k in ph)]
    if variant.endswith('-overhead'):
        lines.append(check(log, REFERENCE, STEPS, 240, ph['get_likelihood'][1] if variant.startswith('new') else 0))
        binary = ROOT / f'build/s13-serial/card-{variant}/milkyway_nbody.mic'
        n, serial, rows = serial_rows(log, binary, STEPS)
        lines.append(f'SERIAL_TOTAL {variant} serial_ms={serial * 1e3 / n:.3f}')
        for label, calls, s in rows:
            lines.append(f'SERIAL {variant} {label} ms_per_step={s * 1e3 / n:.3f} calls={calls} '
                         f'ms_per_call={s * 1e3 / max(calls, 1):.3f} share={100 * s / serial:.1f}%')
    lines.append(f'PASS {variant}: eight likelihoods exact')
    return lines


def summary(results):
    post, like = {}, {}
    for variant in VARIANTS:
        log = results / variant / f'claude-{variant}.log'
        if log.is_file():
            ph = phases(log)
            post[variant] = (ph['whole_run'][0] - ph['setup'][0]) * 1e3 / STEPS
            s, n = ph.get('get_likelihood', (0.0, 0))
            like[variant] = (s * 1e3, n)
            print(f'{variant:18s} post-setup {post[variant]:8.3f} ms/step  setup {ph["setup"][0]:8.1f} s  '
                  f'likelihood {s * 1e3 / max(n, 1):8.3f} ms/call x {n}')
    for kind in ('timers', 'overhead'):
        a, b = f'release-{kind}', f'new-{kind}'
        if a in post and b in post:
            (la, na), (lb, nb) = like[a], like[b]
            rest_a, rest_b = post[a] - la / STEPS, post[b] - lb / STEPS
            saved = ((rest_a - rest_b) * REAL_STEPS + (la / max(na, 1) - lb / max(nb, 1)) * REAL_LIKELIHOOD_CALLS) / 6e4
            print(f'{kind}: {post[a]:.3f} -> {post[b]:.3f} ms/step ({100 * (post[b] - post[a]) / post[a]:+.1f}%); '
                  f'per real 40k task: {saved:.1f} min saved ({REAL_STEPS} steps, {REAL_LIKELIHOOD_CALLS} likelihood calls)')


def main():
    if sys.argv[1] == '--summary':
        summary(Path(sys.argv[2]))
        return
    job, variant = Path(sys.argv[1]), sys.argv[2]
    if variant not in VARIANTS:
        sys.exit(f'FAIL unknown variant {variant}')
    try:
        for line in validate(job, variant):
            print(line)
    except (OSError, ValueError, KeyError) as error:
        sys.exit(f'FAIL {error}')


if __name__ == '__main__':
    main()
