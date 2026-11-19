"""Check one generation-only card log of S13-07 (a -stats variant or hoist-check) and print its figures.

The body hash is FNV-1a over the 40,000 seven-double body records after both center-of-mass corrections;
the reference is the x86 exact scalar release profile (tests/references/s13-setup.json)."""
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]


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
    main(*sys.argv[1:3])
