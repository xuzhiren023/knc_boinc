"""Floating-point and correctness flags forbidden by the S13-19 exact build."""
import re

# Flags that let the compiler change floating-point results (round 2). For our correctness flags, any other spelling
# (-ffp-contract=fast or =on, -fstrict-aliasing, -fmath-errno, -fno-openmp) is refused wherever it appears.
RELAXING = re.compile(r'^(-Ofast|-ffast-math|-funsafe-math-optimizations|-fassociative-math|-freciprocal-math|'
                      r'-ffinite-math-only|-fno-signed-zeros|-fno-trapping-math|-fexcess-precision=fast|'
                      r'-fcx-limited-range|-fcx-fortran-rules|-mdaz-ftz|-mrecip(=.*)?|-mfpmath=.*|'
                      r'-fsingle-precision-constant|'
                      # Round 3: x87 precision and IEEE-compliance controls (the card's scalar double is x87).
                      r'-mno-ieee-fp|-mpc(32|64|80)|-f(no-)?float-store|-fexcess-precision=.*|-mno-fancy-math-387|'
                      r'-mfancy-math-387|-mno-80387|-msoft-float)$')
OURS = [(re.compile(r'^-ffp-contract='), '-ffp-contract=off'),
             (re.compile(r'^-f(no-)?strict-aliasing$'), '-fno-strict-aliasing'),
             (re.compile(r'^-f(no-)?math-errno$'), '-fno-math-errno'),
             (re.compile(r'^-f(no-)?openmp$'), '-fopenmp')]


def relaxed(cmd):
    """Relaxing flags on a tool's command line, and any other spelling of our correctness flags."""
    bad = [t for t in cmd if RELAXING.match(t)]
    for pattern, want in OURS:
        bad += [t for t in cmd if pattern.match(t) and t != want]
    return bad
