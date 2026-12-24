"""07 C02 light semantics. No top-level side effects.

transform(src, mode='on') -> str
  off   : returns src unchanged.
  split : inserts light07.metal before town_sun and restructures the single
          city_query site with cert fixed to -1 (pure interface; always original query).
  on    : same, cert = L07_CERT(o07, _e57.xyz). Default macro is (-1), so on alone is
          image-identical; M2/S4 define L07_CERT (and any binding) before the header.
Applies to hardware/daylight/clear_dusk/nocturnal/night. Files without the native
city_query site (apple, post) are returned unchanged. No binding change. Anchors that
drift or double application raise.

apply(root) : copies light07.rs as a NEW file into a disposable clone under D/work.
  No wiring (M2 aggregates, C03 wires).
"""
from pathlib import Path

D = Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02')
HERE = Path(__file__).resolve().parent

SITE = ('    CityHit _e60 = city_query(p_24 + metal::float3(0.0, 0.12, 0.0), _e57.xyz, 1150.0, true, g, '
        'nativeScene, surfaceColors, _buffer_sizes);\n')
RET = ('    return 1.0 - ((0.94 * (1.0 - metal::smoothstep(0.84 * 1150.0, 1150.0, _e60.d))) * '
       '(1.0 - metal::smoothstep(2250.0, 3250.0, dist_5)));\n')
HEAD = 'float town_sun(\n'
MISS = '{}, metal::float3(0.0), metal::float4(0.0)}'


def _one(s, old, new):
    n = s.count(old)
    if n != 1:
        raise RuntimeError('C02 anchor drift (%d): %r' % (n, old[:80]))
    return s.replace(old, new)


def _gate(cert):
    return ('    metal::float3 o07 = p_24 + metal::float3(0.0, 0.12, 0.0);\n'
            '    // RT off: original city_query returns miss; a DARK proof must not darken it.\n'
            '    int c07 = !(g.optics.x < 0.5) ? ' + cert + ' : -1;\n'
            '    CityHit _e60;\n'
            '    if (c07 == 1) {\n'
            '        _e60 = CityHit {1150.0, ' + MISS + ';\n'
            '    } else if (c07 == 2) {\n'
            '        _e60 = CityHit {L07_DARK_D, ' + MISS + ';\n'
            '    } else {\n'
            '        _e60 = city_query(o07, _e57.xyz, 1150.0, true, g, nativeScene, surfaceColors, _buffer_sizes);\n'
            '    }\n')


def transform(src, mode='on'):
    if mode == 'off':
        return src
    if mode not in ('split', 'on'):
        raise ValueError(mode)
    if SITE not in src:
        if 'l07_' in src or 'L07_' in src:
            raise RuntimeError('C02 already applied')
        return src  # apple / post: no native shadow site
    if 'l07_' in src or 'L07_' in src:
        raise RuntimeError('C02 already applied')
    # The return expression must stay byte-identical: certificates only choose d.
    if src.count(RET) != 1 or src.count(HEAD) != 1:
        raise RuntimeError('C02 town_sun shape drift')
    header = (HERE / 'light07.metal').read_text()
    s = _one(src, HEAD, header + HEAD)
    s = _one(s, SITE, _gate('-1' if mode == 'split' else 'L07_CERT(o07, _e57.xyz)'))
    assert s.count(RET) == 1 and s.count('tracer.intersect(') == src.count('tracer.intersect(')
    assert s.count('[[buffer(') == src.count('[[buffer(')
    return s


def apply(root):
    r = Path(root).resolve()
    if r.parent.parent != D / 'work' and r.parent != D / 'work':
        raise RuntimeError('C02 apply only on a disposable clone under D/work: %s' % r)
    if not (r / 'graphics/src/apple').is_dir():
        raise RuntimeError('not a SkyArc source clone')
    dst = r / 'graphics/src/apple/solar07/light07.rs'
    if dst.exists():
        raise RuntimeError('C02 already applied')
    dst.parent.mkdir(exist_ok=True)
    dst.write_text((HERE / 'light07.rs').read_text())
    return [dst]
