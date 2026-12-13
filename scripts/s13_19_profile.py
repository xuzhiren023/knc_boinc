"""Identify and stage GCC feedback for an S13-19 use build."""
import argparse
import hashlib
import os
from pathlib import Path
import re
import shutil
import sys


def native_path(path):
    if sys.platform == 'win32':
        path = re.sub(r'^/(?:cygdrive/)?([a-zA-Z])/', r'\1:/', str(path))
    return Path(path).resolve()


def counters(directory):
    def fail(exc):
        raise exc

    files = []
    for parent, _, names in os.walk(directory, onerror=fail):
        for name in names:
            if name.endswith('.gcda'):
                path = Path(parent) / name
                if not path.is_file() or not path.stat().st_size:
                    raise ValueError(f'empty or nonregular counter: {path}')
                files.append(path.relative_to(directory))
    if not files:
        raise ValueError(f'{directory} holds no .gcda files')
    return sorted(files, key=lambda p: p.as_posix())


def digest(directory):
    directory = native_path(directory)
    result = hashlib.sha256()
    for path in counters(directory):
        result.update(path.as_posix().encode('utf-8') + b'\0')
        result.update(hashlib.sha256((directory / path).read_bytes()).digest())
    return result.hexdigest()


def stage(source, destination):
    source, destination = native_path(source), native_path(destination)
    if source in destination.parents or destination in source.parents:
        raise ValueError(f'PGO_PROFILE and OUT overlap: {source}, {destination}')
    units = counters(source)
    if source == destination:
        return
    for unit in units:
        target = destination / unit
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source / unit, target)
    # Clean stale counters only after all source counters have been copied.
    for unit in set(counters(destination)) - set(units):
        (destination / unit).unlink()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('profile')
    parser.add_argument('--stage', metavar='OUT')
    args = parser.parse_args()
    try:
        if args.stage:
            stage(args.profile, args.stage)
        else:
            print(digest(args.profile))
    except (ValueError, OSError) as exc:
        sys.exit(str(exc))
