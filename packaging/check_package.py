#!/usr/bin/env python3
"""Check this project's anonymous-platform manifest against its package files.

S13-18: the package also carries compiler.txt (compiler and runtime provenance). The compiler config (default
config/<release-profile>.env, or --config FILE) names the prefixes (KNC_ROOT, KNC_RUNTIME_ROOT) and pins their
qualified identity (KNC_VERSION, KNC_SHA256_*). The checker refuses a package whose compiler.txt or card runtimes
differ from the pins; --check-pins refuses an installed prefix that drifted from them (make_package.sh runs it
before building); --pins prints the pin block of an installed prefix.

S13-19: compiler.txt also records the build options (OPTFLAGS, PHINIX, PHINIX_AUTOPAR, LTO, PGO, NO_BUILTIN,
PGOFLAGS) and the compile and link flags the build actually used (mk/Makefile's .build-options). The checker refuses
a package whose options differ from the config's, whose flags do not carry what the options imply or lose a
correctness flag, and any instrumented (profile-generating) card program; --check-options refuses an instrumented
config before a build.

S13-19 round 2: a PHINIX=1 config must opt scalar exp out (NO_BUILTIN contains exp: -mphinix redirects exp to
__knc_vmath_exp_1), the recorded -fno-builtin-* set must equal the config's NO_BUILTIN exactly, and --check-imports
refuses a package whose card program or shipped runtimes need a library or a versioned symbol that neither the
package nor the card's own glibc and loader (the k1om sysroot, KNC_CARD_SYSROOT) provides.
"""
import argparse
import hashlib
import os
import pathlib
import re
import subprocess
import sys
import xml.etree.ElementTree as ET

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'packaging'))
sys.path.insert(0, str(ROOT / 'scripts'))
from exact_flags import relaxed
from s13_19_profile import digest as profile_digest

LIBEXEC = 'libexec/gcc/k1om-mpss-linux/16.2.0/'
# Pin key -> file under KNC_ROOT (compiler) or the driver's -print-prog-name (assembler, linker).
COMPILER_FILES = [('KNC_SHA256_GCC', 'bin/k1om-mpss-linux-gcc.exe'), ('KNC_SHA256_CC1', LIBEXEC + 'cc1.exe'),
                  ('KNC_SHA256_CC1PLUS', LIBEXEC + 'cc1plus.exe'),
                  ('KNC_SHA256_VMATH', 'lib/gcc/k1om-mpss-linux/16.2.0/libknc_vmath.a')]
LTO1 = ('KNC_SHA256_LTO1', LIBEXEC + 'lto1.exe')
TOOLS = [('KNC_SHA256_AS', 'as'), ('KNC_SHA256_LD', 'ld')]
# Pin key -> shipped card runtime under KNC_RUNTIME_ROOT/k1om-mpss-linux/lib64.
RUNTIMES = [('KNC_SHA256_LIBGCC_S', 'libgcc_s.so.1'), ('KNC_SHA256_LIBGOMP', 'libgomp.so.1'),
            ('KNC_SHA256_LIBSTDCXX', 'libstdc++.so.6')]
PINS = ['KNC_VERSION'] + [k for k, _ in COMPILER_FILES + TOOLS + RUNTIMES]
# S13-19 build options and their mk/Makefile defaults (an unset option is its default).
OPTIONS = [('OPTFLAGS', '-O2'), ('PHINIX', '0'), ('PHINIX_AUTOPAR', '1'), ('LTO', '0'), ('PGO', ''),
           ('NO_BUILTIN', ''), ('PGOFLAGS', ''), ('EXTRA_CFLAGS', '')]
# Every compile carries these (mk/sources.mk); results must stay bit-identical to stock, so nothing may relax them.
CORRECTNESS_FLAGS = ['-fopenmp', '-fno-strict-aliasing', '-ffp-contract=off', '-fno-math-errno']
INSTRUMENTING_FLAGS = re.compile(r'^(-fprofile-generate(=.*)?|-fprofile-arcs|--coverage|-fprofile-instr-generate.*)$')
# Record lines after the identity block: options=, then the .build-options compile and link flag lines.
FLAG_KEYS = ('options', 'cflags', 'cxxflags', 'ldflags', 'pgo_profile', 'program_sha256')
NO_VERSION = '(no VERSION file)'
# The GCC-KNC prefixes keep Cygwin symlinks (libgomp.so.1 -> libgomp.so.1.0.0) that native Windows Python cannot
# open; Cygwin cat follows them. The Cygwin driver also needs this directory on PATH.
CYGWIN_BIN = os.environ.get('KNC_CYGWIN_BIN', 'C:/Users/xuzhi/Documents/gcc_knc/.work/_shared/toolchain/cygwin/bin')
# S13-19 round 2: the card's own libraries (MPSS glibc 2.21 and its loader), as in the k1om cross sysroot; a card
# program may need these without shipping them, and nothing else.
CARD_SYSROOT = os.environ.get('KNC_CARD_SYSROOT', 'C:/Users/xuzhi/Documents/gcc_knc/.work/_shared/toolchain/sysroot')
CARD_SYSTEM_LIBS = ('ld-linux-k1om.so.2', 'libc.so.6', 'libm.so.6', 'libpthread.so.0', 'libdl.so.2', 'librt.so.1')
READELF = os.environ.get('KNC_READELF',
                         'C:/Users/xuzhi/Documents/gcc_knc/.work/_shared/toolchain/cross/bin/k1om-mpss-linux-readelf')
# Every -fno-builtin / -fbuiltin spelling, and the flags that switch builtins off wholesale (round 3: -ffreestanding,
# -fno-hosted, bare -fno-builtin): the set must be exactly the config's NO_BUILTIN.
BUILTIN_FLAG = re.compile(r'^(-f(no-)?builtin(-.*)?|-f(no-)?freestanding|-f(no-)?hosted)$')
# Every profile-feedback spelling (round 3): only the PGO option may add one, and only the bare -fprofile-use.
PROFILE_FLAG = re.compile(r'^(-f(no-)?(profile|auto-profile|branch-probabilities|test-coverage|coverage)\S*|--coverage)$')
PROFILE_SUPPRESSION = re.compile(r'^-Wno-(?:error=)?(?:missing-profile|coverage-mismatch)$')


def require(condition, message):
    if not condition:
        raise ValueError(message)


def one_text(node, tag):
    values = node.findall(tag)
    require(len(values) == 1 and values[0].text, 'expected one ' + tag)
    return values[0].text


def basename(name):
    require(re.fullmatch(r'[A-Za-z0-9_][A-Za-z0-9_.+-]*', name) is not None
            and name not in ('.', '..'), 'unsafe file name: ' + name)
    return name


def host_path(path):
    """Spell a Cygwin or Git Bash path (/cygdrive/c/..., /c/...) for this Python."""
    if sys.platform == 'win32':
        match = re.fullmatch(r'/(?:cygdrive/)?([A-Za-z])(/.*)?', path)
        if match:
            return match.group(1).upper() + ':' + (match.group(2) or '/')
    return path


def read_bytes(path):
    try:
        return pathlib.Path(host_path(path)).read_bytes()
    except OSError:
        if sys.platform != 'win32':
            raise
        result = subprocess.run([CYGWIN_BIN + '/cat.exe', host_path(path)], stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE)
        require(result.returncode == 0, 'cannot read ' + path)
        return result.stdout


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def load_config(path, values=None):
    """KNC_ROOT, KNC_RUNTIME_ROOT and the KNC_* pins from a release env file: export lines (a later one wins) and
    source of a sibling env file. KNC_VERSION is single-quoted with literal \\n between VERSION lines."""
    values = {} if values is None else values
    path = pathlib.Path(path)
    for line in path.read_text(encoding='utf-8').splitlines():
        line = line.strip()
        sourced = re.fullmatch(r'(?:source|\.) "\$\(dirname "\$\{BASH_SOURCE\[0\]\}"\)/([\w.-]+\.env)"', line)
        if sourced:
            load_config(path.parent / sourced.group(1), values)
            continue
        exported = re.fullmatch(r'export (KNC_ROOT|KNC_RUNTIME_ROOT|{})=(.*)'.format('|'.join(PINS + [LTO1[0]])), line)
        option = re.fullmatch(r'export ({})=(.*)'.format('|'.join([k for k, _ in OPTIONS] + ['PGO_PROFILE'])), line)
        if option:
            key, value = option.groups()
            if len(value) >= 2 and value[0] == value[-1] and value[0] in '"\'':
                value = value[1:-1]
            require('$' not in value and '`' not in value, 'unsupported {} value in {}'.format(key, path))
            values['option:' + key] = value if key == 'PGO_PROFILE' else ' '.join(value.split())
            continue
        if exported:
            key, value = exported.groups()
            if len(value) >= 2 and value[0] == value[-1] and value[0] in '"\'':
                value = value[1:-1]
            require(value and '$' not in value and "'" not in value,
                    'unsupported {} value in {}'.format(key, path))
            values[key] = value.replace('\\n', '\n') if key == 'KNC_VERSION' else value
    return values


def tool_path(knc_root, tool):
    """The assembler or linker the driver actually runs (-print-prog-name), spelled for this Python."""
    cygwin_bin = CYGWIN_BIN
    if sys.platform != 'win32':
        cygwin_bin = re.sub(r'^([A-Za-z]):', lambda m: '/cygdrive/' + m.group(1).lower(), cygwin_bin)
    env = dict(os.environ, PATH=cygwin_bin + os.pathsep + os.environ.get('PATH', ''))
    result = subprocess.run([host_path(knc_root + '/bin/k1om-mpss-linux-gcc.exe'), '-print-prog-name=' + tool],
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True, env=env)
    path = result.stdout.strip()
    require(result.returncode == 0 and '/' in path, 'cannot ask {} for its {}: {}'.format(knc_root, tool,
                                                                                         result.stderr.strip()))
    return path if os.path.isfile(host_path(path)) else path + '.exe'


def identity(knc_root, runtime_root, lto=False):
    """The pin values of an installed compiler prefix and runtime prefix."""
    knc_root, runtime_root = knc_root.rstrip('/'), runtime_root.rstrip('/')
    version = pathlib.Path(host_path(knc_root + '/VERSION'))
    values = {'KNC_VERSION': version.read_text(encoding='utf-8').rstrip('\n') if version.is_file() else NO_VERSION}
    for key, name in COMPILER_FILES + ([LTO1] if lto else []):
        values[key] = sha256(read_bytes(knc_root + '/' + name))
    for key, tool in TOOLS:
        values[key] = sha256(read_bytes(tool_path(knc_root, tool)))
    for key, name in RUNTIMES:
        values[key] = sha256(read_bytes(runtime_root + '/k1om-mpss-linux/lib64/' + name))
    return values


def pin_block(values):
    lines = ["export KNC_VERSION='{}'".format(values['KNC_VERSION'].replace('\n', '\\n'))]
    return '\n'.join(lines + ['export {}={}'.format(key, values[key]) for key in PINS[1:] + ([LTO1[0]] if LTO1[0] in values else [])]) + '\n'


def options_line(values):
    """compiler.txt's options= line from a loaded config (unset options take their mk/Makefile defaults)."""
    return 'options=' + ' '.join('{}={}'.format(key, values.get('option:' + key, default)) for key, default in OPTIONS
                                 if key != 'EXTRA_CFLAGS' or values.get('option:EXTRA_CFLAGS'))


def check_options(config):
    """Refuse an instrumented (profile-generating) or relaxed-math config before anything is built."""
    values = load_config(pathlib.Path(config).as_posix())
    options = dict((key, values.get('option:' + key, default)) for key, default in OPTIONS)
    require(options['PGO'] != 'generate',
            '{}: PGO=generate is a training build (profile counters, libgcov); it is never packaged'.format(config))
    for key in ('PGOFLAGS', 'OPTFLAGS', 'EXTRA_CFLAGS'):
        for flag in options[key].split():
            require(not INSTRUMENTING_FLAGS.match(flag), '{}: {} carries the instrumenting flag {}; an instrumented '
                    'build is never packaged'.format(config, key, flag))
            require(not relaxed([flag]), '{}: {} carries {}, which can change results'.format(
                config, key, flag))
            require(not BUILTIN_FLAG.match(flag), '{}: {} carries {}; builtin opt-outs go in NO_BUILTIN'.format(
                config, key, flag))
            require(not PROFILE_FLAG.match(flag), '{}: {} carries the profile flag {}; profile feedback is the PGO '
                    'option only'.format(config, key, flag))
            require(options['PGO'] != 'use' or not PROFILE_SUPPRESSION.match(flag),
                    f'{config}: {flag} suppresses required feedback diagnostics')
    # -mphinix redirects scalar exp to __knc_vmath_exp_1 (not glibc's exp): a PHINIX=1 build must opt exp out.
    require(options['PHINIX'] != '1' or 'exp' in options['NO_BUILTIN'].split(),
            '{}: PHINIX=1 without NO_BUILTIN=exp (-fno-builtin-exp): -mphinix rebinds scalar exp to '
            '__knc_vmath_exp_1'.format(config))
    print('PASS options: {} ({})'.format(config, options_line(values)[len('options='):]))
    return values


def split_record(text):
    """compiler.txt as (identity lines, {build flag key: value}); the identity part is compiler_record's text."""
    identity_lines, flags = [], {}
    for line in text.splitlines():
        key = line.split('=', 1)[0]
        if key in FLAG_KEYS:
            require(key not in flags, 'compiler.txt repeats ' + key)
            flags[key] = line.split('=', 1)[1]
        else:
            require(not flags, 'compiler.txt has identity line "{}" after its build flags'.format(line))
            identity_lines.append(line)
    return '\n'.join(identity_lines) + '\n', flags


def check_flags(flags, values, config):
    """compiler.txt's options must be the config's, and the recorded compile/link flags must carry them."""
    want = options_line(values)[len('options='):]
    require(flags.get('options') == want, 'compiler.txt options "{}" are not {}\'s "{}"'.format(
        flags.get('options'), config, want))
    options = dict((key, values.get('option:' + key, default)) for key, default in OPTIONS)
    for key in ('cflags', 'cxxflags', 'ldflags'):
        require(key in flags, 'compiler.txt has no {} line (rebuild the package)'.format(key))
    compile_sets = [flags['cflags'].split(), flags['cxxflags'].split()]
    link = flags['ldflags'].split()
    for tokens, name in zip(compile_sets + [link], ('cflags', 'cxxflags', 'ldflags')):
        bad = [t for t in tokens if relaxed([t]) or INSTRUMENTING_FLAGS.match(t)]
        require(not bad, 'compiler.txt {} carries {} (relaxed math or instrumentation)'.format(name, ' '.join(bad)))
        suppressed = [t for t in tokens if PROFILE_SUPPRESSION.match(t)]
        require(options['PGO'] != 'use' or not suppressed, f'compiler.txt {name} suppresses {suppressed}')
    code_lines = list(zip(compile_sets, ('cflags', 'cxxflags')))
    if options['LTO'] == '1':
        code_lines.append((link, 'ldflags'))
    def levels(flags):
        return [t for t in flags if re.fullmatch(r'-O(?:[0-9]+|g|s|z|fast)?', t)]

    extra = options['EXTRA_CFLAGS'].split()
    configured_levels = levels(options['PGOFLAGS'].split() + options['OPTFLAGS'].split() + extra)
    for tokens, name in code_lines:
        require(levels(tokens) == configured_levels, f'compiler.txt {name} optimization levels {levels(tokens)} '
                f'differ from configured {configured_levels}')
        require(all(t in tokens for t in extra), f'compiler.txt {name} lacks EXTRA_CFLAGS {extra}')
    for tokens, name in zip(compile_sets, ('cflags', 'cxxflags')):
        missing = [f for f in CORRECTNESS_FLAGS + options['OPTFLAGS'].split() if f not in tokens]
        require(not missing, 'compiler.txt {} lacks {}'.format(name, ' '.join(missing)))
        implied = {'-mphinix': options['PHINIX'] == '1',
                   '-fno-tree-parallelize-loops': options['PHINIX'] == '1' and options['PHINIX_AUTOPAR'] == '0',
                   '-flto': options['LTO'] == '1', '-ffat-lto-objects': options['LTO'] == '1',
                   '-Werror=missing-profile': options['PGO'] == 'use', '-Werror=coverage-mismatch': options['PGO'] == 'use'}
        for flag, wanted in implied.items():
            require((flag in tokens) == wanted, 'compiler.txt {} {} {} but {} says {}'.format(
                name, 'lacks' if wanted else 'carries', flag, config, want))
    # The builtin opt-outs: exactly the config's NO_BUILTIN on every compile line and the link line (nothing an
    # exported NO_BUILTIN or extra flag added), and -fno-builtin-exp whenever -mphinix is on.
    want_builtin = sorted(set('-fno-builtin-' + fn for fn in options['NO_BUILTIN'].split()))
    for tokens, name in zip(compile_sets + [link], ('cflags', 'cxxflags', 'ldflags')):
        got = sorted(set(t for t in tokens if BUILTIN_FLAG.match(t)))
        require(got == want_builtin, 'compiler.txt {} builtin flags {} are not {}\'s NO_BUILTIN {}'.format(
            name, ' '.join(got) or '(none)', config, ' '.join(want_builtin) or '(none)'))
        require('-mphinix' not in tokens or '-fno-builtin-exp' in tokens, 'compiler.txt {} carries -mphinix without '
                '-fno-builtin-exp (scalar exp rebinds to __knc_vmath_exp_1)'.format(name))
    lto_link = [t for t in link if t.startswith('-flto=')]
    require(bool(lto_link) == (options['LTO'] == '1'), 'compiler.txt ldflags LTO {} does not match LTO={}'.format(
        lto_link, options['LTO']))
    if options['LTO'] == '1':
        disable_autopar = options['PHINIX'] == '1' and options['PHINIX_AUTOPAR'] == '0'
        require(('-fno-tree-parallelize-loops' in link) == disable_autopar,
                'compiler.txt ldflags -fno-tree-parallelize-loops differs from config')
        missing = [f for f in CORRECTNESS_FLAGS + options['OPTFLAGS'].split() if f not in link]
        require(not missing, 'compiler.txt ldflags (LTO link) lacks {}'.format(' '.join(missing)))
    require(('-mphinix' in link) == (options['PHINIX'] == '1'), 'compiler.txt ldflags -mphinix does not match PHINIX')
    # Profile flags in any spelling (-fprofile-use=DIR, -fprofile-generate, -fauto-profile, ...): exactly the bare
    # -fprofile-use of PGO=use on every line, nothing otherwise.
    want_profile = ['-fprofile-use'] if options['PGO'] == 'use' else []
    for tokens, name in zip(compile_sets + [link], ('cflags', 'cxxflags', 'ldflags')):
        got = [t for t in tokens if PROFILE_FLAG.match(t)]
        require(got == want_profile, 'compiler.txt {} profile flags {} are not PGO={}\'s {}'.format(
            name, ' '.join(got) or '(none)', options['PGO'], ' '.join(want_profile) or '(none)'))
    require(('pgo_profile' in flags) == (options['PGO'] == 'use'), 'compiler.txt pgo_profile line does not match PGO')
    if options['PGO'] == 'use':
        profile = values.get('option:PGO_PROFILE')
        require(profile, 'PGO=use requires PGO_PROFILE')
        digest = profile_digest(ROOT / host_path(profile))
        require(flags['pgo_profile'] == digest, f'compiler.txt profile digest differs from {profile} ({digest})')
    print('PASS build flags: {} (compile and link flags carry them)'.format(want))


def check_program(package, flags):
    expected = flags.get('program_sha256')
    if expected is None:
        # Round 4 must use the already qualified, read-only e4d A stage. This is its
        # specific compiler.txt/program pair, from its saved binaries.sha256 receipt.
        legacy = 'd0ee41909fe5c50a8677083e321c184a3ac0e309105fa2f5b914d5f08c17a8c4'
        require(sha256((package / 'compiler.txt').read_bytes()) == legacy,
                'compiler.txt has no program_sha256; rebuild this package')
        expected = '871e9c3286f2cd87e0a5a8f008284de65de8bf389cb0492b183b6883f0971f08'
    require(sha256((package / 'milkyway_nbody.mic').read_bytes()) == expected,
            'milkyway_nbody.mic differs from the build program sha256')


def check_reference(reference, config, package):
    """The binding gate's reference: a release build (compiler.txt records the profile's release options) from the
    same KNC_ROOT as CONFIG, and not the package being built or its program."""
    reference, package = pathlib.Path(reference).resolve(), pathlib.Path(package).resolve()
    require(reference.is_dir() and (reference / 'milkyway_nbody.mic').is_file() and (reference / 'compiler.txt').is_file(),
            'binding reference {} is not a package or staged directory with milkyway_nbody.mic and compiler.txt'.format(
                reference))
    require(reference != package and package not in reference.parents and reference not in package.parents,
            'binding reference {} is the package\'s own output {}'.format(reference, package))
    values = load_config(pathlib.Path(config).as_posix())
    profile = ROOT / 'config' / 'release.env'
    release = options_line(load_config(profile.as_posix()))
    identity_text, flags = split_record((reference / 'compiler.txt').read_text(encoding='utf-8'))
    require('options=' + flags.get('options', '') == release, 'binding reference {} was not built with the release '
            'options ({} records "{}", {} has "{}")'.format(reference, 'compiler.txt', flags.get('options'),
                                                            profile.name, release[len('options='):]))
    root = [l[len('KNC_ROOT='):] for l in identity_text.splitlines() if l.startswith('KNC_ROOT=')]
    require(root == [values['KNC_ROOT'].rstrip('/')], 'binding reference {} was built with KNC_ROOT {}, {} uses {}'.format(
        reference, root, config, values['KNC_ROOT']))
    check_flags(flags, load_config(profile), profile)
    check_program(reference, flags)
    print('PASS binding reference: {} (release options, KNC_ROOT {})'.format(reference, root[0]))


def readelf(*args):
    """Cross readelf output (a Cygwin program: it follows the sysroot's Cygwin symlinks)."""
    env = dict(os.environ, PATH=CYGWIN_BIN + os.pathsep + os.environ.get('PATH', ''))
    result = subprocess.run([READELF, '-W'] + list(args), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            universal_newlines=True, errors='replace', env=env)
    require(result.returncode == 0, 'readelf {} failed: {}'.format(' '.join(args), result.stderr.strip()))
    return result.stdout


def elf_links(path):
    """(DT_NEEDED, {version index: (file, version)}, [(symbol, version index)] undefined versioned,
    {defined version names}, {defined symbol@version})."""
    needed = re.findall(r'\(NEEDED\)\s+Shared library: \[([^\]]+)\]', readelf('-d', path))
    versions = readelf('-V', path)
    wants, defined, current = {}, set(), None
    section = None
    for line in versions.splitlines():
        if line.startswith('Version definition section'):
            section = 'def'
        elif line.startswith('Version needs section'):
            section = 'need'
        elif line.startswith('Version symbols section'):
            section = None
        elif section == 'need':
            match = re.search(r'File: (\S+)', line)
            if match:
                current = match.group(1)
            match = re.search(r'Name: (\S+)\s+Flags: \S+\s+Version: (\d+)', line)
            if match:
                wants[int(match.group(2))] = (current, match.group(1))
        elif section == 'def':
            match = re.search(r'Name: (\S+)', line)
            if match:
                defined.add(match.group(1))
    undefined, exports = [], set()
    for line in readelf('--dyn-syms', path).splitlines():
        fields = line.split()
        if len(fields) < 8 or not fields[0].rstrip(':').isdigit():
            continue
        if fields[6] == 'UND':
            match = re.fullmatch(r'([^@]+)@([^@]+)', fields[7])
            index = re.fullmatch(r'\((\d+)\)', fields[8]) if len(fields) > 8 else None
            if match and index:
                undefined.append((match.group(1), int(index.group(1))))
        elif '@' in fields[7]:
            name, version = re.split(r'@@?', fields[7], 1)
            exports.add(name + '@' + version)
    return needed, wants, undefined, defined, exports


def check_imports(package):
    """Every library the card program and its shipped runtimes need is shipped or a card system library, and every
    versioned symbol they import is defined, with that version, by the library the version is bound to."""
    package = pathlib.Path(package)
    shipped = sorted(p.name for p in package.iterdir() if '.so' in p.name)
    system = pathlib.Path(host_path(CARD_SYSROOT)) / 'lib64'
    locate = dict((name, package / name) for name in shipped)
    for name in CARD_SYSTEM_LIBS:
        locate.setdefault(name, system / name)
    cache, problems, checked = {}, [], 0

    def links(path):
        if path not in cache:
            cache[path] = elf_links(str(path).replace('\\', '/'))
        return cache[path]
    for binary in ['milkyway_nbody.mic'] + shipped:
        needed, wants, undefined, _, _ = links(package / binary)
        for name in needed:
            if name not in locate:
                problems.append('{} needs {}, neither shipped nor a card system library'.format(binary, name))
        for index, (file, version) in sorted(wants.items()):
            if file not in locate:
                problems.append('{} needs version {} of {}, neither shipped nor a card system library'.format(
                    binary, version, file))
            elif version not in links(locate[file])[3]:
                problems.append('{} needs version {} of {}, which {} does not define'.format(
                    binary, version, file, 'the shipped' if file in shipped else 'the card\'s'))
        for symbol, index in undefined:
            if index not in wants:
                continue  # a base-version (unversioned) reference
            file, version = wants[index]
            checked += 1
            if file in locate and symbol + '@' + version not in links(locate[file])[4]:
                problems.append('{} imports {}@{}, not exported by the {} {}'.format(
                    binary, symbol, version, 'shipped' if file in shipped else 'card system library', file))
    require(not problems, 'card imports do not resolve in {}:\n  '.format(package) + '\n  '.join(problems))
    print('PASS imports: {} versioned symbols of milkyway_nbody.mic and {} resolve in the shipped runtimes or the '
          'card\'s glibc and loader ({})'.format(checked, ' '.join(shipped), system.as_posix()))


def instrumented(data):
    """Profile-generating code: libgcov entry points or .gcda file names in the program."""
    return b'__gcov_' in data or b'.gcda\0' in data


def compiler_record(knc_root, runtime_root, values, runtimes):
    """The text of compiler.txt: prefixes, identity values (installed or pinned) and the shipped runtime names."""
    lines = ['KNC_ROOT=' + knc_root.rstrip('/')]
    lines += ['VERSION=' + text for text in values['KNC_VERSION'].split('\n')]
    lines += ['sha256={} {}'.format(values[key], name) for key, name in COMPILER_FILES + ([LTO1] if LTO1[0] in values else [])]
    lines += ['sha256={} {} (-print-prog-name)'.format(values[key], tool) for key, tool in TOOLS]
    lines.append('KNC_RUNTIME_ROOT=' + runtime_root.rstrip('/'))
    names = dict((name, key) for key, name in RUNTIMES)
    for name in sorted(runtimes):
        require(name in names, 'unexpected card runtime {} (pinned: {})'.format(name, ', '.join(sorted(names))))
        lines.append('runtime_sha256={} {}'.format(values[names[name]], name))
    return '\n'.join(lines) + '\n'


def pinned(config, with_lto=False):
    config = pathlib.Path(config).as_posix()
    values = load_config(config)
    with_lto = with_lto or values.get('option:LTO') == '1'
    if not with_lto:
        values.pop(LTO1[0], None)
    pins = PINS + ([LTO1[0]] if with_lto else [])
    missing = [key for key in ['KNC_ROOT', 'KNC_RUNTIME_ROOT'] + pins if key not in values]
    require(not missing, '{} sets no {}'.format(config, ', '.join(missing)))
    return values


def check_pins(config, with_lto=False):
    """Refuse an installed prefix whose identity differs from the config's pins."""
    config = pathlib.Path(config).as_posix()
    values = pinned(config, with_lto)
    installed = identity(values['KNC_ROOT'], values['KNC_RUNTIME_ROOT'], LTO1[0] in values)
    drift = ['  {}: pinned {}, installed {}'.format(key, values[key], installed[key])
             for key in installed if installed[key] != values[key]]
    require(not drift, 'Pin check failed: {} does not match the installed {} / {}:\n{}'.format(
        config, values['KNC_ROOT'], values['KNC_RUNTIME_ROOT'], '\n'.join(drift)))
    print('PASS pins: {} matches {} and {}'.format(config, values['KNC_ROOT'], values['KNC_RUNTIME_ROOT']))


def check_compiler(package, runtimes, config):
    """Refuse a package built with another compiler or shipping other runtimes than the config pins."""
    config = pathlib.Path(config).as_posix()
    values = pinned(config)
    names = dict((name, key) for key, name in RUNTIMES)
    require(sorted(runtimes) == sorted(names), 'card runtimes {} are not the pinned {}'.format(
        sorted(runtimes), sorted(names)))
    for name in sorted(runtimes):
        got = sha256((package / name).read_bytes())
        require(got == values[names[name]], 'card runtime {} sha256 {} is not the pinned {} {} ({})'.format(
            name, got, names[name], values[names[name]], config))
    actual, flags = split_record((package / 'compiler.txt').read_text(encoding='utf-8'))
    expected = compiler_record(values['KNC_ROOT'], values['KNC_RUNTIME_ROOT'], values, runtimes)
    for got, want in zip(actual.splitlines() + [''] * 99, expected.splitlines()):
        require(got == want, 'compiler.txt does not match {}: expected "{}", got "{}"'.format(config, want, got))
    require(actual == expected, 'compiler.txt does not match {}: extra lines'.format(config))
    check_flags(flags, values, config)
    check_program(package, flags)
    print('PASS compiler.txt: {} ({}), runtimes from {}'.format(
        values['KNC_ROOT'], values['KNC_VERSION'].split('\n')[0], values['KNC_RUNTIME_ROOT']))


def check(package, config=None):
    root = ET.parse(package / 'app_info.xml').getroot()
    require(root.tag == 'app_info', 'root must be app_info')
    require(len(root.findall('app')) == 1, 'expected one app')
    require(one_text(root.find('app'), 'name') == 'milkyway_nbody', 'wrong server app name')
    versions = root.findall('app_version')
    require(len(versions) == 1, 'expected one app_version')
    version = versions[0]
    for tag, value in [('app_name', 'milkyway_nbody'), ('version_num', '196'),
                       ('platform', 'windows_x86_64'), ('plan_class', 'mt'),
                       ('avg_ncpus', '1'), ('max_ncpus', '1')]:
        require(one_text(version, tag) == value, 'wrong ' + tag)
    require(not version.findall('coproc'), 'package makes no BOINC coprocessor claim')
    declarations = {}
    for info in root.findall('file_info'):
        name = basename(one_text(info, 'name'))
        require(name.casefold() not in {n.casefold() for n in declarations}, 'duplicate file name: ' + name)
        declarations[name] = info
    actual = {p.name for p in package.iterdir() if p.name != 'app_info.xml'}
    require(set(declarations) == actual,
            'file inventory mismatch: missing={}, undeclared={}'.format(
                sorted(set(declarations) - actual), sorted(actual - set(declarations))))
    for name in declarations:
        file = package / name
        require(file.is_file() and not file.is_symlink() and file.stat().st_size > 0,
                'missing, empty or nonregular file: ' + name)
    refs = set()
    mains = []
    graphics = []
    for ref in version.findall('file_ref'):
        name = basename(one_text(ref, 'file_name'))
        require(name in declarations, 'undeclared file_ref: ' + name)
        require(name not in refs, 'duplicate file_ref: ' + name)
        refs.add(name)
        if name == 'knc_nbody_graphics.exe':
            require(one_text(ref, 'open_name') == 'graphics_app', 'graphics discovery requires open_name graphics_app')
        else:
            require(not ref.findall('open_name'), 'ordinary package files must not be renamed')
        if ref.findall('graphics_app'):
            require(len(ref.findall('graphics_app')) == 1, 'duplicate graphics_app')
            graphics.append(name)
        if ref.findall('main_program'):
            require(len(ref.findall('main_program')) == 1, 'duplicate main_program')
            mains.append(name)
        else:
            require(len(ref.findall('copy_file')) == 1, 'ordinary reads need copy_file: ' + name)
    require(refs == set(declarations), 'every package file needs a file_ref')
    require(graphics == ['knc_nbody_graphics.exe'], 'expected sole knc_nbody_graphics.exe graphics_app')
    require(len(declarations['knc_nbody_graphics.exe'].findall('executable')) == 1, 'graphics app must be executable')
    require(mains == ['knc_wrapper.exe'], 'expected knc_wrapper.exe as sole main_program')
    require(len(declarations['knc_wrapper.exe'].findall('executable')) == 1,
            'main_program must be executable')
    required = {'release-profile.txt', 'compiler.txt', 'knc_wrapper.cfg.example', 'milkyway_nbody.mic', 'cygwin1.dll',
                'cyggcc_s-seh-1.dll', 'cygstdc++-6.dll', 'cygiconv-2.dll', 'cygintl-8.dll'}
    require(required <= set(declarations), 'required host/card/config files missing')
    profile = (package / 'release-profile.txt').read_text().strip()
    require(profile in ('release', 'release-exact'), 'unknown release profile: ' + profile)
    require(not instrumented((package / 'milkyway_nbody.mic').read_bytes()),
            'milkyway_nbody.mic is an instrumented (profile-generating) build; it is never packaged')
    runtimes = [n for n in declarations if '.so' in n]
    require(runtimes, 'card runtimes missing')
    check_compiler(package, runtimes, config or ROOT / 'config' / (profile + '.env'))
    print('PASS app_info.xml: milkyway_nbody 196/mt, 1 host CPU, {} files, wrapper main_program'.format(len(refs)))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('package', type=pathlib.Path, nargs='?')
    parser.add_argument('--config', type=pathlib.Path,
                        help='compiler config the package must match (default config/<release-profile>.env)')
    parser.add_argument('--record', nargs='+', metavar=('KNC_ROOT', 'KNC_RUNTIME_ROOT RUNTIME'),
                        help='print compiler.txt for the installed prefixes and shipped runtime names, then exit')
    parser.add_argument('--check-pins', type=pathlib.Path, metavar='CONFIG',
                        help='refuse installed prefixes that differ from CONFIG\'s pins, then exit')
    parser.add_argument('--check-options', type=pathlib.Path, metavar='CONFIG',
                        help='refuse an instrumented (PGO=generate) or relaxed-math CONFIG, then exit')
    parser.add_argument('--check-imports', type=pathlib.Path, metavar='PACKAGE',
                        help='refuse a package whose card imports do not resolve in its runtimes or the card glibc')
    parser.add_argument('--check-reference', type=pathlib.Path, metavar='REFERENCE',
                        help='refuse a binding reference that is not a release build from --config\'s KNC_ROOT, or is '
                             '--package itself')
    parser.add_argument('--package', dest='output', type=pathlib.Path,
                        help='the package being built (with --check-reference)')
    parser.add_argument('--options', type=pathlib.Path, metavar='CONFIG',
                        help='print compiler.txt\'s options= line for CONFIG, then exit')
    parser.add_argument('--pins', nargs='+', metavar=('PREFIX', 'RUNTIME_PREFIX'),
                        help='print the pin block for an installed prefix (runtimes from RUNTIME_PREFIX, default '
                             'PREFIX), then exit')
    parser.add_argument('--with-lto', action='store_true', help='include lto1 in --pins or --check-pins')
    args = parser.parse_args()
    try:
        if args.record:
            require(len(args.record) >= 3 and args.package is None, 'usage: --record KNC_ROOT KNC_RUNTIME_ROOT RUNTIME...')
            lto = args.config and load_config(args.config).get('option:LTO') == '1'
            values = identity(args.record[0], args.record[1], lto)
            sys.stdout.buffer.write(compiler_record(args.record[0], args.record[1], values, args.record[2:]).encode())
            sys.exit(0)
        if args.pins:
            require(len(args.pins) <= 2 and args.package is None, 'usage: --pins PREFIX [RUNTIME_PREFIX]')
            sys.stdout.buffer.write(pin_block(identity(args.pins[0], args.pins[-1], args.with_lto)).encode())
            sys.exit(0)
        if args.check_options:
            check_options(args.check_options)
            sys.exit(0)
        if args.check_reference:
            require(args.config and args.output, 'usage: --check-reference REF --config CONFIG --package PACKAGE')
            check_reference(args.check_reference, args.config, args.output)
            sys.exit(0)
        if args.check_imports:
            check_imports(args.check_imports)
            sys.exit(0)
        if args.options:
            sys.stdout.buffer.write((options_line(load_config(args.options.as_posix())) + '\n').encode())
            sys.exit(0)
        if args.check_pins:
            check_pins(args.check_pins, args.with_lto)
            sys.exit(0)
        require(args.package is not None, 'usage: check_package.py PACKAGE_DIRECTORY [--config ENV]')
        check(args.package, args.config)
    except (ValueError, OSError, ET.ParseError, UnicodeDecodeError) as error:
        print('FAIL package: ' + str(error), file=sys.stderr)
        sys.exit(1)
