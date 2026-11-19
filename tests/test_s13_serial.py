"""S13-17 identity: SERIAL_GAPS must not change any result.

For 40k-steps, core-small and real-steps (x86 proof builds, runs/s13-serial/proof/{release,new}/CASE):
- all eight likelihood tags equal (and 40k-steps equals the stock reference, core-small and real-steps the
  pinned references);
- every acceleration map byte-identical (NBODY_WALK_FORCE_DUMP, 129 / 33 / 129 maps);
- every likelihood-window histogram (all bins of all used histograms) and the eleven likelihood components
  byte-identical (NBODY_HIST_DUMP), and at least one window step present;
- the candidate's walk order equal to the serial threaded-tree chase at every map (WALK_ORDER_PROOF log).
"""
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_40k_steps import likelihoods, REFERENCE  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
CASES = {'40k-steps': (40000, 129), 'core-small': (4000, 33), 'real-steps': (20000, 129)}


def same_bytes(a, b, what):
    if not a.is_file() or not b.is_file():
        raise ValueError(f'{what}: missing {a if not a.is_file() else b}')
    if a.stat().st_size == 0 or a.read_bytes() != b.read_bytes():
        raise ValueError(f'{what}: empty or different ({a.stat().st_size} vs {b.stat().st_size} bytes)')
    return a.stat().st_size


def check(runs):
    for case, (bodies, maps) in CASES.items():
        base, new = runs / 'release' / case, runs / 'new' / case
        expected = likelihoods(base / 'stderr.txt')
        if case == '40k-steps' and expected != likelihoods(REFERENCE):
            raise ValueError(f'{case}: release differs from the stock reference')
        if case == 'core-small':
            reference = json.loads((ROOT / 'workunits/core-small/reference.json').read_text())
            if float(expected['search_likelihood']).hex() != reference['likelihood_hex']:
                raise ValueError('core-small: release differs from the pinned generator reference')
        if case == 'real-steps' and float(expected['search_likelihood']).hex() != '-0x1.28d7c277cc14cp+11':
            raise ValueError('real-steps: release differs from the S10-09 exact host reference')
        if likelihoods(new / 'stderr.txt') != expected:
            raise ValueError(f'{case}: likelihood tags differ')
        size = same_bytes(base / 'xyz.bin', new / 'xyz.bin', f'{case} accelerations')
        if size != bodies * 24 * maps:
            raise ValueError(f'{case}: {size} acceleration bytes, expected {maps} maps of {bodies} bodies')
        hist = same_bytes(base / 'hist.bin', new / 'hist.bin', f'{case} window histograms')
        proof = (new / 'proof.log').read_text().splitlines() if (new / 'proof.log').is_file() else []
        order = [line for line in proof if line.startswith('WALK_ORDER_PROOF')]
        if len(order) != maps or any(not line.endswith(' identical') for line in order):
            raise ValueError(f'{case}: walk order proof {len(order)} of {maps} maps identical')
        print(f'PASS {case}: eight tags, {maps} acceleration maps, {hist} histogram bytes, '
              f'walk order identical at {maps} maps')


if __name__ == '__main__':
    try:
        check(Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / 'runs/s13-serial/proof')
    except (OSError, ValueError) as exc:
        sys.exit(f'FAIL {exc}')
