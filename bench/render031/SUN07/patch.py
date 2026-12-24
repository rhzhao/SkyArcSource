#!/usr/bin/env python3
"""SUN07 · Metal217 sun-city query (town_sun) diagnostics plus one exact candidate.

Only the five hardware-RT libraries of D/proof/AA are rewritten. apple.metal and
post.metal are copied byte for byte. Every mode is generated independently from
the pristine source; none of them stacks on another.

    transform(source, mode) -> str      pure; refuses unknown input, drift, re-use
    build(mode, out=None) -> Path       7 libraries + diagnostic.json in a new dir
    apply(root, mode) -> dict           in-place on an independent copy of the 7 files
    revert_lim(text) -> str             exact inverse of mode "lim"

Modes (see report.md for the decode table and acceptance rules):
    base          identity, for A/A with the same loader
    split_direct  town_sun removed from the direct-sun beam of ground_radiance only
    split_bounce  ... from the ground-bounce fill only
    split_sky     ... from sky visibility (skyVis, dusk loss, penumbra fill, facade side tint)
    split_all     ... from all three; every other consumer keeps the shadow
    off           town_sun returns 1 at all six call sites (reference only, changes image)
    probe         per-pixel BGRA codes: call stage, shadow, residual, LIM audit
    probe_inv     complementary codes for the same pose
    lim           candidate: the closest re-query after a far any-hit is bounded by
                  that any-hit distance instead of 1150 m (exact, see report)
"""
import hashlib, json, os, re, sys
from pathlib import Path

AA = Path('/Volumes/SkyArcStorage/Diagnostics/Metal217/proof/AA')
JOB = Path('/Volumes/SkyArcStorage/Diagnostics/Metal217/jobs/SUN07')
RT = {
    'clear_dusk.metal': 'ddbc937ce4bf473ee8b5971ea0df4bdcb5b11adc4db4e1cc13719227d1892877',
    'daylight.metal': '390d1659a8f578c7ccb524aaf35a5ff3ec726028457f7ba1777967c6130d124d',
    'hardware.metal': '20a0a8c643175b3644bca7d691c5c75bcd8a0a041e8ea80da849f91fe2e7f6d9',
    'night.metal': '231dfbd80d4627b0b204a730088411a581a7ce90c60ddecf2734d841c0dd6ce6',
    'nocturnal.metal': '89ba634a6c14d253b61ef9b0f741c11b5828fc7e208fcf968ce16961d1956896',
}
PASS = {
    'apple.metal': '37769e22b637b0afe00be6566babfbceb13417b427143fa99725c21021a989dd',
    'post.metal': '799513c3f15bac4a84bc4945ab5ab2f2aa2b573e6ee055007841c4dfada2e1e9',
}
TAG = 'SUN07'
PROBE_NOINLINE = True
MODES = ('base', 'split_direct', 'split_bounce', 'split_sky', 'split_all',
         'off', 'probe', 'probe_inv', 'lim')
# Fragment entry points that call town_sun outside landscape -> source code in the probe.
OTHER = (('tree', 4, 3), ('air', 5, 3), ('sea', 6, 3), ('traffic', 7, 1), ('skin', 8, 3))
PROTECTED = [Path('/Volumes/SkyArcStorage/Diagnostics/Metal217') / p for p in ('frozen', 'lab', 'template', 'proof', 'bin', 'nora')] + [
    Path('/Volumes/SkyArcStorage/Diagnostics/Sprint217'), Path('/Volumes/SkyArcStorage/Deliveries')]


class Drift(ValueError):
    """Anchor missing, duplicated or source not one of the five AA libraries."""


def sha(text):
    return hashlib.sha256(text.encode() if isinstance(text, str) else text).hexdigest()


def once(s, a, b):
    if s.count(a) != 1:
        raise Drift(f'anchor count {s.count(a)} for {a[:90]!r}')
    return s.replace(a, b)


def span(s, head):
    if s.count(head) != 1:
        raise Drift(f'function head count {s.count(head)}: {head}')
    i = s.index(head)
    j = s.index('\n}\n', i) + 3
    body = s[i:j]
    if body.count('{') != body.count('}'):
        raise Drift(f'unbalanced span {head}')
    return i, j


def args(text):
    out, depth, cur = [], 0, ''
    for ch in text:
        if ch in '([{':
            depth += 1
        elif ch in ')]}':
            depth -= 1
        if ch == ',' and depth == 0:
            out.append(cur.strip()); cur = ''
        else:
            cur += ch
    out.append(cur.strip())
    return out


def params(sig):
    """Parameter declarations and names from 'name(\n  a,\n  b\n) {'."""
    inner = sig[sig.index('(\n') + 2:sig.rindex('\n) {')]
    decl = [line.strip().rstrip(',') for line in inner.split('\n')]
    return decl, [d.split()[-1] for d in decl]


def ident(source):
    h = sha(source)
    for name, ref in RT.items():
        if h == ref:
            return name
    if TAG in source:
        raise Drift('source already carries SUN07 edits (repeat application)')
    raise Drift(f'source sha {h[:16]} is not one of the five AA RT libraries')


# ---------------------------------------------------------------- split modes
SPLIT = {'split_direct': (1, 0, 0), 'split_bounce': (0, 1, 0), 'split_sky': (0, 0, 1), 'split_all': (1, 1, 1)}


def split_ground(fn, direct, bounce, sky):
    fn = once(fn, 'metal::float3 ground_radiance(', 'metal::float3 sun07_ground_radiance(')
    fn = once(fn, '    float sunlit,\n', '    float sunlit,\n    float sunlit_free,\n')
    if fn.count('visibility_2') != 6:
        raise Drift('ground_radiance visibility_2 uses changed')
    pick = lambda on: 'sun07_free' if on else 'visibility_2'
    fn = once(fn, '    float visibility_2 = _e9 ? 0.0 : sunlit;\n',
              '    float visibility_2 = _e9 ? 0.0 : sunlit;\n'
              f'    // {TAG} split: selected consumers see the shadow without town_sun.\n'
              '    float sun07_free = _e9 ? 0.0 : sunlit_free;\n'
              f'    float sun07_direct = {pick(direct)};\n'
              f'    float sun07_bounce = {pick(bounce)};\n'
              f'    float sun07_sky = {pick(sky)};\n')
    fn = once(fn, 'float _e107 = sat(visibility_2);', 'float _e107 = sat(sun07_bounce);')
    fn = once(fn, '(incidence * visibility_2) * jet', '(incidence * sun07_sky) * jet')
    fn = once(fn, 'float beam = incidence * visibility_2;', 'float beam = incidence * sun07_direct;')
    fn = once(fn, 'float skyVis = visibility_2 * (jet + penumbra);', 'float skyVis = sun07_sky * (jet + penumbra);')
    fn = once(fn, '* penumbra) * visibility_2));', '* penumbra) * sun07_sky));')
    return fn


def split_landscape(fn):
    fn = once(fn, '    float vis_3 = 0.0;\n', f'    float vis_3 = 0.0;\n    float sun07_town = 1.0; // {TAG}\n')
    hits = list(re.finditer(r'^( +)float (_e\d+) = town_sun\((.*)\);$', fn, re.M))
    if len(hits) != 1:
        raise Drift('landscape town_sun call')
    m = hits[0]
    fn = fn[:m.end()] + f' sun07_town = {m.group(2)}; // {TAG}' + fn[m.end():]

    def ground(m):
        a = args(m.group(1))
        if len(a) != 11:
            raise Drift('ground_radiance arity')
        return 'sun07_ground_radiance(' + ', '.join(a[:5] + [f'({a[4]}) / sun07_town'] + a[5:]) + ');'

    def land(m):
        a = args(m.group(1))
        if len(a) != 9:
            raise Drift('land_radiance arity')
        return 'sun07_ground_radiance(' + ', '.join(a[:5] + [f'({a[4]}) / sun07_town'] + a[5:7] + ['1.0', '1.0'] + a[7:]) + ');'

    fn, n = re.subn(r'(?<![\w])ground_radiance\(([^;]*)\);', ground, fn)
    if n != 2:
        raise Drift(f'landscape ground_radiance calls {n}')
    fn, n = re.subn(r'(?<![\w])land_radiance\(([^;]*)\);', land, fn)
    if n != 3:
        raise Drift(f'landscape land_radiance calls {n}')
    return fn


# ---------------------------------------------------------------- probe modes
SHADOW_BRANCH = '''    if (shadow) {
        metal::float2 _e16 = nativeAny(p_17, ray_3, limit_2, 0.58, nativeScene);
        if (_e16.y < 0.0) {
            return miss;
        }
        if (_e16.x <= (0.84 * limit_2)) {
            return CityHit {_e16.x, {}, metal::float3(0.0), metal::float4(0.0)};
        }
        metal::float2 _e31 = nativeHit(p_17, ray_3, limit_2, 0.58, nativeScene);
        return CityHit {_e31.x, {}, metal::float3(0.0), metal::float4(0.0)};
    }
'''
CITY_HEAD = '''    CityHit miss = CityHit {limit_2, {}, metal::float3(0.0), metal::float4(0.0)};
    float _e12 = g.optics.x;
    if (_e12 < 0.5) {
        return miss;
    }
'''
LIM_OLD = '        metal::float2 _e31 = nativeHit(p_17, ray_3, limit_2, 0.58, nativeScene);\n'
LIM_NEW = (f'        // {TAG} lim: a hit exists at _e16.x, so the closest hit lies in [0.58, _e16.x].\n'
           '        metal::float2 _e31 = nativeHit(p_17, ray_3, _e16.x, 0.58, nativeScene);\n')

PROBE_HELPERS = '''// SUN07 probe. Bits: 1 town_sun entered, 2 nativeAny issued, 4 any hit,
// 8 closest re-query issued, 16 town factor < 1, 128 LIM bound gives a different distance.
CityHit sun07_city_shadow(
    metal::float3 p_17,
    metal::float3 ray_3,
    float limit_2,
    constant Globals& g,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    thread uint& sun07_info
) {
    CityHit miss = CityHit {limit_2, {}, metal::float3(0.0), metal::float4(0.0)};
    float _e12 = g.optics.x;
    if (_e12 < 0.5) {
        return miss;
    }
    sun07_info |= 2u;
    metal::float2 _e16 = nativeAny(p_17, ray_3, limit_2, 0.58, nativeScene);
    if (_e16.y < 0.0) {
        return miss;
    }
    sun07_info |= 4u;
    if (_e16.x <= (0.84 * limit_2)) {
        return CityHit {_e16.x, {}, metal::float3(0.0), metal::float4(0.0)};
    }
    sun07_info |= 8u;
    metal::float2 _e31 = nativeHit(p_17, ray_3, limit_2, 0.58, nativeScene);
    metal::float2 sun07_lim = nativeHit(p_17, ray_3, _e16.x, 0.58, nativeScene);
    if (!(sun07_lim.x == _e31.x)) {
        sun07_info |= 128u;
    }
    return CityHit {_e31.x, {}, metal::float3(0.0), metal::float4(0.0)};
}

TOWN_PROBE

metal::float4 sun07_code(uint src, uint stage, uint extra) {
    metal::float3 c = (metal::float3(float(src), float(stage), float(extra)) * 14.0f + 22.5f) / 255.0f;
    INVERT
    return metal::float4(metal::pow((c + 0.055f) / 1.055f, metal::float3(2.4f)), 1.0f);
}

metal::uint3 sun07_byte(metal::float3 c) {
    metal::float3 x = metal::clamp(c, metal::float3(0.0f), metal::float3(1.0f));
    metal::float3 s = metal::select(1.055f * metal::pow(x, metal::float3(1.0f / 2.4f)) - 0.055f, x * 12.92f, x <= metal::float3(0.0031308f));
    return metal::uint3(metal::rint(s * 255.0f));
}

uint sun07_extra(uint info) {
    return ((info >> 4u) & 1u) | (((info >> 7u) & 1u) << 3u);
}

'''


def town_probe(fn):
    fn = once(fn, 'float town_sun(', 'float sun07_town_probe(')
    fn = once(fn, '    constant _mslBufferSizes& _buffer_sizes\n) {\n',
              '    constant _mslBufferSizes& _buffer_sizes,\n    thread uint& sun07_info\n) {\n    sun07_info |= 1u;\n')
    fn = once(fn, ', true, g, nativeScene, surfaceColors, _buffer_sizes);', ', g, nativeScene, sun07_info);')
    fn = once(fn, '= city_query(', '= sun07_city_shadow(')
    lines = fn.split('\n')
    k = max(i for i, l in enumerate(lines) if l.startswith('    return '))
    if '_e60.d' not in lines[k] or not lines[k].endswith(';'):
        raise Drift('town_sun final return')
    expr = lines[k][len('    return '):-1]
    lines[k:k + 1] = [f'    float sun07_v = {expr};', '    if (sun07_v < 1.0) {', '        sun07_info |= 16u;', '    }', '    return sun07_v;']
    return '\n'.join(lines)


def probe_landscape(fn):
    # One compiled body for both calls, so the counterfactual differs only by the town branch.
    # If the Metal compiler rejects derivatives in a non-inlined helper, set PROBE_NOINLINE = False
    # and rely on the decoder's "residual without shadow" control to size contraction noise.
    head = '__attribute__((noinline)) metal::float4 sun07_landscape_core(' if PROBE_NOINLINE else 'metal::float4 sun07_landscape_core('
    core = once(fn, 'metal::float4 landscape(', head)
    core = once(core, '    constant _mslBufferSizes& _buffer_sizes\n) {\n',
                '    constant _mslBufferSizes& _buffer_sizes,\n    bool sun07_free,\n    thread uint& sun07_info\n) {\n')
    hits = list(re.finditer(r'^( +)float (_e\d+) = town_sun\((.*)\);$', core, re.M))
    if len(hits) != 1:
        raise Drift('landscape town_sun call')
    m = hits[0]
    core = core[:m.start()] + f'{m.group(1)}float {m.group(2)} = sun07_free ? 1.0 : sun07_town_probe({m.group(3)}, sun07_info);' + core[m.end():]
    sig = fn[:fn.index('\n) {\n') + 5]
    decl, names = params(sig)
    if names[0] != 's_22' or decl[0] != 'Surface s_22' or names[-1] != '_buffer_sizes':
        raise Drift('landscape signature')
    call = ', '.join(names)
    wrap = (sig + '\n'
            '    uint sun07_info = 0u;\n'
            '    uint sun07_spare = 0u;\n'
            f'    metal::float4 sun07_real = sun07_landscape_core({call}, false, sun07_info);\n'
            f'    metal::float4 sun07_cf = sun07_landscape_core({call}, true, sun07_spare);\n'
            '    uint sun07_src = (s_22.part == 0.0) ? 1u : (architectural_surface(s_22.part) ? 2u : 3u);\n'
            '    uint sun07_x = sun07_extra(sun07_info);\n'
            '    if (metal::any(sun07_real.xyz != sun07_cf.xyz)) {\n'
            '        sun07_x |= 2u;\n'
            '    }\n'
            '    if (metal::any(sun07_byte(sun07_real.xyz) != sun07_byte(sun07_cf.xyz))) {\n'
            '        sun07_x |= 4u;\n'
            '    }\n'
            '    return sun07_code(sun07_src, sun07_info & 15u, sun07_x);\n'
            '}\n')
    return core + '\n' + wrap


def probe_fragment(fn, name, code, returns):
    fn = once(fn, '\n) {\n', '\n) {\n    uint sun07_info = 0u;\n')
    calls = [l for l in fn.split('\n') if 'town_sun(' in l]
    if len(calls) != 1 or not calls[0].endswith(', _buffer_sizes);'):
        raise Drift(f'{name}_fs town_sun call')
    new = calls[0].replace('town_sun(', 'sun07_town_probe(')[:-len(', _buffer_sizes);')] + ', _buffer_sizes, sun07_info);'
    fn = once(fn, calls[0], new)
    pat = re.compile(rf'^(\s*)return {name}_fsOutput \{{ (.+) \}};$', re.M)
    fn, n = pat.subn(lambda m: f'{m.group(1)}return {name}_fsOutput {{ sun07_code({code}u, sun07_info & 15u, sun07_extra(sun07_info)) }};', fn)
    if n != returns:
        raise Drift(f'{name}_fs returns {n} != {returns}')
    return fn


# ---------------------------------------------------------------- entry points
def replace_span(s, head, edit):
    i, j = span(s, head)
    return s[:i] + edit(s[i:j]) + s[j:]


def transform(source, mode):
    """Return the patched MSL for one of the five AA RT libraries."""
    if mode not in MODES:
        raise ValueError(f'unknown mode {mode!r}; one of {MODES}')
    ident(source)
    s = source
    if mode == 'base':
        return s
    if mode == 'lim':
        i, j = span(s, 'CityHit city_query(')
        if SHADOW_BRANCH not in s[i:j]:
            raise Drift('city_query shadow branch')
        return s[:i] + once(s[i:j], LIM_OLD, LIM_NEW) + s[j:]
    if mode == 'off':
        return replace_span(s, 'float town_sun(', lambda f: once(
            f, '    constant _mslBufferSizes& _buffer_sizes\n) {\n',
            f'    constant _mslBufferSizes& _buffer_sizes\n) {{\n    return 1.0; // {TAG} off: reference only, removes every city sun shadow\n'))
    if mode in SPLIT:
        i, j = span(s, 'metal::float3 ground_radiance(')
        orig = s[i:j]
        s = s[:j] + '\n' + split_ground(orig, *SPLIT[mode]) + s[j:]
        return replace_span(s, 'metal::float4 landscape(', split_landscape)
    # probe / probe_inv
    i, j = span(s, 'CityHit city_query(')
    if SHADOW_BRANCH not in s[i:j] or CITY_HEAD not in s[i:j]:
        raise Drift('city_query shadow branch')
    i, j = span(s, 'float town_sun(')
    helpers = PROBE_HELPERS.replace('TOWN_PROBE', town_probe(s[i:j]).rstrip('\n'))
    helpers = helpers.replace('    INVERT\n', '    c = 1.0f - c;\n' if mode == 'probe_inv' else '')
    for name, code, n in OTHER:
        s = replace_span(s, f'fragment {name}_fsOutput {name}_fs(', lambda f: probe_fragment(f, name, code, n))
    i, j = span(s, 'metal::float4 landscape(')
    s = s[:i] + helpers + probe_landscape(s[i:j]) + s[j:]
    if 'town_sun(' in s.replace('float town_sun(', '').replace('float sun07_town_probe(', ''):
        raise Drift('unprobed town_sun call left')
    return s


def revert_lim(text):
    if text.count(LIM_NEW) != 1:
        raise Drift('not a lim library')
    return text.replace(LIM_NEW, LIM_OLD)


def _guard(path):
    p = Path(path).resolve()
    for q in PROTECTED:
        if p == q or q in p.parents:
            raise PermissionError(f'refusing protected root {p}')
    return p


def _sources(root):
    root = Path(root)
    out = {}
    for name, ref in {**RT, **PASS}.items():
        f = root / name
        if f.is_symlink() or not f.is_file():
            raise Drift(f'missing or linked {f}')
        t = f.read_text()
        if sha(t) != ref:
            raise Drift(f'{f} sha {sha(t)[:16]} differs from AA (drift or already patched)')
        out[name] = t
    return out


def generate(mode, src=AA):
    texts = _sources(src)
    return {n: (transform(t, mode) if n in RT else t) for n, t in texts.items()}


def build(mode, out=None):
    """Write a loadable library directory for NORA_SRC. Idempotent on identical content."""
    out = _guard(out or JOB / 'libs' / mode)
    files = generate(mode)
    if out.exists():
        if any(not (out / n).is_file() or (out / n).read_text() != t for n, t in files.items()):
            raise FileExistsError(f'{out} exists with different content')
        return out
    out.mkdir(parents=True)
    for n, t in files.items():
        (out / n).write_text(t)
    (out / 'diagnostic.json').write_text(json.dumps(dict(
        task=TAG, mode=mode, release=False, inputs={**RT, **PASS},
        script=sha(Path(__file__).read_bytes()), outputs={n: sha(t) for n, t in files.items()}), indent=2))
    return out


def apply(root, mode):
    """Patch an independent copy holding the 7 AA libraries in place. Second call raises."""
    root = _guard(root)
    if mode == 'base':
        raise ValueError('base leaves files unchanged; nothing to apply')
    texts = _sources(root)
    done = {}
    for n in RT:
        new = transform(texts[n], mode)
        (root / n).write_text(new)
        done[n] = (sha(texts[n]), sha(new))
    (root / 'SUN07.json').write_text(json.dumps(dict(mode=mode, files=done), indent=2))
    return done


if __name__ == '__main__':
    cmd = sys.argv[1:2] or ['help']
    if cmd == ['list']:
        print('\n'.join(MODES))
    elif cmd == ['check']:
        for m in MODES:
            print(m, {n[:-6]: sha(t)[:12] for n, t in generate(m).items() if n in RT})
    elif cmd == ['build'] and len(sys.argv) in (3, 4):
        print(build(sys.argv[2], sys.argv[3] if len(sys.argv) == 4 else None))
    else:
        print(__doc__)
