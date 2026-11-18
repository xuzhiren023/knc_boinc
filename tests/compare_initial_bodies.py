"""Compare S9-05 seven-binary64 body records from two generation-only runs."""
import argparse
import hashlib
from pathlib import Path
import struct
import sys

BODY = struct.Struct('<7d')
REFERENCE = 'd09e23bcd50852add7f7bea4f8c9e68f6d18e4d39b2a302503d4bceaad23209f'


def compare(exact, batch, count, reference=False):
    left, right = exact.read_bytes(), batch.read_bytes()
    for path, data in ((exact, left), (batch, right)):
        if len(data) != count * BODY.size:
            raise ValueError(f'{path}: expected {count * BODY.size} bytes, got {len(data)}')
    if left != right:
        offset = next(i for i, (a, b) in enumerate(zip(left, right)) if a != b)
        index = offset // BODY.size
        def row(data):
            return ' '.join(x.hex() for x in BODY.unpack_from(data, index * BODY.size))
        raise ValueError(f'body {index} (zero-based), field {offset % BODY.size // 8}:\n'
                         f'exact {row(left)}\nbatch {row(right)}')
    digest = hashlib.sha256(left).hexdigest()
    if reference and digest != REFERENCE:
        raise ValueError(f'expected S9-05 {REFERENCE}, got {digest}')
    return digest


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('exact', type=Path)
    p.add_argument('batch', type=Path)
    p.add_argument('count', type=int)
    p.add_argument('--reference', action='store_true')
    args = p.parse_args()
    try:
        print(compare(args.exact, args.batch, args.count, args.reference))
    except (ValueError, OSError) as error:
        sys.exit(f'FAIL: {error}')
