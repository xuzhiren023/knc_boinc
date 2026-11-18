"""Check real app results and consecutive complete xyz streams for both builds."""
import json
from pathlib import Path
import sys
from test_40k_steps import likelihoods, REFERENCE

ROOT = Path(__file__).resolve().parents[1]
CASES = {'40k-steps': (40000, 129), 'core-small': (4000, 33), 'real-steps': (20000, 129)}


def check(root, candidate_name='walk'):
    for case, (bodies, maps) in CASES.items():
        base, candidate = (root / variant / case for variant in ('release', candidate_name))
        expected = likelihoods(base / 'stderr.txt')
        if case == '40k-steps' and expected != likelihoods(REFERENCE):
            raise ValueError(f'{case} release differs from the stock reference')
        if case == 'core-small':
            reference = json.loads((ROOT / 'workunits/core-small/reference.json').read_text())
            if float(expected['search_likelihood']).hex() != reference['likelihood_hex']:
                raise ValueError('core-small release differs from pinned generator reference')
        if case == 'real-steps' and float(expected['search_likelihood']).hex() != '-0x1.28d7c277cc14cp+11':
            raise ValueError('real-steps release differs from S10-09 exact host reference')
        if likelihoods(candidate / 'stderr.txt') != expected:
            raise ValueError(f'{case} likelihood mismatch')
        # The diagnostic candidate also evaluates the unpatched 1.96 tree and
        # force map for its first two calls on independent body and tree storage.
        stock = (candidate / 'stock-xyz.bin').read_bytes()
        if len(stock) != 2 * bodies * 24:
            raise ValueError(f'{case} incomplete two-map stock oracle')
        with (base / 'xyz.bin').open('rb') as a, (candidate / 'xyz.bin').open('rb') as b:
            for index in range(maps):
                x, y = a.read(bodies * 24), b.read(bodies * 24)
                if index < 2 and y != stock[index * bodies * 24:(index + 1) * bodies * 24]:
                    raise ValueError(f'{case} pinned 1.96 acceleration mismatch at map {index}')
                if len(x) != bodies * 24 or x != y:
                    raise ValueError(f'{case} acceleration mismatch or short file at map {index}')
            if a.read(1) or b.read(1):
                raise ValueError(f'{case} extra force data')
        print(f'PASS {case} eight tags and {maps} complete acceleration maps')


if __name__ == '__main__':
    try:
        check(ROOT / 'runs/s13-walk')
    except (OSError, ValueError) as exc:
        sys.exit(f'FAIL {exc}')
