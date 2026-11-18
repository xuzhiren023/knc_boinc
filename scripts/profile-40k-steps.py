"""Summarize the 128 forward steps, excluding the initial gravity map."""
import argparse
import math
from pathlib import Path
import re


def summarize(log, threads):
    phases = {name: (float(seconds), int(calls)) for name, seconds, calls in
              re.findall(r'^PHASE (\w+) ([\d.]+) (\d+)$', log, re.M)}
    initial = re.search(r'^INITIAL_GRAVITY tree=([\d.]+) force=([\d.]+)$', log, re.M)
    snapshot = re.search(r'^KNC snapshot writes=(\d+) cost_seconds=([\d.]+)$', log, re.M)
    if not initial or not snapshot or 'checkpoint_write' not in phases:
        raise ValueError('missing initial-map, checkpoint or snapshot measurements')

    maps = phases['nbMapForceBody'][1]
    if maps != 129 or phases['nbMakeTree'][1] != maps or phases['steps'][1] != 128:
        raise ValueError('expected setup and 128 forward maps')

    # The setup map and first forward map both report step zero. The setup
    # marker is emitted after its rows, even if a worker line was truncated.
    fields = 'step thread team bodies nodes interactions cells walk active external'.split()
    groups = [[] for _ in range(maps)]
    malformed = 0
    for setup_map, block in ((True, log[:initial.start()]), (False, log[initial.end():])):
        for line in block.splitlines():
            if 'WALK_PROFILE' not in line:
                continue
            try:
                prefix, *pieces = line.split()
                row = dict(piece.split('=') for piece in pieces)
                if prefix != 'WALK_PROFILE' or len(pieces) != len(fields) or row.keys() != set(fields):
                    raise ValueError
                step, thread, team, bodies, nodes, hits, cells = (int(row[k]) for k in fields[:7])
                walk, external, active = (float(row[k]) for k in ('walk', 'external', 'active'))
                if (not 0 <= step < maps - 1 or (setup_map and step != 0)
                        or team != threads or not 0 <= thread < team or bodies < 0
                        or not 0 <= cells <= hits <= nodes
                        or not all(math.isfinite(t) for t in (walk, external, active))
                        or min(walk, external) < 0 or walk + external > active + 2e-9):
                    raise ValueError
            except (ValueError, KeyError):
                malformed += 1
                continue
            groups[0 if setup_map else step + 1].append((thread, bodies, walk, external))

    def complete(group):
        return (sorted(r[0] for r in group) == list(range(threads))
                and sum(r[1] for r in group) == 40000)

    forward = [group for group in groups[1:] if complete(group)]
    print(f'WALK_PROFILE malformed rows {malformed}, complete setup maps {int(complete(groups[0]))}/1, '
          f'complete forward maps {len(forward)}/{maps-1}')
    if not forward:
        raise ValueError('no complete forward walk maps')
    # Match the inclusive PHASE totals to the same 128-map scope. Only the
    # two per-worker components are estimated when some maps are missing.
    scale = (maps - 1) / len(forward)
    if len(forward) < maps - 1:
        print(f'walk and external totals estimated from complete maps (factor {scale:.6f}); '
              'remaining force time is the corresponding residual')
    tree = phases['nbMakeTree'][0] - float(initial[1])
    force = phases['nbMapForceBody'][0] - float(initial[2])
    walk = sum(r[2] for group in forward for r in group) * scale / threads
    external = sum(r[3] for group in forward for r in group) * scale / threads
    if min(external, walk) <= 0:
        raise ValueError('missing walk or Milky Way acceleration timing')
    setup = phases['setup'][0]
    whole = phases['whole_run'][0]
    post = whole - setup

    parts = {
        'tree build': tree,
        'tree walk (mean worker seconds)': walk,
        'Milky Way acceleration (mean worker seconds)': external,
        'remaining force-map wall time': force - walk - external,
        'position and velocity integration': phases['advancePosVel'][0] + phases['advanceVelocities'][0],
        'in-step likelihood': phases['get_likelihood'][0],
        'final histogram and likelihood': phases['final_histogram_likelihood'][0],
        'checkpoint writes': phases['checkpoint_write'][0],
        'snapshot handling': float(snapshot[2]),
    }
    parts['other post-setup work'] = post - sum(parts.values())
    print(f'whole {whole:.6f} s, setup {setup:.6f} s, post-setup {post:.6f} s')
    print(f'forward force map {force:.6f} s; initial map tree {initial[1]} s, force {initial[2]} s')
    for name, seconds in parts.items():
        print(f'{name:46} {seconds:10.6f} s   {seconds / post:7.3%} of post-setup')
    print(f"likelihood calls {phases['get_likelihood'][1]}, checkpoint writes "
          f"{phases['checkpoint_write'][1]}, snapshots {snapshot[1]}")
    for phase, (seconds, calls) in phases.items():
        if phase.startswith('tree_'):
            print(f'{phase:25} {seconds:.6f} s  count {calls} (includes initial tree)')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('capture', type=Path)
    parser.add_argument('--threads', type=int, required=True, choices=(8, 240))
    args = parser.parse_args()
    summarize(args.capture.read_text(), args.threads)
