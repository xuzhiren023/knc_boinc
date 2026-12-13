"""Validate a downloaded S13-18 card job (release or candidate) and compare it with the other build if returned."""
import argparse
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tests'))
sys.path.insert(0, str(ROOT / 'packaging'))
from check_package import compiler_record, identity, split_record
from compare_initial_bodies import BODY, compare
from test_40k_steps import likelihoods

CASES = ('core-small', 'real-steps', '40k-steps')
# Generation-only captures on the full inputs; frozen SHA-256 from S9-05 (117676) and S13-14 (40k).
BODIES = {'117676': (110000, 'd09e23bcd50852add7f7bea4f8c9e68f6d18e4d39b2a302503d4bceaad23209f'),
          '40k': (40000, 'd00c1b11c8fea9b8d89446784a8689b3a6a35a793c466b1da6670525e0298da3')}
VARIANTS = ('release', 'candidate')


def match(path, baseline):
    values, expected = likelihoods(path), likelihoods(baseline)
    for tag, value in expected.items():
        if values[tag] != value:
            raise ValueError(f'{path}: {tag} expected {value} from {baseline}, got {values[tag]}')


def validate(results, variant):
    variants = [variant] + [v for v in VARIANTS if v != variant and (results / v / 'receipt.json').is_file()]
    for v in variants:
        job = results / v
        receipt = json.loads((job / 'receipt.json').read_text())
        if receipt['exit_code'] != 0:
            raise ValueError(f'{job}: card job exited {receipt["exit_code"]}')
        for case in CASES:
            path = job / f'claude-{case}.log'
            match(path, ROOT / 'workunits' / case / 'reference.txt')
            if v != variant:
                match(path, results / variant / path.name)
        for case, (count, digest) in BODIES.items():
            path = job / f'claude-{case}.bin'
            got = compare(path, path, count)  # size check and digest
            if got != digest:
                raise ValueError(f'{path}: initial bodies SHA-256 {got}, frozen {digest}')
    print(f'PASS all eight frozen likelihoods on {", ".join(CASES)} for {", ".join(variants)}')
    print(f'PASS frozen initial bodies (117676, 40k) for {", ".join(variants)}')
    if set(VARIANTS) <= set(variants):
        for case, (count, _) in BODIES.items():
            name = f'claude-{case}.bin'
            digest = compare(results / 'release' / name, results / 'candidate' / name, count)
            print(f'PASS release/candidate {case}: {count * BODY.size} identical bytes, SHA-256 {digest}')
        return 'identical'
    print('Release/candidate body comparison pending the other job.')
    return 'pending'


def provenance(compiler_txt):
    """Prefix path, VERSION text and knc commit (from VERSION's 'knc <hash>') recorded in a package's compiler.txt."""
    lines = Path(compiler_txt).read_text().splitlines()
    fields = dict(line.split('=', 1) for line in lines if '=' in line and not line.startswith('VERSION='))
    version = '\n'.join(line[len('VERSION='):] for line in lines if line.startswith('VERSION='))
    commit = re.match(r'knc ([0-9a-f]{7,40})\b', version)
    # Identity hashes: 'sha256=<hex> <file or tool>' and 'runtime_sha256=<hex> <runtime>', keyed by base name.
    hashes = {}
    for line in lines:
        match = re.fullmatch(r'(?:runtime_)?sha256=(\S+) (\S+)(?: \(-print-prog-name\))?', line)
        if match:
            hashes[match.group(2).rsplit('/', 1)[-1]] = match.group(1)
    return {'knc_prefix': fields['KNC_ROOT'], 'knc_runtime_prefix': fields['KNC_RUNTIME_ROOT'],
            'knc_version': version, 'knc_commit': commit.group(1) if commit else 'unknown (no knc line in VERSION)',
            'knc_identity': hashes}


def same_prefix(left, right):
    """Compare prefixes spelled C:/..., /cygdrive/c/... or /c/..., whatever Python runs this."""
    def canonical(path):
        path = path.replace('\\', '/').rstrip('/')
        match = re.fullmatch(r'/(?:cygdrive/)?([A-Za-z])(/.*)?', path)
        if match:
            path = match.group(1) + ':' + (match.group(2) or '')
        return path.casefold()
    return canonical(left) == canonical(right)


def check_prefix(compiler_txt, prefix):
    recorded = provenance(compiler_txt)
    for key in ('knc_prefix', 'knc_runtime_prefix'):
        if not same_prefix(recorded[key], prefix):
            raise ValueError(f'{compiler_txt}: {key} {recorded[key]} is not PREFIX {prefix}; '
                             f'rebuild with PREFIX={prefix} bash scripts/build-s13-18.sh')
    # Same path is not enough: the prefix may have been reinstalled in place since the candidate was staged.
    # S13-19: the build option and flag lines after the identity block are not part of the prefix identity.
    text = split_record(Path(compiler_txt).read_text())[0]
    runtimes = [line.split()[-1] for line in text.splitlines() if line.startswith('runtime_sha256=')]
    now = compiler_record(recorded['knc_prefix'], recorded['knc_runtime_prefix'],
                          identity(recorded['knc_prefix'], recorded['knc_runtime_prefix'], 'lto1.exe' in recorded['knc_identity']), runtimes)
    for staged, current in zip(text.splitlines(), now.splitlines()):
        if staged != current:
            raise ValueError(f'{compiler_txt}: staged "{staged}" differs from PREFIX {prefix} as installed now '
                             f'("{current}"); rebuild with PREFIX={prefix} bash scripts/build-s13-18.sh')
    if text != now:
        raise ValueError(f'{compiler_txt}: line count differs from PREFIX {prefix} as installed now')
    print(f'PASS staged candidate built with {prefix} as installed now (compiler, assembler, linker, runtimes)')


def record(results, variant, status):
    job = results / variant
    path = job / 'receipt.json'
    receipt = json.loads(path.read_text(encoding='utf8'))
    verdict = 'unverified'
    if status == 0:
        try:
            verdict = validate(results, variant)
        except (ValueError, KeyError, OSError) as exc:
            print(f'FAIL {exc}', file=sys.stderr)
            status = 1
    hashes = {}
    for line in (job / 'binaries.sha256').read_text().splitlines():
        digest, name = line.split()
        hashes[name.lstrip('*')] = digest
    receipt.update(provenance(job / 'compiler.txt'))
    receipt.update(variant=variant, binary_sha256=hashes, validation_exit_code=status, initial_body_pair=verdict)
    temp = path.with_suffix('.tmp')
    temp.write_text(json.dumps(receipt, sort_keys=True) + '\n', encoding='utf8')
    temp.replace(path)
    return status


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('results', type=Path, nargs='?')
    parser.add_argument('variant', choices=VARIANTS, nargs='?')
    parser.add_argument('--record', type=int, metavar='RUN_STATUS',
                        help='append build provenance and this validation result to the runner receipt')
    parser.add_argument('--check-prefix', nargs=2, metavar=('COMPILER_TXT', 'PREFIX'),
                        help='refuse a staged build whose compiler.txt names another prefix')
    args = parser.parse_args()
    try:
        if args.check_prefix:
            check_prefix(*args.check_prefix)
        elif args.record is not None:
            sys.exit(record(args.results, args.variant, args.record))
        else:
            validate(args.results, args.variant)
    except (ValueError, KeyError, OSError) as exc:
        sys.exit(f'FAIL {exc}')
