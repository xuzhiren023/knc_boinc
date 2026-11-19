"""S13-07 star-setup evidence on x86: generation only, 8 threads. Invoke through s13-setup.sh."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
B = ROOT / 'build/s13-setup'
RUNS = ROOT / 'runs/s13-setup'
SRC = ROOT / 'third_party/milkywayathome_client_196/nbody/src/nbody_mixeddwarf.c'
ARGS = '4.90652 1 0.386382 0.20556 1.74668 0.0420765 46.125 15.623 -215.279 114.242 181.825 353270 1.21041 2.87629'.split()
ARGS40 = '4.3299 1 0.122833 0.421507 2.68263 0.00869636 45.7938 15.7276 -214.591 108.515 182.023 348831 2.33257 2.38195'.split()
HIST = 'workunits/core-small/OCS_data_2025_north_194.hist'
CASES = {
    'core-small': ('workunits/core-small/params.lua', HIST, '65477096', ARGS, 4000),
    'real-steps': ('workunits/real-steps/params.lua', HIST, '65477096', ARGS, 20000),
    '40k-steps': ('workunits/40k-steps/params.lua', 'workunits/40k/OCS_data_2025_north_194.hist', '133385385', ARGS40, 40000),
}
SEEDS = list(range(34086709, 34086716))
for seed in SEEDS:
    CASES[f'seed-{seed}'] = (f'runs/s13-setup/seed-{seed}/params.lua', HIST, '65477096', ARGS, 110000)
S9_05 = 'd09e23bcd50852add7f7bea4f8c9e68f6d18e4d39b2a302503d4bceaad23209f'
# config/release.env sets DF_AHEAD=1 DF_HOIST=1 since the S13-07 adoption: the baseline variants turn them off.
NO_AHEAD = '-UNBODY_DF_AHEAD -DNBODY_DF_AHEAD=0 -UNBODY_DF_HOIST -DNBODY_DF_HOIST=0'
EXACT = ('-UNBODY_DF_BATCH -DNBODY_DF_BATCH=0 -UNBODY_DF_VECTOR8 -DNBODY_DF_VECTOR8=0 -UNBODY_DF_VECTOR8_GUARD '
         '-DNBODY_DF_VECTOR8_GUARD=0 ' + NO_AHEAD)
AHEAD = '-UNBODY_DF_AHEAD -DNBODY_DF_AHEAD=1 -UNBODY_DF_HOIST -DNBODY_DF_HOIST=0'
HOIST = AHEAD + ' -UNBODY_DF_HOIST -DNBODY_DF_HOIST=1'
# Policy variants are the same source with other compile-time limits.
VARIANTS = {'exact': EXACT, 'batch': NO_AHEAD, 'ahead': AHEAD, 'fault': AHEAD,
            'ahead-depth1': AHEAD + ' -DDFA_DEPTH=1', 'ahead-depth4': AHEAD + ' -DDFA_DEPTH=4',
            'ahead-blind2': AHEAD + ' -DDFA_BLIND=2', 'ahead-blind1': AHEAD + ' -DDFA_BLIND=1',
            'ahead-blind8': AHEAD + ' -DDFA_BLIND=8', 'ahead-dump': AHEAD + ' -DS13_NODE_DUMP', 'ahead-class': AHEAD + ' -DS13_NODE_CLASS',
            'hoist': HOIST, 'hoist-check': HOIST + ' -DS13_HOIST_CHECK', 'hoist-class': HOIST + ' -DS13_NODE_CLASS',
            'hoist-nolog-class': HOIST + ' -DS13_NODE_CLASS -DDFH_SHARE_LOG=0'}


def sha(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def hook(text, pairs):
    for anchor, replacement in pairs:
        if text.count(anchor) != 1:
            raise ValueError(f'expected one occurrence of {anchor!r}')
        text = text.replace(anchor, replacement)
    return text


def write_changed(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    data = text.encode()
    if not path.exists() or path.read_bytes() != data:
        path.write_bytes(data)


def prepare():
    """Diagnostic copies: counters and timers never enter the Performance files."""
    out = B / 'src'
    batch = hook((ROOT / 'src/nbody_df_batch.h').read_text(), [
        ('    DfbJob job[DFB_CAP];', '    s13_wave_begin(n);\n    DfbJob job[DFB_CAP];'),
        ('        for(int j=0;j<n;++j) if(job[j].ready) {\n            size_t lo,hi',
         '        #pragma omp master\n        s13_prep_end();\n        for(int j=0;j<n;++j) if(job[j].ready) {\n            size_t lo,hi'),
        ('    for(int j=0;j<n;++j) {\n        if(!job[j].ready) { out[j]=dist_fun(v[j]',
         '    s13_nodes_end();\n    for(int j=0;j<n;++j) {\n        if(!job[j].ready) { out[j]=dist_fun(v[j]'),
        ('        free(job[j].nodes);\n    }\n\n}', '        free(job[j].nodes);\n    }\n    s13_wave_end();\n}'),
        ('cache->used[i]=1;*d=cache->d[i];', 'cache->used[i]=1;*d=cache->d[i];++s13_used;'),
        ('            if(df8_less(u,mw_fabs(dd[k]/maximum))) {return v;}',
         '            ++s13_used;\n            if(df8_less(u,mw_fabs(dd[k]/maximum))) {return v;}'),
    ])
    write_changed(out / 's13_batch.h', batch)
    ahead = hook((ROOT / 'src/nbody_df_ahead.h').read_text(), [
        ('    DfbJob job[DFA_CAP];', '    s13_wave_begin(n);\n    DfbJob job[DFA_CAP];'),
        ('        #pragma omp barrier\n', '        #pragma omp barrier\n        #pragma omp master\n        s13_prep_end();\n'),
        ('    for(int j=0;j<n;++j)\n        if(!job[j].ready)out[j]=dist_fun(q[j].v,q[j].r,a,b,q[j].dark);\n',
         '    s13_nodes_end();\n    for(int j=0;j<n;++j)\n        if(!job[j].ready)out[j]=dist_fun(q[j].v,q[j].r,a,b,q[j].dark);\n    s13_wave_end();\n'),
        ('#if NBODY_DF_HOIST\n                if(d8_hoist.model==b)df8h_nodes(x,lanes,a,b,job[j].energy,q[j].dark,f);\n                else\n#endif\n'
         '                df8_nodes(x,lanes,a,b,job[j].energy,q[j].dark,f);',
         '                s13_df8(x,lanes,a,b,job[j].energy,q[j].dark,f);'),
        ('    dfa_plan(q,&n);', '    s13_plan_begin();\n    dfa_plan(q,&n);\n    s13_plan_end();'),
        ('    if(dfa_get(s,v,&d))return d;\n    return dfa_pump(s,v,a,b);',
         '    ++s13_used;\n    if(dfa_get(s,v,&d))return d;\n    return dfa_pump(s,v,a,b);'),
    ])
    write_changed(out / 's13_ahead.h', ahead)
    # Deliberate fault for the red run: the memo key ignores the radius.
    write_changed(out / 's13_fault.h', hook(ahead, [
        ('if(s->dark==dark && !memcmp(&s->r,&r,sizeof(r)))', 'if(s->dark==dark && s->n)')]))
    source = hook(SRC.read_text(), [
        ('#include "nbody_king_model.h"', '#include "nbody_king_model.h"\n#include "s13_setup_capture.h"'),
        ('        unsigned int i = 0;', '        double s13_start=s13_capture_start();\n        unsigned int i = 0;'),
        ('            GP_BODY_END();', '            s13_rng_body(prng);\n            GP_BODY_END();'),
        ('        /* pushing the bodies */',
         '        s13_class_report();\n        s13_capture_end(s13_start,nbody,x,y,z,vx,vy,vz,masses);\n        /* pushing the bodies */'),
        ('        *rng=saved;', '        ++s13_replays;\n        *rng=saved;'),
        ('#include "nbody_df_batch.h"', '#include "s13_batch.h"'),
    ])
    for variant in VARIANTS:
        header = 's13_fault.h' if variant == 'fault' else 's13_ahead.h'
        write_changed(out / f'{variant}.c', hook(source, [('#include "nbody_df_ahead.h"', f'#include "{header}"')]))
    for variant, flags in VARIANTS.items():
        write_changed(B / 'flags' / variant, flags + '\n')


def lua_for(case):
    lua = ROOT / CASES[case][0]
    if case.startswith('seed-'):
        seed = int(case[5:])
        text = (ROOT / 'workunits/117676/params.lua').read_text()
        if seed != 34086709:
            text = re.sub(r'^argSeed = 34086709\b', f'argSeed = {seed}', text, flags=re.M)
        lua.parent.mkdir(parents=True, exist_ok=True)
        lua.write_bytes(text.encode())
    return lua


TRACES = {'1': 'full', 'hash': 'hash', '0': 'none'}


def tag_for(variant, trace):
    """Traced runs ('1': full dSFMT states and per-body state hashes; 'hash': per-body hashes only) share one directory."""
    return variant + '-notrace' if trace == '0' else variant


def exe_for(variant):
    return B / 'x86' / f'{variant}.exe'


def check_provenance(directory, exe):
    """The dump in directory must come from the binary that is built now (SHA-256 recorded by run())."""
    record = directory / 'provenance.json'
    if not record.exists():
        raise ValueError(f'{directory}: no provenance.json (rerun with the current build)')
    recorded = json.loads(record.read_text())['binary_sha256']
    if not exe.exists() or recorded != sha(exe):
        raise ValueError(f'{directory}: dump not produced by the current {exe.name} (recorded {recorded[:12]}, '
                         f'built {sha(exe)[:12] if exe.exists() else "missing"})')
    return json.loads(record.read_text())


def result(case, variant, trace='1'):
    """Counters of a retained run, refused unless the current binary produced it."""
    row = json.loads((B / 'results' / f'{case}-{tag_for(variant, trace)}.json').read_text())
    exe = exe_for(variant)
    if row['binary_sha256'] != sha(exe):
        raise ValueError(f'{case}/{variant}: results not produced by the current {exe.name}')
    return row


def run(variant, case, trace='1'):
    lua, hist, seed, args, bodies = CASES[case]
    lua = lua_for(case)
    tag = tag_for(variant, trace)   # timing runs ('0'): no RNG trace or hash
    out = RUNS / case / tag
    out.mkdir(parents=True, exist_ok=True)
    exe = exe_for(variant)
    dump, rng, hashes = out / 'initial-bodies.bin', out / 'rng.bin', out / 'rng-hash.bin'
    for stale in (out / 'provenance.json', dump, rng, hashes):
        stale.unlink(missing_ok=True)
    env = dict(os.environ, OMP_NUM_THREADS='8', OMP_DYNAMIC='FALSE', S8_INITIAL_BODIES=str(dump), S8_GENERATION_ONLY='1')
    for name in ('GOMP_CPU_AFFINITY', 'OMP_PLACES', 'OMP_PROC_BIND', 'S13_RNG_TRACE', 'S13_RNG_HASHES'):
        env.pop(name, None)
    if trace == '1':
        env['S13_RNG_TRACE'] = str(rng)
    if trace in ('1', 'hash'):
        env['S13_RNG_HASHES'] = str(hashes)
    binary_sha256 = sha(exe)
    cmd = [str(exe), '-f', str(lua), '-h', str(ROOT / hist), '--seed', seed, '--nthreads', '8',
           '--ignore-checkpoint', '--checkpoint-interval=-1', '-np', '14', '-p'] + args
    start = time.monotonic()
    with (out / 'stderr.txt').open('w') as log:
        code = subprocess.run(cmd, cwd=out, env=env, stdout=log, stderr=subprocess.STDOUT).returncode
    whole = time.monotonic() - start
    text = (out / 'stderr.txt').read_text()
    if code or not dump.exists():
        sys.exit(f'FAIL {case}/{variant}: exit {code}\n{text[-2000:]}')
    counts = re.search(r'^S13_COUNTS (.*)$', text, re.M)[1]
    if sha(exe) != binary_sha256:
        sys.exit(f'FAIL {case}/{variant}: {exe} changed during the run')
    if trace in ('1', 'hash') and (not hashes.exists() or hashes.stat().st_size != 8 * bodies):
        sys.exit(f'FAIL {case}/{variant}: incomplete generator trace {hashes}')
    row = dict(case=case, variant=variant, trace=TRACES[trace], bodies=bodies, threads=8, binary_sha256=binary_sha256, lua_sha256=sha(lua),
               generation_seconds=float(re.search(r'S8_GENERATION_SECONDS=([\d.]+)', text)[1]), whole_seconds=whole,
               bodies_sha256=sha(dump), body_hash=re.search(r'S13_BODY_HASH=(\w+)', text)[1],
               x87=re.search(r'^S13_X87_CW=.*$', text, re.M)[0], rng_hash=re.search(r'S13_RNG_HASH=(\w+)', text)[1],
               counts={k: float(v) if '.' in v else int(v) for k, v in re.findall(r'(\w+)=([\d.]+)', counts)},
               wave_histogram={int(k): int(v) for k, v in re.findall(r'(\d+)=(\d+)', re.search(r'^S13_WAVE_HIST(.*)$', text, re.M)[1])})
    kinds = re.search(r'^S13_NODE_CLASS (.*)$', text, re.M)
    if kinds:
        row['node_class'] = {k: float(v) if '.' in v else int(v) for k, v in re.findall(r'(\w+)=([\d.]+)', kinds[1])}
        print(kinds[0])
    checked = re.search(r'^S13_HOIST_CHECK blocks=(\d+) mismatches=0$', text, re.M)
    if checked:
        row['hoist_check_blocks'] = int(checked[1])
        print(checked[0])
    guard = re.search(r'^DF8_GUARD (.*)$', text, re.M)
    if guard:
        row['guard'] = guard[1]
    (B / 'results').mkdir(exist_ok=True)
    (B / 'results' / f'{case}-{tag}.json').write_text(json.dumps(row, indent=1) + '\n')
    # Written last: a dump without this record (or with another binary's hash) is refused by compare().
    (out / 'provenance.json').write_text(json.dumps(dict(binary=exe.name, binary_sha256=binary_sha256, trace=TRACES[trace],
                                                         case=case, bodies=bodies), indent=1) + '\n')
    c = row['counts']
    print(f"{case} {variant}: generation {row['generation_seconds']:.2f} s, evaluated {c['evaluated']}, used {c['used']}, "
          f"waves {c['waves']}, wave s {c['wave_seconds']:.2f}, bodies {row['bodies_sha256'][:12]}, rng {row['rng_hash']}", flush=True)


def first_difference(a, b, record):
    with open(a, 'rb') as x, open(b, 'rb') as y:
        index = 0
        while True:
            p, q = x.read(record * 4096), y.read(record * 4096)
            if p != q:
                for k in range(0, max(len(p), len(q)), record):
                    if p[k:k + record] != q[k:k + record]:
                        return index + k // record
            if not p:
                return None
            index += 4096


SHORT = ('core-small', 'real-steps', '40k-steps')   # full dSFMT states traced; the 110,000-body seeds trace per-body hashes


def compare(case, variant):
    """Raises ValueError unless bodies and generator states are identical to the exact scalar profile.

    Both sides are traced runs of the binaries built now (provenance.json); the timing runs (-notrace) are never read.
    Every case needs the per-body dSFMT state hashes; the short cases also need the full states."""
    bodies = CASES[case][4]
    a, b = RUNS / case / 'exact', RUNS / case / variant
    for directory, name in ((a, 'exact'), (b, variant)):
        dump = directory / 'initial-bodies.bin'
        if not dump.exists():
            raise ValueError(f'{case}/{variant}: missing {dump}')
        if dump.stat().st_size != 56 * bodies:
            raise ValueError(f'{dump}: expected {56 * bodies} bytes')
        check_provenance(directory, exe_for(name))
    if case == 'seed-34086709' and sha(a / 'initial-bodies.bin') != S9_05:
        raise ValueError('exact 117676 dump differs from the S9-05 reference')
    body = first_difference(a / 'initial-bodies.bin', b / 'initial-bodies.bin', 56)
    if body is not None:
        raise ValueError(f'{case}/{variant}: first differing body {body} (zero-based)')
    traces = [('rng-hash.bin', 8)] + ([('rng.bin', 3076)] if case in SHORT else [])
    for name, record in traces:
        for directory in (a, b):
            path = directory / name
            if not path.exists() or path.stat().st_size != record * bodies:
                raise ValueError(f'{case}/{variant}: missing or incomplete generator trace {path}')
        state = first_difference(a / name, b / name, record)
        if state is not None:
            raise ValueError(f'{case}/{variant}: first differing RNG state after body {state} ({name})')
    kind = 'full states and hashes' if case in SHORT else 'per-body state hashes'
    return f'PASS {case}/{variant}: {bodies} bodies byte-identical to the exact scalar profile; {bodies} RNG states identical ({kind})'


SHIPPED = {'ahead': 'DF_AHEAD=1', 'hoist': 'DF_AHEAD=1 DF_HOIST=1'}


def shipped_exe(variant):
    return B / f'x86-shipped-{variant}' / 'milkyway_nbody.exe'


def run_shipped(variant, case):
    """The shipped program (make program) with SETUP_HASH=1, generation only: hash lines in stderr.txt."""
    lua, hist, seed, args, bodies = CASES[case]
    lua = lua_for(case)
    out = RUNS / case / f'shipped-{variant}'
    out.mkdir(parents=True, exist_ok=True)
    (out / 'provenance.json').unlink(missing_ok=True)
    exe = shipped_exe(variant)
    binary_sha256 = sha(exe)
    env = dict(os.environ, OMP_NUM_THREADS='8', OMP_DYNAMIC='FALSE', S8_GENERATION_ONLY='1')
    for name in ('GOMP_CPU_AFFINITY', 'OMP_PLACES', 'OMP_PROC_BIND', 'S13_RNG_TRACE', 'S13_RNG_HASHES', 'S8_INITIAL_BODIES'):
        env.pop(name, None)
    cmd = [str(exe), '-f', str(lua), '-h', str(ROOT / hist), '--seed', seed, '--nthreads', '8',
           '--ignore-checkpoint', '--checkpoint-interval=-1', '-np', '14', '-p'] + args
    with (out / 'stderr.txt').open('w') as log:
        code = subprocess.run(cmd, cwd=out, env=env, stdout=log, stderr=subprocess.STDOUT).returncode
    (out / 'provenance.json').write_text(json.dumps(dict(binary=str(exe.relative_to(ROOT)), binary_sha256=binary_sha256,
                                                         exit_code=code, case=case), indent=1) + '\n')
    print(f'{case} shipped-{variant}: exit {code}; ' + ' '.join(re.findall(r'^SETUP_HASH .*$', (out / 'stderr.txt').read_text(), re.M)))


def shipped_log(case, variant):
    out = RUNS / case / f'shipped-{variant}'
    check_provenance(out, shipped_exe(variant))
    return out / 'stderr.txt'


def reference():
    """Tracked hashes of the exact scalar release profile, for checks without the dumps (card logs).

    body_hash: FNV-1a 64 over the body records; rng_hash: FNV-1a 64 chained over the dSFMT state after every body."""
    rows = json.loads((ROOT / 'tests/references/s13-setup.json').read_text())
    for case, name in (('core-small', 'core-small'), ('real-steps', 'real-steps'), ('40k-steps', '40k-steps'), ('seed-34086709', '117676')):
        directory = RUNS / case / 'exact'
        check_provenance(directory, exe_for('exact'))
        data = (directory / 'initial-bodies.bin').read_bytes()
        h = 1469598103934665603
        for byte in data:
            h = ((h ^ byte) * 1099511628211) & 0xFFFFFFFFFFFFFFFF
        row = result(case, 'exact')
        if row['body_hash'] != f'{h:016x}':
            raise ValueError(f'{case}: printed body hash {row["body_hash"]} differs from the dump {h:016x}')
        if name in rows and rows[name]['body_hash'] != row['body_hash']:
            raise ValueError(f'{case}: exact profile body hash changed from the tracked {rows[name]["body_hash"]}')
        rows[name] = dict(bodies=len(data) // 56, body_hash=row['body_hash'], rng_hash=row['rng_hash'],
                          bodies_sha256=hashlib.sha256(data).hexdigest(), exact_binary_sha256=row['binary_sha256'],
                          profile='release-exact (config/release-exact.env), x86, 8 threads, generation only')
    (ROOT / 'tests/references/s13-setup.json').write_bytes((json.dumps(rows, indent=1) + chr(10)).encode())
    print(json.dumps(rows, indent=1))


def table():
    rows = sorted((B / 'results').glob('*.json'))
    print('| Case | Variant | Trace | Gen s (8 thr) | Evaluated | Used | Wasted % | Waves | Waves/body | Integrals/wave | Wave s | Prep s | Sum s | Plan s | Outside waves s |')
    print('| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |')
    for path in rows:
        r = json.loads(path.read_text()); c = r['counts']
        if not c['waves']:
            print(f"| {r['case']} | {r['variant']} | {r.get('trace', 'yes')} | {r['generation_seconds']:.2f} | | | | | | | | | | | {r['generation_seconds']:.2f} |")
            continue
        print(f"| {r['case']} | {r['variant']} | {r.get('trace', 'yes')} | {r['generation_seconds']:.2f} | {c['evaluated']} | {c['used']} | "
              f"{100 * c['wasted'] / c['evaluated']:.1f} | {c['waves']} | {c['waves'] / r['bodies']:.2f} | "
              f"{c['evaluated'] / c['waves']:.1f} | {c['wave_seconds']:.2f} | {c['prep_seconds']:.2f} | {c['sum_seconds']:.3f} | "
              f"{c.get('plan_seconds', 0):.3f} | {r['generation_seconds'] - c['wave_seconds']:.3f} |")


if __name__ == '__main__':
    command = sys.argv[1]
    if command == 'prepare':
        prepare()
    elif command == 'run':
        run(*sys.argv[2:])
    elif command == 'compare':
        try:
            print(compare(*sys.argv[2:4]))
        except ValueError as error:
            sys.exit(f'FAIL {error}')
    elif command == 'run-shipped':
        run_shipped(*sys.argv[2:4])
    elif command == 'table':
        table()
    elif command == 'reference':
        reference()
    else:
        sys.exit('usage: s13-setup.py prepare | run VARIANT CASE [1|hash|0] | run-shipped ahead|hoist CASE | compare CASE VARIANT | table | reference')
