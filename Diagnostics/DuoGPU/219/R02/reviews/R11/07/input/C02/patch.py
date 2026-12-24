"""07 C02 light semantics v9 + shadow07 + admit07 (R02 R11). No top-level side effects.
Standalone and relocatable: works unchanged from jobs/07/R11/C02, a frozen same-round
copy (review input/C02), or a published copy, because it reads ONLY its own directory's
payload files and verifies each by sha256 first (never a previous round, never a sibling
directory). NOT executed in R3-R11 (static rounds). R11: check_site().
M2's ONE embed point is site_block(lookup) (template also in m2_embed()['site_block']):
it lifts the origin once (l07_origin), applies the single folded domain gate
(l07_site_open), keeps the city_query line verbatim (S5 anchor) and A's return line
(old-style lighting) untouched. This transform remains C02's standalone reference.

transform(src, mode='on', near=True, fast_ret=False) -> str
  off   : returns src unchanged (identity, same object).
  split : inserts light07.metal v9 before town_sun and restructures the single native
          shadow city_query site with cert fixed to -1 (pure interface; always original).
  on    : same, cert = L07_CERT(o07, _e57.xyz). Default macro (-1) keeps it image-identical
          until M2 defines L07_CERT (S4 sun219_checked on slots 8/9/10, binding.md).
  near  : False drops the NEAR_ONLY branch (code 3 then takes the original query);
          independent off switch for the S5 nearest-only path.
  fast_ret : True replaces only the town_sun return line by the shared low-cost
          l07_direct_fast(c07, _e60.d, dist_5) (day and dusk share it). Default False keeps
          the original return line byte-identical. Independent switch.
The certificate gate is the single folded l07_site_open(o07, _e57, g.optics.x, dist_5) with
o07 = l07_origin(p_24) (RT, intensity, direction/horizon, view distance, |o07| < 32768).
Applies to hardware/daylight/clear_dusk/nocturnal/night; apple/post returned unchanged.
No binding change. Anchor drift, payload mismatch or double application raises.

apply(root) : adds solar219/light07.rs, shadow07.rs, admit07.rs and light07.metal as NEW
  files in a disposable clone anywhere under D/work. Refuses symlinked payloads,
  symlinked or escaping targets. No wiring (M2 aggregates, C03 wires).
"""
import hashlib
import re
from pathlib import Path

D = Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02')
HERE = Path(__file__).resolve().parent

# sha256 of the payload files that must sit next to this script (N07-R3-01).
PAYLOAD = {
    'light07.rs': '94049dae46c7619ff01dda60a35449af4db4659f5f3bbec34bd71372d9a52a20',
    'light07.metal': '6f59d1288ad6197235ee3489964bae950474a61263ace81297bc40c7cf353c23',
    'shadow07.rs': '79ddeb3671b196ee0172445c8232c81d4a089d7dfa680577158609f337f96a17',
    'admit07.rs': '928124eef1cef3d5dfe08bcc943aabb20883fad08ae1e89c5dbfd43979c422c2',
}
FAST_RET = '    return l07_direct_fast(c07, _e60.d, dist_5);\n'
ORIGIN = '    const metal::float3 o07 = l07_origin(p_24);\n'
GATE = 'l07_site_open(o07, _e57, g.optics.x, dist_5)'
QUERY_LINE = ('        _e60 = city_query(o07, _e57.xyz, 1150.0, true, g, nativeScene, surfaceColors, '
              '_buffer_sizes);\n')
# R9: M2's one embed point, structurally identical to M2 R8 town_block; {LOOKUP} is the
# S4/M2 lookup call (must use o07, must not lift again).
SITE_BLOCK = (ORIGIN +
              '    const int c07 = ' + GATE + ' ? ({LOOKUP}) : -1;\n'
              '    CityHit _e60 = CityHit {1150.0, {}, metal::float3(0.0), metal::float4(0.0)};\n'
              '    if (c07 == 2) {\n'
              '        _e60.d = 0.58;\n'
              '    } else if (c07 != 1) {\n'
              + QUERY_LINE +
              '    }\n')
NEAR_ONLY_CALL = 'nativeHit(o07, _e57.xyz, 1150.0, 0.58, nativeScene)'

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


def payload(name):
    """Read one payload file from this directory after link and hash checks."""
    if name not in PAYLOAD:
        raise RuntimeError('C02 unknown payload %r' % name)
    p = HERE / name
    if p.is_symlink() or not p.is_file() or p.resolve().parent != HERE:
        raise RuntimeError('C02 payload must be a regular file in %s: %s' % (HERE, name))
    data = p.read_bytes()
    if hashlib.sha256(data).hexdigest() != PAYLOAD[name]:
        raise RuntimeError('C02 payload hash mismatch: %s' % name)
    return data.decode('utf-8')


def gate(cert, near=True):
    nearest = ('    } else if (c07 == 3) {\n'
               '        metal::float2 h07 = nativeHit(o07, _e57.xyz, 1150.0, 0.58, nativeScene);\n'
               '        _e60 = CityHit {h07.x, ' + MISS + ';\n') if near else ''
    return (ORIGIN +
            '    // C02 v9: one folded bit gate. RT positive finite > 0.5; sun.w positive normal\n'
            '    // (no_direct_sun above, subnormal w excluded); sun.xz ±0/normal, sun.y positive normal;\n'
            '    // view distance +0..3250 finite (dist > 3250 already returned above); |o07| < 32768.\n'
            '    int c07 = ' + GATE + ' ? (' + cert + ') : -1;\n'
            '    CityHit _e60;\n'
            '    if (c07 == 1) {\n'
            '        _e60 = CityHit {1150.0, ' + MISS + ';\n'
            '    } else if (c07 == 2) {\n'
            '        _e60 = CityHit {L07_DARK_D, ' + MISS + ';\n'
            + nearest +
            '    } else {\n'
            '        _e60 = city_query(o07, _e57.xyz, 1150.0, true, g, nativeScene, surfaceColors, _buffer_sizes);\n'
            '    }\n')


def site_block(lookup):
    """R9: the one text M2 embeds in place of its town_block. `lookup` is the S4/M2
    lookup call; it must read the already lifted `o07` and must not lift again."""
    if not isinstance(lookup, str) or 'o07' not in lookup or '0.12' in lookup or '\n' in lookup:
        raise ValueError('C02 site_block: lookup must use o07, must not add 0.12, one line')
    return SITE_BLOCK.replace('{LOOKUP}', lookup)


def check_site(lib):
    """R11: static same-source check on the FULLY assembled library (after M2 and S5).
    Inside town_sun: the direction is this frame's uniform (_e57 = g.sun, declared once,
    never reassigned); the origin is lifted exactly once (l07_origin(p_24) -> o07,
    no other 0.12); the one domain gate is present once; every call taking o07 takes
    _e57.xyz next (lookup, city_query, nativeHit), except l07_site_open which takes _e57.
    Raises RuntimeError on any drift; returns None. Pure: no file access, no state."""
    if not isinstance(lib, str) or lib.count(HEAD) != 1:
        raise RuntimeError('C02 check_site: town_sun not found exactly once')
    body = lib[lib.index(HEAD):]
    end = body.find('\n}\n')
    if end < 0:
        raise RuntimeError('C02 check_site: town_sun has no end')
    body = body[:end]
    once = ('metal::float4 _e57 = g.sun;', ORIGIN.strip(), GATE)
    for k in once:
        if body.count(k) != 1:
            raise RuntimeError('C02 check_site: expected exactly once: %r' % k)
    if '0.12' in body:
        raise RuntimeError('C02 check_site: origin lifted more than once (extra 0.12)')
    if len(re.findall(r'\b_e57\s*=(?!=)', body)) != 1:
        raise RuntimeError('C02 check_site: _e57 (uniform sun) reassigned')
    if len(re.findall(r'\bo07\s*=(?!=)', body)) != 1:
        raise RuntimeError('C02 check_site: o07 reassigned')
    nxt = re.findall(r'\bo07\s*,\s*([A-Za-z_][A-Za-z0-9_.]*)', body)
    if not nxt or any(a not in ('_e57.xyz', '_e57') for a in nxt) or nxt.count('_e57') != 1:
        raise RuntimeError('C02 check_site: a call pairs o07 with another direction: %r' % nxt)
    if body.count('city_query(o07, _e57.xyz,') != 1 or 'city_query(p_24' in body:
        raise RuntimeError('C02 check_site: city_query must take o07 and _e57.xyz exactly once')
    return None


def m2_embed():
    """R7: everything M2 needs to embed C02 in its own single rewrite, as data.
    Same strings as Rust admit07::M2_CONTRACT. 'header' is the hash-checked
    light07.metal (insert once before town_sun). The default trunk keeps 'direct_a_line'
    (A's return) untouched; 'fast_ret_line' is an independent switch applied after S5
    and before the zero-weight gate."""
    return {
        'header': payload('light07.metal'),
        'site_block': SITE_BLOCK,
        'origin_line': ORIGIN,
        'gate': GATE,
        'direct_a_line': RET,
        'fast_ret_line': FAST_RET,
        'fast_ret_default': False,
        'lit_d': '1150.0',
        'dark_d': 'L07_DARK_D',
        'near_only_call': NEAR_ONLY_CALL,
        'blocks_component': 2,
        'lights_must_equal_publisher': True,
        'main_pass_required': True,
    }


def transform(src, mode='on', near=True, fast_ret=False):
    if mode == 'off':
        return src
    if mode not in ('split', 'on'):
        raise ValueError(mode)
    if 'l07_' in src or 'L07_' in src:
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
    header = payload('light07.metal')
    s = _one(src, HEAD, header + HEAD)
    s = _one(s, SITE, gate('-1' if mode == 'split' else 'L07_CERT(o07, _e57.xyz)', bool(near)))
    if fast_ret:
        # only the town_sun return line; c07 is declared above it in the same scope
        s = _one(s, RET, FAST_RET)
        assert s.count(RET) == 0 and s.count(FAST_RET) == 1
    else:
        assert s.count(RET) == 1
    assert s.count('tracer.intersect(') == src.count('tracer.intersect(')
    assert s.count('[[buffer(') == src.count('[[buffer(')
    return s


def apply(root):
    raw = Path(root)
    if raw.is_symlink():
        raise RuntimeError('C02 root must not be a symlink: %s' % raw)
    r = raw.resolve()
    work = (D / 'work').resolve()
    if work not in r.parents:
        raise RuntimeError('C02 apply only on a disposable clone under D/work: %s' % r)
    a = r / 'graphics/src/apple'
    if a.is_symlink() or not a.is_dir() or a.resolve() != a:
        raise RuntimeError('not a SkyArc source clone (or symlinked): %s' % a)
    folder = a / 'solar219'
    if folder.is_symlink():
        raise RuntimeError('C02 solar219 must not be a symlink')
    data = {name: payload(name) for name in ('light07.rs', 'shadow07.rs', 'admit07.rs', 'light07.metal')}
    out = []
    for name in data:
        dst = folder / name
        if dst.exists() or dst.is_symlink():
            raise RuntimeError('C02 already applied: %s' % dst)
        out.append(dst)
    folder.mkdir(exist_ok=True)
    if folder.resolve() != folder or r not in folder.resolve().parents:
        raise RuntimeError('C02 target escapes root: %s' % folder)
    for dst in out:
        dst.write_text(data[dst.name])
    return out
