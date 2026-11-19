"""Check one generation-only card log of S13-07 (a -stats variant or hoist-check) and print its figures.

The body hash is FNV-1a over the 40,000 seven-double body records after both center-of-mass corrections;
the reference is the x86 exact scalar release profile (tests/references/s13-setup.json)."""
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]


def check_setup_hash(log, case):
    """Shipped build with SETUP_HASH=1 (Instrumentation): body hash and chained dSFMT state hash after star setup.

    case is a key of tests/references/s13-setup.json (core-small, real-steps, 40k-steps, 117676)."""
    text = Path(log).read_text(errors='replace')
    reference = json.loads((ROOT / 'tests/references/s13-setup.json').read_text())[case]
    found = re.findall(r'^SETUP_HASH bodies=(\d+) body=(\w+) rng=(\w+)$', text, re.M)
    if len(found) != 1:
        raise ValueError(f'{log}: expected one SETUP_HASH line, found {len(found)} (SETUP_HASH=1 build? star setup finished?)')
    bodies, body, rng = found[0]
    expected = (str(reference['bodies']), reference['body_hash'], reference['rng_hash'])
    if (bodies, body, rng) != expected:
        raise ValueError(f'{log}: bodies {bodies} body {body} rng {rng}; x86 exact profile {expected[0]} {expected[1]} {expected[2]}')
    return f'PASS {log}: {bodies} bodies and {bodies} generator states identical to the x86 exact scalar profile (body {body}, rng {rng})'


def check_job(job, variant):
    """Round 2 job directory (scripts/s13-setup-card-job.sh logs): hashes for -check, likelihoods and PHASE setup otherwise."""
    sys.path.insert(0, str(ROOT / 'tests'))
    from test_40k_steps import likelihoods
    job = Path(job)
    lines = []
    if variant.endswith('-fast-check'):
        for case in ('40k-steps', '117676'):
            lines.append(check_setup_hash(job / f'claude-{case}.log', case))
            wall = re.search(r'^S13_JOB_WALL \S+ (\d+)$', (job / f'claude-{case}.log').read_text(errors='replace'), re.M)
            lines.append(f'{case}: generation-only wall {wall[1] if wall else "?"} s (process start to exit after star setup)')
        return lines
    for case in ('core-small', 'real-steps', '40k-steps'):
        log = job / f'claude-{case}.log'
        reference = ROOT / 'workunits' / case / 'reference.txt'
        values, expected = likelihoods(log), likelihoods(reference)
        wrong = [f'{tag} expected {value}, got {values[tag]}' for tag, value in expected.items() if values[tag] != value]
        if wrong:
            raise ValueError(f'{log}: ' + ', '.join(wrong))
        text = log.read_text(errors='replace')
        setup = re.search(r'^PHASE setup ([\d.]+)', text, re.M)
        whole = re.search(r'^PHASE whole_run ([\d.]+)', text, re.M)
        if not setup or not whole:
            raise ValueError(f'{log}: no PHASE setup / whole_run line (PHASE_TIMERS=1 build?)')
        lines.append(f'PASS {log}: eight likelihoods equal {reference.relative_to(ROOT)}; '
                     f'setup {float(setup[1]):.2f} s, post-setup {float(whole[1]) - float(setup[1]):.2f} s')
    return lines


def main(log, variant=''):
    text = Path(log).read_text(errors='replace')
    reference = json.loads((ROOT / 'tests/references/s13-setup.json').read_text())['40k-steps']
    found = re.search(r'^S13_BODY_HASH=(\w+) bodies=(\d+)$', text, re.M)
    if not found:
        sys.exit(f'FAIL {log}: no S13_BODY_HASH line (did star setup finish?)')
    if (found[1], int(found[2])) != (reference['body_hash'], reference['bodies']):
        sys.exit(f"FAIL {log}: body hash {found[1]} ({found[2]} bodies), x86 exact profile {reference['body_hash']} ({reference['bodies']})")
    checked = re.search(r'^S13_HOIST_CHECK blocks=(\d+) mismatches=0$', text, re.M)
    if variant == 'hoist-check':
        if not checked or int(checked[1]) < 1000000:
            sys.exit(f'FAIL {log}: no completed S13_HOIST_CHECK line')
        print(f'PASS {log}: {checked[1]} node blocks, hoisted kernel bit-identical to the S10-09 kernel on the card')
    counts = dict(re.findall(r'(\w+)=([\d.]+)', re.search(r'^S13_COUNTS (.*)$', text, re.M)[1]))
    seconds = float(re.search(r'^S8_GENERATION_SECONDS=([\d.]+)$', text, re.M)[1])
    waves, evaluated = int(counts['waves']), int(counts['evaluated'])
    wave, prep = float(counts['wave_seconds']), float(counts['prep_seconds'])
    print(re.search(r'^S13_X87_CW=.*$', text, re.M)[0])
    print(f"PASS {log}: {found[2]} bodies identical to the x86 exact scalar profile (hash {found[1]})")
    print(f"star setup {seconds:.2f} s; waves {waves} ({waves / int(found[2]):.2f} per body); integrals evaluated {evaluated}, "
          f"used {counts['used']}, guard replays {counts['replays']}")
    print(f"per wave: {1e6 * wave / waves:.0f} us total, {1e6 * prep / waves:.0f} us preparation, "
          f"{1e6 * float(counts['sum_seconds']) / waves:.0f} us after the team, {1e6 * float(counts.get('plan_seconds', 0)) / waves:.0f} us planning; "
          f"outside waves {seconds - wave:.2f} s; integrals per wave {evaluated / waves:.1f}")


if __name__ == '__main__':
    if sys.argv[1] in ('--setup-hash', '--job'):   # --setup-hash LOG CASE | --job DIR VARIANT
        try:
            if sys.argv[1] == '--setup-hash':
                print(check_setup_hash(sys.argv[2], sys.argv[3]))
            else:
                print(chr(10).join(check_job(sys.argv[2], sys.argv[3])))
        except (ValueError, KeyError, OSError) as error:
            sys.exit(f'FAIL {error}')
    else:
        main(*sys.argv[1:3])
