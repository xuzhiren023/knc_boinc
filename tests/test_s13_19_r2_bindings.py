"""S13-19 round 2, point 4: math call sites are compared per source line, per callee and per count; every
difference fails unless it is listed in the reviewed file, and a call that appears where the reference folded it
(exp(c) under -fno-builtin-exp) is caught even though exp is called elsewhere.
"""
import importlib.util
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('symbols', ROOT / 'scripts/s13-19-symbols.py')
symbols = importlib.util.module_from_spec(spec)
spec.loader.exec_module(symbols)


def main():
    base = {'a.c:10': {'exp@plt': 1}, 'b.c:5': {'pow@plt': 2}, 'c.c:7': {'atan2@plt': 1}}
    same = {'a.c:10': {'exp@plt': 1}, 'b.c:5': {'pow@plt': 2}, 'c.c:7': {'atan2@plt': 1}}
    assert symbols.compare_sites(base, same, 'X', []) == [], 'identical sites flagged'
    folded = dict(same, **{'d.c:3': {'exp@plt': 1}})       # exp(c) folded in the reference, called in the variant
    diffs = symbols.compare_sites(base, folded, 'X', [])
    assert [(d[0], d[1], d[2], d[3]) for d in diffs] == [('d.c:3', 'exp@plt', 0, 1)] and not diffs[0][4], diffs
    counted = dict(same, **{'b.c:5': {'pow@plt': 3}})       # one more call at a line
    assert [d[:4] for d in symbols.compare_sites(base, counted, 'X', [])] == [('b.c:5', 'pow@plt', 2, 3)]
    gone = {k: v for k, v in same.items() if k != 'c.c:7'}  # a call vanished
    assert [d[:4] for d in symbols.compare_sites(base, gone, 'X', [])] == [('c.c:7', 'atan2@plt', 1, 0)]
    rebound = dict(same, **{'a.c:10': {'__knc_vmath_exp_1': 1}})
    assert sorted(d[:4] for d in symbols.compare_sites(base, rebound, 'X', [])) == [
        ('a.c:10', '__knc_vmath_exp_1', 0, 1), ('a.c:10', 'exp@plt', 1, 0)]
    review = symbols.parse_review(['L.* c.c:7 atan2@plt 1 0  # dead code after LTO', '# comment', ''])
    assert all(d[4] for d in symbols.compare_sites(base, gone, 'L', review)), 'reviewed difference not accepted'
    assert not any(d[4] for d in symbols.compare_sites(base, gone, 'Pn', review)), 'review leaked to another variant'
    bad = symbols.compare_sites(base, dict(gone, **{'b.c:5': {'pow@plt': 3}}), 'L', review)
    assert [d[:4] for d in bad if not d[4]] == [('b.c:5', 'pow@plt', 2, 3)], bad
    print('PASS per-line, per-callee, per-count comparison; reviewed entries apply only to their variants')
    print('PASS S13-19 round 2 point 4')


if __name__ == '__main__':
    main()
