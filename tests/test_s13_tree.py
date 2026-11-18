"""Verify tree identity, then run the S13-11 force-stream and stock-oracle checks."""
from pathlib import Path
import re
import struct
import sys

from test_s13_walk import CASES, check as check_walk

ROOT = Path(__file__).resolve().parents[1]
RUNS = ROOT / 'runs/s13-tree'
TREE = re.compile(r'^TREE_IDENTITY step=(\d+) cells=(\d+) nodes=(\d+) PASS$', re.M)
FRONTIER = re.compile(r'^TREE_FRONTIER step=(\d+) threads=(\d+) jobs=\d+ '
                      r'top=\d+ bodies=\d+ max=(\d+) limit=(\d+)$', re.M)


def check_tree(log, case, variant):
    bodies, maps = CASES[case]
    steps = [0, *range(maps - 1)]
    text = log.read_text()
    frontier = [tuple(map(int, row)) for row in FRONTIER.findall(text)]
    if [row[0] for row in frontier] != steps:
        raise ValueError(f'{case}/{variant} missing frontier maps')
    limit = max(2, bodies // (8 if variant == 'tree' else 32))
    for step, team, maximum, observed in frontier:
        if team != 8 or observed != limit or not (0 < maximum <= limit):
            raise ValueError(f'{case}/{variant} step {step} expected 8-thread frontier '
                             f'limit {limit}, observed team {team}, limit {observed}, max {maximum}')
    identity = [tuple(map(int, row)) for row in TREE.findall(text)]
    if [step for step, _, _ in identity] != steps or any(
            cells <= 0 or nodes != cells + bodies for _, cells, nodes in identity):
        raise ValueError(f'{case}/{variant} incomplete tree identity proof')
    return identity


def compare_node_bytes(runs, case, maps):
    # counts, octant masks, canonical Next IDs, then typed physical fields.
    # Both proof builds use binary64 and all three workunits request quads.
    base, tree = (runs / v / case / 'nodes.bin' for v in ('release', 'tree'))
    with base.open('rb') as a, tree.open('rb') as b:
        for index, (_, cells, nodes) in enumerate(maps):
            header = struct.pack('=QQ', cells, nodes)
            if a.read(16) != header or b.read(16) != header:
                raise ValueError(f'{case} tree header mismatch at map {index}')
            # All nodes carry 64 bytes of labels, Next and physical data.
            # Cells add a mask, Rcrit2 and six quad entries. Bodies add velocity.
            remaining = 121 * cells + 88 * (nodes - cells)
            while remaining:
                length = min(remaining, 1024 * 1024)
                actual = a.read(length)
                if len(actual) != length or actual != b.read(length):
                    raise ValueError(f'{case} node byte mismatch or short map {index}')
                remaining -= length
        if a.read(1) or b.read(1):
            raise ValueError(f'{case} extra tree data')


def main(runs):
    for case in CASES:
        release, candidate = (check_tree(runs / v / case / 'stderr.txt', case, v)
                              for v in ('release', 'tree'))
        if release != candidate:
            raise ValueError(f'{case} release/candidate node counts differ')
        compare_node_bytes(runs, case, release)
        print(f'PASS {case} all node bytes and both serial tree checks on {len(release)} maps')
    check_walk(runs, 'tree')


if __name__ == '__main__':
    try:
        main(Path(sys.argv[1]) if len(sys.argv) > 1 else RUNS)
    except (OSError, ValueError) as exc:
        sys.exit(f'FAIL {exc}')
