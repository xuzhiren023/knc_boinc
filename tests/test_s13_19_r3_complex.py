"""S13-19 round 3, point 4: the binding check covers complex libm callees (cabs, cpow, csqrt, ... and f/l forms);
variant A's program calls them from nbody_caustic.c, so those sites appear in its report."""
import importlib.util
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('symbols', ROOT / 'scripts/s13-19-symbols.py')
symbols = importlib.util.module_from_spec(spec)
spec.loader.exec_module(symbols)


def main():
    for name in ('cabs', 'cpow', 'csqrt', 'cexp', 'clog', 'carg', 'cpowf', 'csqrtl', 'cabsf', 'ccosh', 'catan2'[:5]):
        assert symbols.MATH.match(name), name + ' is not a math callee'
    assert not symbols.MATH.match('calloc') and not symbols.MATH.match('clock'), 'non-math c* names matched'
    sites = symbols.facts(str(ROOT / 'build/s13-19/card/A/milkyway_nbody.mic'))['sites']
    caustic = {w: dict(t) for w, t in sites.items() if 'nbody_caustic.c' in w}
    callees = set(t.split('@')[0] for t in sum((list(t) for t in caustic.values()), []))
    assert {'cabs', 'cpow', 'csqrt'} <= callees, caustic
    print('PASS complex callees at {} nbody_caustic.c lines: {}'.format(len(caustic), ' '.join(sorted(callees))))
    print('PASS S13-19 round 3 point 4')


if __name__ == '__main__':
    main()
