"""Generation-only evidence for S13-02. Invoke through s13-exactness.sh."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / 'build/s13/exactness'
RUNS = ROOT / 'runs/s13-exactness'
LUA = ROOT / 'workunits/117676/params.lua'
HIST = ROOT / 'workunits/core-small/OCS_data_2025_north_194.hist'
ARGS = '4.90652 1 0.386382 0.20556 1.74668 0.0420765 46.125 15.623 -215.279 114.242 181.825 353270 1.21041 2.87629'.split()
sys.path.insert(0, str(ROOT / 'tests'))
from compare_initial_bodies import compare


def replace_once(text, old, new):
    if text.count(old) != 1:
        raise ValueError(f'expected one occurrence of {old!r}')
    return text.replace(old, new)


def write_changed(path, data):
    if not path.exists() or path.read_bytes() != data:
        path.write_bytes(data)


def prepare(fault):
    text = (ROOT / 'third_party/milkywayathome_client_196/nbody/src/nbody_mixeddwarf.c').read_text()
    for anchor, insertion in [
        ('#include "nbody_king_model.h"', '#include "quad_capture.h"'),
        ('        GP_RESET();', '        double start = s8_capture_start();'),
    ]:
        text = replace_once(text, anchor, anchor + '\n' + insertion)
    text = replace_once(text, '        /* pushing the bodies */',
                        '        s8_capture_end(start,nbody,x,y,z,vx,vy,vz,masses);\n        /* pushing the bodies */')
    write_changed(BUILD / 'capture.c', text.encode())
    if fault:
        header = (ROOT / 'src/nbody_df_batch.h').read_text()
        decision = 'if(df8_less(u,mw_fabs(dd[k]/maximum)))'
        replacement = r'''real threshold = mw_fabs(dd[k]/maximum);
            static int reported;
            if (!reported && u < threshold && !(u < 0.5*threshold)) {
                fprintf(stderr, "S13_FAULT body=%u u=%a d=%a maximum=%a original=%a fault=%a\n",
                        fault_body, u, dd[k], maximum, threshold, 0.5*threshold);
                reported = 1;
            }
            if(df8_less(u,0.5*threshold))'''
        write_changed(BUILD / 'fault-batch.h', replace_once(header, decision, replacement).encode())
        text = replace_once(text, '#include "nbody_df_batch.h"',
                            'static unsigned fault_body;\n#include "fault-batch.h"')
        text = replace_once(text, '            GP_BODY_START();',
                            '            fault_body = i;\n            GP_BODY_START();')
        write_changed(BUILD / 'fault.c', text.encode())


def generate(profile, folder, lua, fault):
    exe = BUILD / profile / ('fault.exe' if fault else 'capture.exe')
    out = folder / profile
    out.mkdir(parents=True, exist_ok=True)
    bodies = out / 'initial-bodies.bin'
    bodies.unlink(missing_ok=True)
    env = dict(os.environ, S8_INITIAL_BODIES=str(bodies), S8_GENERATION_ONLY='1')
    cmd = [str(exe), '-f', str(lua), '-h', str(HIST), '--seed', '65477096', '--nthreads', '8',
           '--ignore-checkpoint', '--checkpoint-interval=-1', '-np', '14', '-p'] + ARGS
    metadata = dict(argv=cmd, binary_sha256=hashlib.sha256(exe.read_bytes()).hexdigest(),
                    lua_sha256=hashlib.sha256(lua.read_bytes()).hexdigest(),
                    OMP_NUM_THREADS=env['OMP_NUM_THREADS'], S8_GENERATION_ONLY=env['S8_GENERATION_ONLY'])
    (out / 'command.json').write_text(json.dumps(metadata, indent=2) + '\n')
    print(f'Generating {folder.name} with {profile}', flush=True)
    with (out / 'stderr.txt').open('w') as log:
        subprocess.run(cmd, cwd=out, env=env, stdout=log, stderr=subprocess.STDOUT, check=True)
    return bodies


def measure(mode, selected_seed=None):
    smoke = mode in ('smoke', 'fault')
    digests = set()
    if hashlib.sha256(LUA.read_bytes()).hexdigest() != '5d78a653e04e2e8ad7a1cbbecc10e9ccffa9254577262783858d8f847e6d1979':
        raise ValueError('117676 Lua differs from the S9-05 fixture')
    seeds = [34086709] if smoke else range(34086709, 34086716)
    if selected_seed is not None:
        if mode != 'measure' or selected_seed not in seeds:
            raise ValueError('select a matrix seed from 34086709 through 34086715')
        seeds = [selected_seed]
    for seed in seeds:
        folder = RUNS / (mode if smoke else str(seed))
        result = folder / 'result.tsv'
        if mode != 'verify':
            folder.mkdir(parents=True, exist_ok=True)
            result.unlink(missing_ok=True)
        lua = LUA
        if smoke or seed != 34086709:
            text = re.sub(r'^argSeed = 34086709\b', f'argSeed = {seed}', LUA.read_text(), flags=re.M)
            if smoke:
                text = re.sub(r'^(totalBodies\s*= )110000', r'\g<1>32', text, flags=re.M)
                text = re.sub(r'^(totalLightBodies\s*= )10000', r'\g<1>8', text, flags=re.M)
            lua = folder / 'params.lua'
            if mode == 'verify':
                if lua.read_bytes() != text.encode():
                    raise ValueError(f'unexpected Lua for seed {seed}')
            else:
                lua.write_bytes(text.encode())
        profiles = ('release-exact', 'release')
        if mode == 'verify':
            for profile in profiles:
                metadata = json.loads((folder / profile / 'command.json').read_text())
                if (metadata['lua_sha256'] != hashlib.sha256(lua.read_bytes()).hexdigest()
                        or metadata['OMP_NUM_THREADS'] != '8' or metadata['S8_GENERATION_ONLY'] != '1'):
                    raise ValueError(f'capture metadata differs for {seed} {profile}')
            exact, batch = [folder / p / 'initial-bodies.bin' for p in profiles]
        else:
            exact, batch = [generate(p, folder, lua, mode == 'fault' and p == 'release') for p in profiles]
        count = 32 if smoke else 110000
        digest = compare(exact, batch, count, lua == LUA)
        if digest in digests:
            raise ValueError(f'duplicate body stream for seed {seed}')
        digests.add(digest)
        log = (batch.parent / 'stderr.txt').read_text()
        stats = re.search(r'^DF8_GUARD inside=(\d+) nonfinite=(\d+) outside=(\d+) replays=(\d+) min_outside=(\S+)$', log, re.M)
        if not stats:
            raise ValueError('missing vector guard counters')
        inside, nonfinite, outside, replays = map(int, stats.groups()[:4])
        minimum = float(stats[5])
        if not (outside > 0 and 6.7163549441806109e-08 < minimum <= 1 and
                (replays == 0) == (inside + nonfinite == 0) and replays <= inside + nonfinite):
            raise ValueError(f'inconsistent counters: {stats[0]}')
        row = f'{seed}\t{count}\tyes\t{inside}\t{nonfinite}\t{replays}\t{stats[5]}\t{digest}'
        if mode == 'verify':
            if result.read_text().strip() != row:
                raise ValueError(f'recorded result differs for seed {seed}')
        else:
            result.write_text(row + '\n')
        print(row, flush=True)


if __name__ == '__main__':
    if sys.argv[1] == 'prepare':
        prepare(sys.argv[2:] == ['fault'])
    elif sys.argv[1] in ('smoke', 'measure', 'fault', 'verify'):
        measure(sys.argv[1], int(sys.argv[2]) if len(sys.argv) == 3 else None)
    else:
        sys.exit('usage: s13-exactness.sh [smoke|measure|fault|verify]')
