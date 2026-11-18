"""Validate a downloaded S13-14 job and compare it with already returned peers."""
import argparse
from pathlib import Path
import json
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tests'))
from compare_initial_bodies import BODY, compare
from test_40k_steps import likelihoods

CASES = ('core-small', 'real-steps', '40k-steps')
COUNTS = {'117676': 110000, '40k': 40000}
VARIANTS = ('release', 'fast', 'fast-timers')


def match(path, baseline):
    values, expected = likelihoods(path), likelihoods(baseline)
    for tag, value in expected.items():
        if values[tag] != value:
            raise ValueError(f'{path}: {tag} expected {value} from {baseline}, got {values[tag]}')


def validate(results, variant):
    variants = [variant] + [v for v in VARIANTS if v != variant and (results / v).is_dir()]
    for v in variants:
        job = results / v
        receipt = json.loads((job / 'receipt.json').read_text())
        if receipt['exit_code'] != 0:
            raise ValueError(f'{job}: card job exited {receipt["exit_code"]}')
        for case in CASES:
            path = job / f'claude-{case}.log'
            match(path, ROOT / 'workunits' / case / 'reference.txt')
            if v != variant:
                match(path, results / variant / path.name)
        if v != 'fast-timers':
            for case, count in COUNTS.items():
                path = job / f'claude-{case}.bin'
                if path.stat().st_size != count * BODY.size:
                    raise ValueError(f'{path}: expected {count * BODY.size} bytes, got {path.stat().st_size}')
    print(f'PASS all eight frozen likelihoods on {", ".join(CASES)} for {", ".join(variants)}')
    if {'release', 'fast'} <= set(variants):
        for case, count in COUNTS.items():
            name = f'claude-{case}.bin'
            digest = compare(results / 'release' / name, results / 'fast' / name, count)
            print(f'PASS release/fast {case}: {count * BODY.size} identical bytes, SHA-256 {digest}')
        return 'identical'
    print('Initial-body comparison pending both plain jobs.')
    return 'pending'


def record(results, variant, status):
    job = results / variant
    path = job / 'receipt.json'
    receipt = json.loads(path.read_text(encoding='utf8'))
    verdict = 'unverified'
    if status == 0:
        try:
            verdict = validate(results, variant)
        except (ValueError, KeyError, OSError) as exc:
            print(f'FAIL {exc}', file=sys.stderr)
            status = 1
    prefix, commit = (job / 'compiler.txt').read_text().splitlines()
    hashes = {}
    for line in (job / 'binaries.sha256').read_text().splitlines():
        digest, name = line.split()
        hashes[name.lstrip('*')] = digest
    receipt.update(variant=variant, knc_prefix=prefix, knc_commit=commit, binary_sha256=hashes,
                   validation_exit_code=status, initial_body_pair=verdict)
    temp = path.with_suffix('.tmp')
    temp.write_text(json.dumps(receipt, sort_keys=True) + '\n', encoding='utf8')
    temp.replace(path)
    return status


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('results', type=Path)
    parser.add_argument('variant', choices=VARIANTS)
    parser.add_argument('--record', type=int, metavar='RUN_STATUS',
                        help='append build provenance and this validation result to the runner receipt')
    args = parser.parse_args()
    try:
        if args.record is not None:
            sys.exit(record(args.results, args.variant, args.record))
        validate(args.results, args.variant)
    except (ValueError, KeyError, OSError) as exc:
        sys.exit(f'FAIL {exc}')
