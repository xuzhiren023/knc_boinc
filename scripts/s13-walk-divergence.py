"""Measure 8-target coherence on the real 40k-steps initial WALK_PROOF tree."""
from pathlib import Path
import json
import struct
from collections import Counter
from itertools import zip_longest

CAP = Path('runs/s13-walk/release/40k-steps/initial')


def tree(capture=CAP):
    meta = json.loads(capture.with_suffix('.json').read_text())
    data = capture.with_suffix('.bin').read_bytes()
    blocks = {int(b['addr'], 0): b['offset'] for b in meta['blocks'] if b}
    layout = meta['layout']
    first = int(meta['bodies'], 0)
    stride = meta['body_bytes']
    bodies = [first + i * stride for i in range(meta['nbody'])]
    body_offset = blocks[first]
    blocks.update((p, body_offset + i * stride) for i, p in enumerate(bodies))
    root, = struct.unpack_from('<Q', data, blocks[int(meta['state'], 0)] + layout[10])
    q = root
    nodes, spatial = {}, []
    while q:
        b = blocks[q]
        pos = struct.unpack_from('<3d', data, b + layout[3])
        kind, = struct.unpack_from('<h', data, b + layout[6])
        after, = struct.unpack_from('<Q', data, b + layout[5])
        more = crit = None
        if kind:
            spatial.append(q)
        else:
            more, = struct.unpack_from('<Q', data, b + layout[8])
            crit, = struct.unpack_from('<d', data, b + layout[7])
        nodes[q] = pos, after, more, crit
        q = after if kind else more
    assert len(spatial) == len(bodies) == 40000
    return nodes, root, bodies, spatial


def sample(nodes, root, targets):
    # Each lane takes its scalar traversal. Union by source address models
    # a depth-first packet that rejoins at Next after processing More.
    visits = Counter()
    opens = Counter()
    hits = Counter()
    traces = []
    for p in targets:
        trace = []
        traces.append(trace)
        (px, py, pz), *_ = nodes[p]
        q = root
        while q:
            (x, y, z), after, more, crit = nodes[q]
            visits[q] += 1
            trace.append(q)
            x, y, z = x-px, y-py, z-pz
            d = z*z + (y*y + x*x)
            if more is not None and d < crit:
                opens[q] += 1
                q = more
            else:
                if q != p:
                    hits[q] += 1
                q = after
    columns = list(zip_longest(*traces))
    mixed = sum(len({q for q in column if q is not None}) > 1 for column in columns)
    return Counter(rounds=len(columns), distinct_cursor_rounds=mixed, steps=len(visits), visits=sum(visits.values()),
                   split=sum(0 < opens[q] < n for q, n in visits.items()),
                   forces=len(hits), hits=sum(hits.values()),
                   full=sum(n == 8 for n in hits.values()))


if __name__ == '__main__':
    nodes, root, generation, spatial = tree()
    for name, order in [('generation', generation), ('spatial', spatial)]:
        total = Counter()
        # Systematic sample across the full map (every 25th packet).
        for start in range(0, len(order), 8*25):
            total.update(sample(nodes, root, order[start:start+8]))
        print(name, '200 packets', dict(total))
        print(f"independent-cursor live lanes {total['visits']/(8*total['rounds']):.3%}, "
              f"different sources {total['distinct_cursor_rounds']/total['rounds']:.3%}")
        print(f"visit occupancy {total['visits']/(8*total['steps']):.3%}, "
              f"force occupancy {total['hits']/(8*total['forces']):.3%}, "
              f"mixed openings {total['split']/total['steps']:.3%}")
