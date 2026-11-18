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
    rows = [dict(field.split('=') for field in line.split()[1:])
            for line in log.splitlines() if line.startswith('WALK_PROFILE ')]
    if (maps != 129 or phases['nbMakeTree'][1] != maps or phases['steps'][1] != 128
            or len(rows) != maps * threads):
        raise ValueError('expected setup and 128 forward maps')
    for index in range(maps):
        group = rows[index*threads:(index+1)*threads]
        if ([int(row['thread']) for row in group] != list(range(threads))
                or any(int(row['team']) != threads or int(row['step']) != max(0, index-1)
                       for row in group)
                or sum(int(row['bodies']) for row in group) != 40000):
            raise ValueError(f'incomplete 40000-body map {index}')
        for row in group:
            walk, external, active = (float(row[name]) for name in ('walk', 'external', 'active'))
            if (not all(math.isfinite(t) for t in (walk, external, active))
                    or min(walk, external) < 0 or walk + external > active + 2e-9):
                raise ValueError(f'inconsistent worker timings in map {index}')

    tree = phases['nbMakeTree'][0] - float(initial[1])
    force = phases['nbMapForceBody'][0] - float(initial[2])
    def worker_average(field):
        return sum(float(row[field]) for row in rows[threads:]) / threads
    walk = worker_average('walk')
    external = worker_average('external')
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
