"""07 C02 light semantics v3 + shadow07 (R02 R3links). No top-level side effects. Standalone: reads
only light07.metal / light07.rs from this file's own directory (no cross-directory
reads). NOT executed in R3 (static round).

transform(src, mode='on', near=True) -> str
  off   : returns src unchanged (identity, same object).
  split : inserts light07.metal v2 before town_sun and restructures the single native
          shadow city_query site with cert fixed to -1 (pure interface; always original).
  on    : same, cert = L07_CERT(o07, _e57.xyz). Default macro (-1) keeps it image-identical
          until M2 defines L07_CERT (S4 sun219_checked on slots 8/9/10, binding.md).
  near  : False drops the NEAR_ONLY branch (code 3 then takes the original query);
          independent off switch for the S5 nearest-only path.
Applies to hardware/daylight/clear_dusk/nocturnal/night; apple/post returned unchanged.
No binding change. Anchor drift or double application raises.

apply(root) : adds solar219/light07.rs, solar219/shadow07.rs (pure sun-shadow direction /
  long-shadow functions, uses only `super::light07`) and solar219/light07.metal as NEW files in a
  disposable clone under D/work. No wiring (M2 aggregates, C03 wires). (N07-04 path)
"""
from pathlib import Path

D = Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02')
HERE = Path(__file__).resolve().parent

SITE = ('    CityHit _e60 = city_query(p_24 + metal::float3(0.0, 0.12, 0.0), _e57.xyz, 1150.0, true, g, '
        'nativeScene, surfaceColors, _buffer_sizes);\n')
RET = ('    return 1.0 - ((0.94 * (1.0 - metal::smoothstep(0.84 * 1150.0, 1150.0, _e60.d))) * '
       '(1.0 - metal::smoothstep(2250.0, 3250.0, dist_5)));\n')
HEAD = 'float town_sun(\n'
EARLY = '    bool _e2 = no_direct_sun(g);\n    if (_e2) {\n        return 1.0;\n    }\n'
NATIVE_HIT = 'metal::float2 nativeHit(\n'
MISS = '{}, metal::float3(0.0), metal::float4(0.0)}'
NATIVE = ('hardware', 'daylight', 'clear_dusk', 'nocturnal', 'night')


def _one(s, old, new):
    n = s.count(old)
    if n != 1:
        raise RuntimeError('C02 anchor drift (%d): %r' % (n, old[:80]))
    return s.replace(old, new)


def gate(cert, near=True):
    nearest = ('    } else if (c07 == 3) {\n'
               '        metal::float2 h07 = nativeHit(o07, _e57.xyz, 1150.0, 0.58, nativeScene);\n'
               '        _e60 = CityHit {h07.x, ' + MISS + ';\n') if near else ''
    return ('    metal::float3 o07 = p_24 + metal::float3(0.0, 0.12, 0.0);\n'
            '    // C02 v3: sun.w>0 is guaranteed by no_direct_sun above; RT gate on IEEE bits\n'
            '    // (positive, finite, > 0.5) and the sun vector proven finite before use.\n'
            '    int c07 = (l07_rt_gate_bits(g.optics.x) && l07_sun_ok(_e57.xyz)) ? (' + cert + ') : -1;\n'
            '    CityHit _e60;\n'
            '    if (c07 == 1) {\n'
            '        _e60 = CityHit {1150.0, ' + MISS + ';\n'
            '    } else if (c07 == 2) {\n'
            '        _e60 = CityHit {L07_DARK_D, ' + MISS + ';\n'
            + nearest +
            '    } else {\n'
            '        _e60 = city_query(o07, _e57.xyz, 1150.0, true, g, nativeScene, surfaceColors, _buffer_sizes);\n'
            '    }\n')


def transform(src, mode='on', near=True):
    if mode == 'off':
        return src
    if mode not in ('split', 'on'):
        raise ValueError(mode)
    applied = 'l07_' in src or 'L07_' in src
    if applied:
        raise RuntimeError('C02 already applied')
    if SITE not in src:
        return src  # apple / post: no native shadow site
    if src.count(RET) != 1 or src.count(HEAD) != 1 or src.count(NATIVE_HIT) != 1:
        raise RuntimeError('C02 town_sun shape drift')
    body = src[src.index(HEAD):]
    body = body[:body.index('\n}\n')]
    if EARLY not in body or body.index(EARLY) > body.index(SITE):
        raise RuntimeError('C02 no_direct_sun early-out must precede the site')
    if src.index(NATIVE_HIT) > src.index(HEAD):
        raise RuntimeError('C02 nativeHit must be declared before town_sun')
    header = (HERE / 'light07.metal').read_text()
    s = _one(src, HEAD, header + HEAD)
    s = _one(s, SITE, gate('-1' if mode == 'split' else 'L07_CERT(o07, _e57.xyz)', bool(near)))
    assert s.count(RET) == 1
    assert s.count('tracer.intersect(') == src.count('tracer.intersect(')
    assert s.count('[[buffer(') == src.count('[[buffer(')
    return s


def apply(root):
    r = Path(root).resolve()
    work = (D / 'work').resolve()
    if work not in r.parents:
        raise RuntimeError('C02 apply only on a disposable clone under D/work: %s' % r)
    a = r / 'graphics/src/apple'
    if not a.is_dir():
        raise RuntimeError('not a SkyArc source clone')
    out = []
    for name in ('light07.rs', 'shadow07.rs', 'light07.metal'):
        dst = a / 'solar219' / name
        if dst.exists():
            raise RuntimeError('C02 already applied: %s' % dst)
        out.append(dst)
    (a / 'solar219').mkdir(exist_ok=True)
    for dst in out:
        dst.write_text((HERE / dst.name).read_text())
    return out
