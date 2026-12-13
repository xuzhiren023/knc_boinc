"""S13-19 exactness guard: the linked card program's imports and math call bindings against variant A.

    python scripts/s13-19-symbols.py VARIANT [--base A] [--stage build/s13-19/card]
    python scripts/s13-19-symbols.py --program DIR --reference DIR [--name NAME]   (make_package.sh's binding gate:
        DIR is a package or staged directory holding milkyway_nbody.mic and the shipped runtimes, or the program)

Reports, for build/s13-19/card/VARIANT/milkyway_nbody.mic:
- DT_NEEDED and RPATH (out of box: the package ships every needed runtime, no libgcov, RPATH unchanged),
- undefined dynamic symbols (what the program takes from glibc, libm, libgomp, libstdc++),
- __knc_vmath_* entries linked into the program (static libknc_vmath.a),
- every call or tail call to a math function, keyed by the source line it was compiled from (host addr2line), so
  inlining, cloning or LTO renaming do not hide a binding change: a line whose math targets differ from A's is a
  binding change (a call moved between glibc and libknc_vmath, or a scalar exp redirect __knc_vmath_exp_1).
  The LTO/PGO rule accepts changes in counts with the same callees and vmath entries, allowing new imports of
  specified exact functions. Other changes require a variant-specific review. @import and @vmath review entries
  name versioned imports and linked vmath symbols, with 0/1 counts.
Exit status 1 if the program's needed libraries or RPATH differ from A's, if it links libgcov or a profiling hook,
or if any math binding changed (the variant then needs NO_BUILTIN_<variant>='fn ...' or is dropped).
"""
import argparse
from collections import defaultdict
from pathlib import Path
import re
import os
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
SHARED = 'C:/Users/xuzhi/Documents/gcc_knc/.work/_shared/toolchain'
CROSS = SHARED + '/cross/bin/k1om-mpss-linux-'
# The cross binutils are Cygwin programs: their DLLs come from the toolchain's Cygwin bin.
ENV = dict(os.environ, PATH=SHARED + '/cygwin/bin' + os.pathsep + os.environ.get('PATH', ''))
LIBM = ('exp exp2 exp10 expm1 log log2 log10 log1p logb pow sqrt cbrt sin cos tan sincos asin acos atan atan2 sinh '
        'cosh tanh asinh acosh atanh hypot fmod remainder remquo erf erfc lgamma tgamma floor ceil round lround trunc '
        'rint lrint llrint llround nearbyint fma fmin fmax fdim fabs frexp ldexp scalbn scalbln modf copysign '
        'nextafter nexttoward ilogb nan '
        # Round 3: complex.h (nbody_caustic.c calls cabs, cpow, csqrt).
        'cabs carg cimag creal conj cproj cexp clog clog10 cpow csqrt csin ccos ctan casin cacos catan csinh ccosh '
        'ctanh casinh cacosh catanh').split()
EXACT_IMPORTS = set('ceil floor trunc round rint nearbyint fabs copysign fmin fmax sqrt frexp ldexp modf'.split())
# crlibm names include directed rounding and its pi-scaled trigonometric functions.
MATH = re.compile(r'^(\w+_r[nduz]|crlibm_(?:init|exit)|__knc_vmath_\w+|__\w+_finite|(?:{})[fl]?)$'.format('|'.join(LIBM)))
CALL = re.compile(r'^\s*([0-9a-f]+):\s+(?:call|jmp)q?\s+[0-9a-f]+ <([^>+]+)(?:\+0x[0-9a-f]+)?>')


def tool(name, *args):
    result = subprocess.run([CROSS + name] + list(args), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            universal_newlines=True, errors='replace', env=ENV)
    if result.returncode != 0:
        raise SystemExit('{} {} failed: {}'.format(name, ' '.join(args), result.stderr.strip()))
    return result.stdout


def short_source(path):
    """Source path from the repository root on (third_party/..., src/..., config/...), else the base name."""
    path = path.replace('\\', '/')
    for marker in ('/third_party/', '/src/', '/config/', '/tests/', '/build/'):
        if marker in path:
            return marker.strip('/') + '/' + path.split(marker, 1)[1]
    return path.rsplit('/', 1)[-1]


def facts(program):
    dynamic = tool('readelf', '-d', '-W', program)
    needed = re.findall(r'\(NEEDED\)\s+Shared library: \[([^\]]+)\]', dynamic)
    rpath = re.findall(r'\((?:RPATH|RUNPATH)\)\s+Library (?:rpath|runpath): \[([^\]]+)\]', dynamic)
    undefined = set()
    for line in tool('readelf', '--dyn-syms', '-W', program).splitlines():
        fields = line.split()
        if len(fields) >= 8 and fields[6] == 'UND' and fields[7]:
            undefined.add(fields[7])
    # LTO can leave undefined dynamic symbols that nothing references (calls folded to instructions after the
    # linker resolved the IR symbol table): only symbols with a relocation are bound imports.
    relocated = set()
    for line in tool('readelf', '-r', '-W', program).splitlines():
        fields = line.split()
        if len(fields) >= 5 and re.fullmatch(r'[0-9a-f]{16}', fields[0]) and fields[2].startswith('R_'):
            relocated.add(fields[4])
    unreferenced = set(n for n in undefined if n.split('@')[0] not in relocated)
    undefined -= unreferenced
    defined = set()
    for line in tool('nm', '--defined-only', program).splitlines():
        fields = line.split()
        if len(fields) == 3:
            defined.add(fields[2])
    vmath = sorted(name for name in defined if name.startswith('__knc_vmath_'))
    profiling = sorted(name for name in defined | undefined if '__gcov_' in name or name.startswith('mcount'))
    # Math call sites keyed by source line. The cross objdump cannot read GCC 16's DWARF 5 line tables; the host
    # Cygwin addr2line (binutils 2.47, any ELF) maps each call address to its innermost source line.
    calls = []
    proc = subprocess.Popen([CROSS + 'objdump', '-d', '--no-show-raw-insn', program], stdout=subprocess.PIPE,
                            universal_newlines=True, errors='replace', env=ENV)
    for line in proc.stdout:
        match = CALL.match(line)
        if match:
            # IPA clones retain the parent's binding, including its rounding suffix.
            target = re.sub(r'\.(?:(?:constprop|isra|part)\.\d+|cold)(?=\.|$).*', '', match.group(2))
            if MATH.fullmatch(target.split('@')[0]):
                calls.append((match.group(1), target))
    if proc.wait() != 0:
        raise SystemExit('objdump -d failed on ' + str(program))
    lines = subprocess.run([SHARED + '/cygwin/bin/addr2line.exe', '-e', program], input=''.join(
        '0x{}\n'.format(address) for address, _ in calls), stdout=subprocess.PIPE, universal_newlines=True,
        env=ENV, check=True).stdout.splitlines()
    if len(lines) != len(calls):
        raise SystemExit('addr2line returned {} lines for {} call sites'.format(len(lines), len(calls)))
    sites = defaultdict(lambda: defaultdict(int))
    for (_, target), where in zip(calls, lines):
        where = where.split(' (discriminator')[0]
        path, _, number = where.rpartition(':')
        sites['{}:{}'.format(short_source(path), number)][target] += 1
    return dict(needed=needed, rpath=rpath, undefined=undefined, unreferenced=unreferenced, vmath=vmath, profiling=profiling, sites=sites)


def parse_review(lines):
    """Reviewed binding differences: 'VARIANT_REGEX FILE:LINE CALLEE REF_COUNT COUNT  # reason' per line."""
    review = []
    for line in lines:
        text, _, reason = line.partition('#')
        fields = text.split()
        if not fields:
            continue
        if len(fields) != 5 or not reason.strip():
            raise SystemExit('bad review line (VARIANT_REGEX FILE:LINE CALLEE REF_COUNT COUNT # reason): ' + line)
        review.append((re.compile(fields[0]), fields[1], fields[2], int(fields[3]), int(fields[4]), reason.strip()))
    return review


def compare_sites(reference, mine, name, review):
    """Every (line, callee) whose call count differs: [(line, callee, reference count, count, reviewed reason)]."""
    diffs = []
    for where in sorted(set(reference) | set(mine)):
        a, b = reference.get(where, {}), mine.get(where, {})
        for callee in sorted(set(a) | set(b)):
            if a.get(callee, 0) != b.get(callee, 0):
                reason = next((r[5] for r in review if r[0].fullmatch(name) and r[1:5] == (
                    where, callee, a.get(callee, 0), b.get(callee, 0))), None)
                diffs.append((where, callee, a.get(callee, 0), b.get(callee, 0), reason))
    return diffs


def binding_differences(reference, candidate, name, base, review, optimized, problems):
    def imports(facts):
        return {symbol for symbol in facts['undefined'] if MATH.fullmatch(symbol.split('@')[0])}

    def callees(facts):
        targets = {t for site in facts['sites'].values() for t in site}
        return {t.split('@')[0] for t in targets | imports(facts)}

    old, new = imports(reference), imports(candidate)
    added = new - old
    exact = {t.split('@')[0] for t in added if t.split('@')[0] in EXACT_IMPORTS}
    old_vm, new_vm = set(reference['vmath']), set(candidate['vmath'])
    old_calls, new_calls = callees(reference), callees(candidate)
    auto = optimized and old_vm == new_vm and new_calls - old_calls <= exact  # LTO/PGO may drop unused callees (lead 2026-12-13)
    auto_lines = []

    def difference(site, callee, before, after, allowed, reason=None):
        if not reason:
            reason = next((r[5] for r in review if r[0].fullmatch(name) and
                           r[1:5] == (site, callee, before, after)), None)
        detail = f'{site} {callee}: {base} x{before} -> {name} x{after}'
        if reason:
            print(f'  REVIEWED {detail} ({reason})')
        elif auto and allowed:
            auto_lines.append(detail)
        else:
            problems.append(f'math binding changed at {detail}')

    print(f'Math callee set: added {sorted(new_calls - old_calls)}, removed {sorted(old_calls - new_calls)}')
    for symbol in sorted(old ^ new):
        difference('@import', symbol, int(symbol in old), int(symbol in new),
                   symbol in added and symbol.split('@')[0] in EXACT_IMPORTS)
    print(f'__knc_vmath_* entries: added {sorted(new_vm - old_vm)}, removed {sorted(old_vm - new_vm)}')
    for symbol in sorted(old_vm ^ new_vm):
        difference('@vmath', symbol, int(symbol in old_vm), int(symbol in new_vm), False)
    diffs = compare_sites(reference['sites'], candidate['sites'], name, review)
    for where, callee, before, after, reason in diffs:
        difference(where, callee, before, after, True, reason)
    print(f'Math call sites: {len(diffs)} (line, callee) counts differ')
    print(f'Auto-accepted binding differences ({len(auto_lines)}):')
    for line in auto_lines:
        print('  ' + line)


def locate(path):
    """(program, directory of its shipped runtimes) for a package/staged directory or a program file."""
    path = Path(path)
    return (path / 'milkyway_nbody.mic', path) if path.is_dir() else (path, path.parent)


def symbols_program(path):
    return locate(path)[0]


def report(name, location, reference_location, base, review):
    (program, where_libs), (base_program, _) = locate(location), locate(reference_location)
    mine = facts(str(program))
    theirs = facts(str(base_program)) if program.resolve() != base_program.resolve() else None
    print('S13-19 symbol report: {} ({}) against {} ({})'.format(name, program.as_posix(), base,
                                                                  base_program.as_posix()))
    print('DT_NEEDED: ' + ' '.join(mine['needed']))
    print('RPATH: ' + ' '.join(mine['rpath']))
    shipped = sorted(p.name for p in where_libs.glob('*.so*'))
    system = re.compile(r'^(libc|libm|libpthread|libdl|librt|ld-linux-k1om)\.so')
    unshipped = [n for n in mine['needed'] if n not in shipped and not system.match(n)]
    print('Shipped runtimes: {}; needed and not shipped (card system libraries only allowed): {}'.format(
        ' '.join(shipped), ' '.join(unshipped) or 'none'))
    math_imports = sorted(n for n in mine['undefined'] if MATH.match(n.split('@')[0]))
    print('Imported (relocated) dynamic symbols: {} ({} math: {})'.format(len(mine['undefined']), len(math_imports),
                                                               ' '.join(math_imports)))
    print('Undefined but unreferenced (no relocation; not imports): ' + (' '.join(sorted(mine['unreferenced'])) or 'none'))
    print('__knc_vmath_* linked in: ' + (' '.join(mine['vmath']) or 'none'))
    print('Math call sites by source line ({} lines):'.format(len(mine['sites'])))
    for where in sorted(mine['sites']):
        print('  {}: {}'.format(where, ', '.join('{} x{}'.format(t, c) for t, c in sorted(mine['sites'][where].items()))))
    problems = []
    if unshipped:
        problems.append('needs unshipped libraries ' + ' '.join(unshipped))
    if mine['profiling']:
        problems.append('profiling symbols linked in: ' + ' '.join(mine['profiling']))
    if any(re.fullmatch(r'__knc_vmath_\w+_1', name) for name in mine['vmath']):
        problems.append('scalar vmath redirect linked in: ' + ' '.join(n for n in mine['vmath'] if n.endswith('_1')))
    if theirs is not None:
        print('--- against {}'.format(base))
        same = mine['rpath'] == theirs['rpath']
        print('{} rpath: {}'.format('SAME' if same else 'DIFF', 'unchanged' if same else '{} -> {}'.format(
            theirs['rpath'], mine['rpath'])))
        if not same:
            problems.append('rpath differs from {}'.format(base))
        added_libs = [n for n in mine['needed'] if n not in theirs['needed']]
        removed_libs = [n for n in theirs['needed'] if n not in mine['needed']]
        print('{} needed: {}'.format('SAME' if not added_libs and not removed_libs else 'DIFF',
                                     'unchanged' if not added_libs and not removed_libs else
                                     'added {}, removed {}'.format(added_libs or '-', removed_libs or '-')))
        for lib in added_libs:
            if system.match(lib):
                # On the card with every glibc (the program's own ELF interpreter), so still out of box.
                print('NOTE new DT_NEEDED {} is a card system library (always present), not a shipped one'.format(lib))
            elif lib not in shipped:
                problems.append('new DT_NEEDED {} is not shipped'.format(lib))
        added, removed = sorted(mine['undefined'] - theirs['undefined']), sorted(theirs['undefined'] - mine['undefined'])
        print('Imported symbols: {} added {}, removed {}'.format('SAME' if not added and not removed else 'DIFF',
                                                                 added or '-', removed or '-'))
        # A new import outside glibc must be exported, with its version, by a runtime the package ships.
        exported = set()
        for lib in shipped:
            for line in tool('readelf', '--dyn-syms', '-W', str(where_libs / lib)).splitlines():
                fields = line.split()
                if len(fields) >= 8 and fields[6] != 'UND':
                    exported.add(fields[7].replace('@@', '@'))
        for symbol in added:
            if '@GLIBC_' not in symbol:
                found = symbol in exported
                print('{} import {} {} by a shipped runtime'.format('OK' if found else 'FAIL', symbol,
                                                                    'exported' if found else 'not exported'))
                if not found:
                    problems.append('import {} not exported by a shipped runtime'.format(symbol))
        # Read the checked build options. The directory or review name alone cannot enable this rule.
        record = where_libs / 'compiler.txt'
        options = next((line[8:].split() for line in record.read_text().splitlines()
                        if line.startswith('options=')), []) if record.is_file() else []
        optimized = 'LTO=1' in options or 'PGO=use' in options
        binding_differences(theirs, mine, name, base, review, optimized, problems)
    for problem in problems:
        print('FAIL ' + problem)
    if not problems:
        print('PASS {}: every needed library shipped or a card system library, RPATH as {}, no profiling code, math binding gate passed'.format(
            name, base))
    return 1 if problems else 0


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('variant', nargs='?')
    parser.add_argument('--base', default='A')
    parser.add_argument('--stage', type=Path, default=ROOT / 'build/s13-19/card')
    parser.add_argument('--program', type=Path, help='package/staged directory or program to check')
    parser.add_argument('--reference', type=Path, help='package/staged directory or program of the reference build')
    parser.add_argument('--name', help='variant name for the reviewed-differences file (default: the directory name)')
    parser.add_argument('--review', type=Path, default=ROOT / 'scripts/s13-19-bindings-reviewed.txt')
    args = parser.parse_args()
    review = parse_review(args.review.read_text().splitlines()) if args.review.is_file() else []
    if args.program or args.reference:
        if not (args.program and args.reference) or args.variant:
            parser.error('--program and --reference go together, without VARIANT')
        name = args.name or (args.program if args.program.is_dir() else args.program.parent).name.replace(
            'milkyway_package-', '')
        if symbols_program(args.program).resolve() == symbols_program(args.reference).resolve():
            parser.error('--reference {} is the program being checked'.format(args.reference))
        sys.exit(report(name, args.program, args.reference, args.reference.as_posix(), review))
    if not args.variant:
        parser.error('VARIANT or --program/--reference')
    sys.exit(report(args.variant, args.stage / args.variant, args.stage / args.base, args.base, review))
