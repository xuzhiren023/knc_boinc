#!/usr/bin/env python3
"""Check this project's anonymous-platform manifest against its package files.

S13-18: the package also carries compiler.txt (compiler and runtime provenance). The compiler config (default
config/<release-profile>.env, or --config FILE) names the prefixes (KNC_ROOT, KNC_RUNTIME_ROOT) and pins their
qualified identity (KNC_VERSION, KNC_SHA256_*). The checker refuses a package whose compiler.txt or card runtimes
differ from the pins; --check-pins refuses an installed prefix that drifted from them (make_package.sh runs it
before building); --pins prints the pin block of an installed prefix.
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
LIBEXEC = 'libexec/gcc/k1om-mpss-linux/16.2.0/'
# Pin key -> file under KNC_ROOT (compiler) or the driver's -print-prog-name (assembler, linker).
COMPILER_FILES = [('KNC_SHA256_GCC', 'bin/k1om-mpss-linux-gcc.exe'), ('KNC_SHA256_CC1', LIBEXEC + 'cc1.exe'),
                  ('KNC_SHA256_CC1PLUS', LIBEXEC + 'cc1plus.exe'),
                  ('KNC_SHA256_VMATH', 'lib/gcc/k1om-mpss-linux/16.2.0/libknc_vmath.a')]
TOOLS = [('KNC_SHA256_AS', 'as'), ('KNC_SHA256_LD', 'ld')]
# Pin key -> shipped card runtime under KNC_RUNTIME_ROOT/k1om-mpss-linux/lib64.
RUNTIMES = [('KNC_SHA256_LIBGCC_S', 'libgcc_s.so.1'), ('KNC_SHA256_LIBGOMP', 'libgomp.so.1'),
            ('KNC_SHA256_LIBSTDCXX', 'libstdc++.so.6')]
PINS = ['KNC_VERSION'] + [k for k, _ in COMPILER_FILES + TOOLS + RUNTIMES]
NO_VERSION = '(no VERSION file)'
# The GCC-KNC prefixes keep Cygwin symlinks (libgomp.so.1 -> libgomp.so.1.0.0) that native Windows Python cannot
# open; Cygwin cat follows them. The Cygwin driver also needs this directory on PATH.
CYGWIN_BIN = os.environ.get('KNC_CYGWIN_BIN', 'C:/Users/xuzhi/Documents/gcc_knc/.work/_shared/toolchain/cygwin/bin')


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
        exported = re.fullmatch(r'export (KNC_ROOT|KNC_RUNTIME_ROOT|{})=(.*)'.format('|'.join(PINS)), line)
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


def identity(knc_root, runtime_root):
    """The pin values of an installed compiler prefix and runtime prefix."""
    knc_root, runtime_root = knc_root.rstrip('/'), runtime_root.rstrip('/')
    version = pathlib.Path(host_path(knc_root + '/VERSION'))
    values = {'KNC_VERSION': version.read_text(encoding='utf-8').rstrip('\n') if version.is_file() else NO_VERSION}
    for key, name in COMPILER_FILES:
        values[key] = sha256(read_bytes(knc_root + '/' + name))
    for key, tool in TOOLS:
        values[key] = sha256(read_bytes(tool_path(knc_root, tool)))
    for key, name in RUNTIMES:
        values[key] = sha256(read_bytes(runtime_root + '/k1om-mpss-linux/lib64/' + name))
    return values


def pin_block(values):
    lines = ["export KNC_VERSION='{}'".format(values['KNC_VERSION'].replace('\n', '\\n'))]
    return '\n'.join(lines + ['export {}={}'.format(key, values[key]) for key in PINS[1:]]) + '\n'


def compiler_record(knc_root, runtime_root, values, runtimes):
    """The text of compiler.txt: prefixes, identity values (installed or pinned) and the shipped runtime names."""
    lines = ['KNC_ROOT=' + knc_root.rstrip('/')]
    lines += ['VERSION=' + text for text in values['KNC_VERSION'].split('\n')]
    lines += ['sha256={} {}'.format(values[key], name) for key, name in COMPILER_FILES]
    lines += ['sha256={} {} (-print-prog-name)'.format(values[key], tool) for key, tool in TOOLS]
    lines.append('KNC_RUNTIME_ROOT=' + runtime_root.rstrip('/'))
    names = dict((name, key) for key, name in RUNTIMES)
    for name in sorted(runtimes):
        require(name in names, 'unexpected card runtime {} (pinned: {})'.format(name, ', '.join(sorted(names))))
        lines.append('runtime_sha256={} {}'.format(values[names[name]], name))
    return '\n'.join(lines) + '\n'


def pinned(config):
    config = pathlib.Path(config).as_posix()
    values = load_config(config)
    missing = [key for key in ['KNC_ROOT', 'KNC_RUNTIME_ROOT'] + PINS if key not in values]
    require(not missing, '{} sets no {}'.format(config, ', '.join(missing)))
    return values


def check_pins(config):
    """Refuse an installed prefix whose identity differs from the config's pins."""
    config = pathlib.Path(config).as_posix()
    values = pinned(config)
    installed = identity(values['KNC_ROOT'], values['KNC_RUNTIME_ROOT'])
    drift = ['  {}: pinned {}, installed {}'.format(key, values[key], installed[key])
             for key in PINS if installed[key] != values[key]]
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
    actual = (package / 'compiler.txt').read_text(encoding='utf-8')
    expected = compiler_record(values['KNC_ROOT'], values['KNC_RUNTIME_ROOT'], values, runtimes)
    for got, want in zip(actual.splitlines() + [''] * 99, expected.splitlines()):
        require(got == want, 'compiler.txt does not match {}: expected "{}", got "{}"'.format(config, want, got))
    require(actual == expected, 'compiler.txt does not match {}: extra lines'.format(config))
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
    parser.add_argument('--pins', nargs='+', metavar=('PREFIX', 'RUNTIME_PREFIX'),
                        help='print the pin block for an installed prefix (runtimes from RUNTIME_PREFIX, default '
                             'PREFIX), then exit')
    args = parser.parse_args()
    try:
        if args.record:
            require(len(args.record) >= 3 and args.package is None, 'usage: --record KNC_ROOT KNC_RUNTIME_ROOT RUNTIME...')
            values = identity(args.record[0], args.record[1])
            sys.stdout.buffer.write(compiler_record(args.record[0], args.record[1], values, args.record[2:]).encode())
            sys.exit(0)
        if args.pins:
            require(len(args.pins) <= 2 and args.package is None, 'usage: --pins PREFIX [RUNTIME_PREFIX]')
            sys.stdout.buffer.write(pin_block(identity(args.pins[0], args.pins[-1])).encode())
            sys.exit(0)
        if args.check_pins:
            check_pins(args.check_pins)
            sys.exit(0)
        require(args.package is not None, 'usage: check_package.py PACKAGE_DIRECTORY [--config ENV]')
        check(args.package, args.config)
    except (ValueError, OSError, ET.ParseError, UnicodeDecodeError) as error:
        print('FAIL package: ' + str(error), file=sys.stderr)
        sys.exit(1)
