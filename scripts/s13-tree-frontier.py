"""Count work on the captured 40k tree at both team sizes, before timing on KNC."""
import argparse
import heapq
from pathlib import Path
import runpy


def count(nodes, root, sizes, threads, limit):
    jobs = []
    top = visits = spine = 0
    node = root
    while node:
        _, after, child, _ = nodes[node]
        if child is not None:
            if sizes[node] > limit:
                top += 1
                visits += sizes[node]
                node = child
                continue
            jobs.append(sizes[node])
            # The final child's successor equals its parent's successor.
            while child:
                while nodes[child][1] != after:
                    child = nodes[child][1]
                spine += 1
                child = nodes[child][2]
        node = after
    load = [0] * threads
    for size in sorted(jobs, reverse=True):
        heapq.heapreplace(load, load[0] + size)
    return len(jobs), top, visits, spine, max(load)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('capture', nargs='?', type=Path,
                        default=Path('runs/s13-tree/release/40k-steps/initial'))
    args = parser.parse_args()
    read_tree = runpy.run_path(str(Path(__file__).with_name('s13-walk-divergence.py')))['tree']
    nodes, root, bodies, _ = read_tree(args.capture)
    sizes = {}
    # Reverse preorder visits every child before its parent.
    for node, (_, after, child, _) in reversed(nodes.items()):
        size = int(child is None)
        while child is not None and child != after:
            size += sizes[child]
            child = nodes[child][1]
        sizes[node] = size
    print('threads  limit  jobs  top  body-level-visits  right-spine-edges  max-worker-bodies')
    for threads in (8, 240):
        for divisor in (4, 2, 1):
            limit = max(2, len(bodies) // (divisor * threads))
            print(threads, limit, *count(nodes, root, sizes, threads, limit))


if __name__ == '__main__':
    main()
