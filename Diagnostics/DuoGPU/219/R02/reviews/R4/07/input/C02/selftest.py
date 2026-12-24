"""C02 v4 minimal offline repro. Written only; NOT run in R3/R4 (static rounds).
PYTHONDONTWRITEBYTECODE=1 python3 -I -B selftest.py <A1 dir> <out dir>"""
import sys
import importlib.util
from pathlib import Path


def main(a1, out):
    here = Path(__file__).resolve().parent
    spec = importlib.util.spec_from_file_location('c02patch4', here / 'patch.py')
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    for name in m.PAYLOAD:
        m.payload(name)  # hash and link checks of every payload next to the script
    out.mkdir(parents=True, exist_ok=True)
    for n in sorted(set(m.NATIVE) | {'apple', 'post'}):
        s = (a1 / f'{n}.metal').read_text()
        assert m.transform(s, 'off') is s
        assert m.transform(s, 'on', near=False).count('c07 == 3') == 0  # independent NearOnly off
        for mode in ('split', 'on'):
            t = m.transform(s, mode)
            native = n in m.NATIVE
            assert (t != s) == native, n
            if native:
                assert t.count(m.RET) == 1 and t.count('c07 == 3') == 1
                assert 'l07_rt_gate_bits(g.optics.x) && l07_sun_w_on(g.sun.w) && l07_sun_ok(_e57.xyz)' in t
                assert 'L07_SEMANTICS 4' in t and 'l07_classify_coarse' in t
                assert ('L07_CERT(o07' in t) == (mode == 'on')
                assert 'l07_cert_ss07' not in t
                # the only new intersector call is inside the existing nativeHit helper
                assert t.count('nativeHit(') == s.count('nativeHit(') + 1
                try:
                    m.transform(t, mode)
                    raise AssertionError('double apply accepted')
                except RuntimeError:
                    pass
            (out / f'{n}.{mode}.metal').write_text(t)
    for bad in ('', 'bogus'):
        try:
            m.transform('x', bad)
            raise AssertionError('bad mode accepted')
        except ValueError:
            pass
    try:
        m.apply(out)
        raise AssertionError('apply outside D/work accepted')
    except RuntimeError:
        pass
    try:
        m.payload('../R3/C02/light07.rs')
        raise AssertionError('foreign payload accepted')
    except RuntimeError:
        pass
    print('C02 v4 selftest ok')


if __name__ == '__main__':
    main(Path(sys.argv[1]), Path(sys.argv[2]))
