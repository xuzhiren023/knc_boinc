#!/usr/bin/env python3
"""Launch an engineer on one CPU slot; descendants inherit the Windows mask.

SLOT=0|1|2 selects 14 logical CPUs (0-13, 14-27, 28-41) on the 48-thread workstation. CODEX_CPU_MASK (hex)
overrides it. A host with fewer CPUs gets the mask cut to what it has.
"""
import ctypes
from ctypes import wintypes
import os
import subprocess
import sys

WIDTH = 14


def mask():
    if os.environ.get('CODEX_CPU_MASK'):
        return int(os.environ['CODEX_CPU_MASK'], 16)
    slot = int(os.environ.get('SLOT', '0'))
    if slot not in (0, 1, 2):
        raise SystemExit('SLOT must be 0, 1 or 2')
    count = os.cpu_count() or WIDTH
    usable = (((1 << WIDTH) - 1) << (slot * WIDTH)) & ((1 << count) - 1)
    return usable or (1 << min(WIDTH, count)) - 1


def main():
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.GetCurrentProcess.restype = wintypes.HANDLE
    kernel.SetProcessAffinityMask.argtypes = [wintypes.HANDLE, ctypes.c_size_t]
    kernel.SetProcessAffinityMask.restype = wintypes.BOOL
    if not kernel.SetProcessAffinityMask(kernel.GetCurrentProcess(), mask()):
        raise ctypes.WinError(ctypes.get_last_error())
    return subprocess.call(sys.argv[1:])


if __name__ == '__main__':
    sys.exit(main())
