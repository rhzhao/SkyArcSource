"""C02 minimal offline repro. Run: PYTHONDONTWRITEBYTECODE=1 python3 -I -B selftest.py <A1 dir> <out dir>
Checks off == src, split/on change only the five native libs, double application is
rejected, the original return expression and intersect/buffer counts are unchanged."""
import sys
import importlib.util
from pathlib import Path


def main(a1, out):
    here = Path(__file__).resolve().parent
    spec = importlib.util.spec_from_file_location('c02patch', here / 'patch.py')
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    out.mkdir(parents=True, exist_ok=True)
    native = {'hardware', 'daylight', 'clear_dusk', 'nocturnal', 'night'}
    for n in sorted(native | {'apple', 'post'}):
        s = (a1 / f'{n}.metal').read_text()
        assert m.transform(s, 'off') is s
        for mode in ('split', 'on'):
            t = m.transform(s, mode)
            assert (t != s) == (n in native), n
            if n in native:
                assert t.count(m.RET) == 1 and 'c07 == 2' in t
                assert ('L07_CERT(o07' in t) == (mode == 'on')
                try:
                    m.transform(t, mode)
                    raise AssertionError('double apply accepted')
                except RuntimeError:
                    pass
            (out / f'{n}.{mode}.metal').write_text(t)
    try:
        m.transform('', 'bogus')
        raise AssertionError('bad mode accepted')
    except ValueError:
        pass
    print('C02 selftest ok')


if __name__ == '__main__':
    main(Path(sys.argv[1]), Path(sys.argv[2]))
