"""Compare all eight emitted likelihood values with the retained stock-equivalent run."""
import argparse
import math
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
REFERENCE = ROOT / 'workunits/40k-steps/reference.txt'
TAG = re.compile(r'<(search_likelihood\w*)>([^<>]+)</\1>')


EXPECTED_TAGS = {'search_likelihood' + suffix for suffix in
                 ('', '_EMD', '_Mass', '_Beta', '_BetaAvg', '_VelAvg', '_Dist', '_Momentum')}


def likelihoods(path):
    pairs = TAG.findall(path.read_text())
    values = dict(pairs)
    if len(pairs) != 8 or values.keys() != EXPECTED_TAGS:
        raise ValueError(f'{path}: expected eight distinct likelihood tags')
    if not all(math.isfinite(float(value)) for value in values.values()):
        raise ValueError(f'{path}: non-finite likelihood')
    return values


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('captures', nargs='*', type=Path,
                        default=[ROOT / 'runs/40k-steps' / name / 'stderr.txt'
                                 for name in ('stock', 'release', 'profile')])
    args = parser.parse_args()
    try:
        expected = likelihoods(REFERENCE)
        for path in args.captures:
            actual = likelihoods(path)
            if actual != expected:
                differences = [f'{name} expected {value}, got {actual[name]}'
                               for name, value in expected.items() if value != actual[name]]
                raise ValueError(f'{path}: ' + ', '.join(differences))
            print(f'PASS {path}: all eight likelihoods match exactly')
    except (OSError, ValueError) as error:
        sys.exit(f'FAIL {error}')


if __name__ == '__main__':
    main()
