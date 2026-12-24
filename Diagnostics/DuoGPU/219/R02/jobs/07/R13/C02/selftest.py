"""C02 v12 minimal offline repro. Written only; NOT run in R3-R12 (static rounds).
PYTHONDONTWRITEBYTECODE=1 python3 -I -B selftest.py <A1 dir> <out dir>"""
import sys
import importlib.util
from pathlib import Path


def main(a1, out):
    here = Path(__file__).resolve().parent
    spec = importlib.util.spec_from_file_location('c02patch5', here / 'patch.py')
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    for name in m.PAYLOAD:
        m.payload(name)  # hash and link checks of every payload next to the script
    e = m.m2_embed()  # R7: the M2 contract is data, consistent with the transform
    assert e['gate'] == m.GATE and e['direct_a_line'] == m.RET and e['fast_ret_line'] == m.FAST_RET
    assert e['fast_ret_default'] is False and 'l07_gate' in e['header'] and e['blocks_component'] == 2
    # R9: the one M2 embed point
    lk = 'm2_lookup07(dir07, pool07, k07, o07, _e57.xyz, _e57.w, g.optics.x)'
    b = m.site_block(lk)
    assert b.count('0.12') == 0 and b.count('l07_origin(p_24)') == 1 and b.count(m.QUERY_LINE) == 1
    assert e['site_block'].replace('{LOOKUP}', lk) == b and 'l07_site_open' in e['header']
    for bad in ('m2_lookup07(p_24 + metal::float3(0.0, 0.12, 0.0))', 'm2_lookup07(p_24)'):
        try:
            m.site_block(bad)
            raise AssertionError('bad lookup accepted')
        except ValueError:
            pass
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
                assert 'int c07 = ' + m.GATE in t and m.GATE.startswith('l07_site_open(o07,')
                assert 'L07_SEMANTICS 9' in t and 'l07_direct_fast' in t and 'l07_direct_a' in t
                assert t.count('l07_origin(p_24)') == 1  # origin lifted once at the site
                assert m.check_site(t) == 'site'  # same-source check on the assembled library
                assert m.check_site(s, s) == 'A'  # recipe all off: A, item by item
                # S5 full variant (query rewritten to `.d`) must not be refused
                s5 = t.replace('        _e60 = city_query(o07, _e57.xyz,', '        _e60.d = city_query(o07, _e57.xyz,', 1)
                assert m.check_site(s5) == 'site'
                # a comment mentioning 0.12 or a 0.125 literal is not a lift
                assert m.check_site(t.replace(m.ORIGIN, m.ORIGIN + '    // was p_24 + 0.12\n')) == 'site'
                try:
                    m.check_site(t.replace('o07, _e57.xyz, 1150.0, true', 'o07, ray07, 1150.0, true', 1))
                    raise AssertionError('foreign direction accepted')
                except RuntimeError:
                    pass
                try:
                    m.check_site(t.replace('l07_origin(p_24)', 'p_24 + metal::float3(0.0, 0.12, 0.0)'))
                    raise AssertionError('double lift accepted')
                except RuntimeError:
                    pass
                f = m.transform(s, mode, fast_ret=True)
                assert f.count(m.RET) == 0 and f.count(m.FAST_RET) == 1  # independent switch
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
    print('C02 v5 selftest ok')


if __name__ == '__main__':
    main(Path(sys.argv[1]), Path(sys.argv[2]))
