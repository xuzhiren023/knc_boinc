"""A split worker row must not shift later maps or move setup into step zero."""
import contextlib
import io
import re
import runpy
from pathlib import Path

summarize = runpy.run_path(str(Path(__file__).resolve().parents[1] /
                               'scripts/profile-40k-steps.py'))['summarize']


def test_interleaving():
    lines = []
    for index in range(129):
        for tid in range(2):
            row = (f'WALK_PROFILE step={max(0, index-1)} thread={tid} team=2 bodies=20000 '
                   'nodes=30000 interactions=26000 cells=24000 walk=0.2 active=0.4 external=0.1')
            if index == 0:
                row = row.replace('walk=0.2', 'walk=0.02').replace('external=0.1', 'external=0.01')
            if index == 3 and tid == 1:
                row = row.replace('cells=24000', 'cells=24Making final checkpoint\n000')
            lines.append(row)
        if index == 0:
            lines.append('INITIAL_GRAVITY tree=1 force=1')
    lines.append('KNC snapshot writes=1 cost_seconds=0.1')
    for name, seconds, calls in [('nbMapForceBody', 81, 129), ('nbMakeTree', 11, 129),
            ('setup', 5, 1), ('whole_run', 105, 1), ('steps', 100, 128),
            ('advancePosVel', 1, 128), ('advanceVelocities', 1, 128),
            ('checkpoint_write', 1, 1), ('final_histogram_likelihood', 1, 1),
            ('get_likelihood', 1, 6)]:
        lines.append(f'PHASE {name} {seconds} {calls}')
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        summarize('\n'.join(lines), 2)
    assert 'malformed rows 1' in out.getvalue()
    assert 'complete forward maps 127/128' in out.getvalue()
    assert re.search(r'tree walk \(mean worker seconds\)\s+25\.600000 s', out.getvalue())
    assert re.search(r'Milky Way acceleration \(mean worker seconds\)\s+12\.800000 s', out.getvalue())


if __name__ == '__main__':
    test_interleaving()
    print('PASS interleaved worker line')
