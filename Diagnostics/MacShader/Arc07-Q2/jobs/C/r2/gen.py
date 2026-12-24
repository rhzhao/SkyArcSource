#!/usr/bin/env python3
"""C r2 generator. Text only: reads frozen F, writes next to this file. `gen.py` writes, `gen.py --check` compares.

Every arm is F plus a set of steps. A null arm has the same branches, but its limits can never be met, so nothing is skipped.
  sky   facade_glass    no window_sky() if the ray points down so far that its weight is exactly 0
  trim  facade_glass    no sun gloss if its sun or sky factor is exactly 0; no pane joints if their weight is exactly 0
  wall  building_light  each sky term behind a reflected wall is evaluated only if its own factor is not 0
  sea   terrainReturn   no mountain shading if the sea colour replaces it
  pave  sea +           no mountain albedo if urban paving has weight 1. Not bit exact (up to 1 ULP), never in the main arm
  lobe  wall +          leave out sun lobes too small to change the rounded sum. Never in the main arm
  help  facade_glass    helper threads return at once. Single variable, never combined with the others
No step touches a ray, its order, bounds, bias, tie rule, a derivative or a texture level.
"""
import difflib, hashlib, json, re, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
F = Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/work/lab5-fc/graphics/src/apple/bench219/F')
PIN = {'daylight': 'd9148967f64ce605b3cbac2dcfeda91934b2ad2a6ac4b8209141c321d0a47378',
       'clear_dusk': '01fbce1ec3ab591e1ca28dbb06c6e46411f6638687c8a4c2bae5d0ae5bff2fdc'}
sha = lambda s: hashlib.sha256(s.encode()).hexdigest()
MAIN = ('sky', 'trim', 'wall', 'sea')
ARMS = {'': MAIN, 'sky': ('sky',), 'trim': ('trim',), 'wall': ('wall',), 'sea': ('sea',),
        'pave': MAIN + ('pave',), 'lobe': MAIN + ('lobe',), 'help': ('help',)}
NEEDS = {'pave': 'sea', 'lobe': 'wall'}
# limit: (candidate, null). In a null arm each test is decided the way that evaluates everything.
LIMIT = {'SKY': ('-0.04', '-2.0'), 'GLOSS': ('0.0', '-2.0'), 'JOINT': ('0.57', '1.0e30'), 'GLAZE': ('0.0', '-2.0'),
         'DOME': ('0.0', '-2.0'), 'SUN': ('0.0', '-2.0'), 'SEA': ('0.19', '-1000000.0'), 'PAVE': ('1.0', '3.0'),
         'L3': ('0.8', '-2.0'), 'L4': ('0.96', '-2.0'), 'HELP': ('-2.0', '1.0e30')}


def frozen(lib):
    s = (F / f'{lib}.metal').read_text()
    if sha(s) != PIN[lib]: raise ValueError(f'{lib}: not frozen F')
    return s


def span(s, head):
    if s.count(head) != 1: raise ValueError((head, s.count(head)))
    a = s.index(head); return a, s.index('\n}\n', a) + 3


def cut(t, a, b):
    """Text from anchor a up to anchor b, both unique."""
    if t.count(a) != 1 or t.count(b) != 1 or t.index(a) >= t.index(b): raise ValueError((a, b))
    return t[t.index(a):t.index(b)]


def edit(s, head, pairs):
    a, b = span(s, head); t = s[a:b]
    for old, new in pairs:
        if t.count(old) != 1: raise ValueError((head, old, t.count(old)))
        t = t.replace(old, new)
    return s[:a] + t + s[b:]


def periods(s):
    """The period guard: this file is only for libraries where F itself has fixed these three to false."""
    for name in ('period_has', 'at_night', 'no_direct_sun'):
        a, b = span(s, f'bool {name}(\n')
        if s[a:b].split('{\n', 1)[1] != '    return false;\n}\n': raise ValueError(f'{name} is live: wrong period')


GLASS, WALL, LAND = 'metal::float3 facade_glass(\n', 'metal::float3 building_light(\n', 'Bounce terrainReturn(\n'


def sky(s):
    call = '    metal::float3 _e28 = window_sky(p_41, ray_9, exposure_2, g, noise_tex, repeat_samp, twilight_map);\n    environment = _e28;\n'
    return edit(s, GLASS, [(call, '''    // At or below -0.04 the sky only enters as mix(ground, sky, 0). The ridge path always needs it.
    bool q2c_ridge = (g.optics.x >= 0.0) && ((g.optics.x < 0.5) || (g.origin.w > 0.5));
    if (q2c_ridge || !(ray_9.y <= @SKY@)) {
''' + call.replace('    ', '        ') + '    }\n')])


def trim(s):
    p = 'metal::pow(_e183, 1650.0 / (1.0 + (metal::min(fp_5, 3.0) * 2.0)))'
    return edit(s, GLASS, [
        (f'    float gloss_1 = _e18 ? 0.0 : {p};\n', f'''    // The product below also holds light, dot(n, sun) and blend_1. exposure_2 is 0 without direct sun.
    float gloss_1 = 0.0;
    if (!(exposure_2 <= @GLOSS@) && !(ray_9.y <= @SKY@)) {{
        gloss_1 = {p};
    }}
'''),
        ('    metal::float2 cells = ', '''    // From 0.56 m per pixel on, F fades the joints out completely.
    if (fp_5 >= @JOINT@) {
        return glass_2;
    }
    metal::float2 cells = ''')])


def wall(s, lobe=False):
    a, b = span(s, 'metal::float3 sky_from(\n'); t = s[a:b]
    sig = t[:t.index('{\n') + 2].replace('sky_from(', 'q2c_back_sky(')
    dome = cut(t, '    float _e35 = ', '    bool _e56 = ') + cut(t, '    metal::float3 zenith_1 = ', '    metal::float3 _e153 = ') \
        + cut(t, '    c_13 = metal::mix(_e153, zenith_1', '    metal::float3 _e164 = ')
    disc = cut(t, '    metal::float3 _e164 = ', '    metal::float3 _e187 = ')
    four = '((((0.166 * metal::pow(_e20, 4.0)) + (0.454 * metal::pow(_e20, 23.0))) + (0.81 * metal::pow(_e20, 162.0))) + (1.02 * metal::pow(_e20, 920.0)))'
    if disc.count(four) != 1: raise ValueError('sun lobes')
    y3, sun = '    float y_3 = metal::max(rd_6.y, 0.0);\n', '    float _e20 = sat(metal::dot(rd_6, _e17.xyz));\n'
    if t.count(y3) != 1 or t.count(sun) != 1: raise ValueError('sky_from head')
    if lobe:
        two = '((0.166 * metal::pow(_e20, 4.0)) + (0.454 * metal::pow(_e20, 23.0)))'; three = f'({two} + (0.81 * metal::pow(_e20, 162.0)))'
        disc = f'''    float q2c_lobes;
    if (_e20 > @L4@) {{
        q2c_lobes = {four};
    }} else {{
        if (_e20 > @L3@) {{
            q2c_lobes = {three};
        }} else {{
            q2c_lobes = {two};
        }}
    }}
''' + disc.replace(four, 'q2c_lobes')
    dent = lambda x: ''.join('    ' + l for l in x.splitlines(1))
    new = sig + '''    // sky_from() of day and clear dusk. A term whose own factor is exactly 0 is left out. Any other period uses sky_from().
    if ((at_night(g) || sunset(g)) || afterglow(g)) {
        return sky_from(world, rd_6, g, noise_tex, repeat_samp, twilight_map);
    }
    metal::float3 _e153 = horizon(g);
    metal::float3 c_13 = _e153;
    if (!(rd_6.y <= @DOME@)) {
''' + dent(y3 + dome) + '''    }
    metal::float4 _e17 = g.sun;
    float q2c_sun = metal::dot(rd_6, _e17.xyz);
    if (!(q2c_sun <= @SUN@)) {
        float _e20 = sat(q2c_sun);
''' + dent(disc) + '    }\n    return c_13;\n}\n\n'
    a = s.index(WALL); s = s[:a] + new + s[a:]
    call = '        metal::float3 _e124 = sky_from(q_14, metal::reflect(ray_5, hit_2.face), g, noise_tex, repeat_samp, twilight_map);\n'
    return edit(s, WALL, [(call, '''        metal::float3 _e124 = horizon(g);
        if (!(filtered <= @GLAZE@)) {
            _e124 = q2c_back_sky(q_14, metal::reflect(ray_5, hit_2.face), g, noise_tex, repeat_samp, twilight_map);
        }
''')])


def sea(s, pave=False):
    a, b = span(s, LAND); t = s[a:b]
    urban = cut(t, '    float urban = ', '    if (((_e7 > 0.2) && (_e7 < 90.0)) && (urban > 0.0)) {')
    land = cut(t, '    metal::float2 step = ', '    if (_e7 < 0.2) {')
    body = land
    if pave:
        rock = cut(land, '    float rock_1 = ', '    metal::float4 _e67 = '); shade = land[land.index('    metal::float3 _e120 = '):]
        body = land.replace(rock, '').replace(shade, '''    // Where urban is 1 the paving below replaces shade: F rounds a + (b - a), this gives b.
    if (!(((_e7 > 0.2) && (_e7 < 90.0)) && (urban >= @PAVE@))) {
''' + rock + shade + '    }\n')
    new = ('''    // The sea colour below replaces shade under 0.2 m. The 0.01 m in between is still evaluated.
    float urban = 0.0;
    if (!(_e7 < @SEA@)) {
''' + urban.replace('    float urban = ', '    urban = ') + body + '    }\n')
    t = t.replace(urban, '').replace(land, new)
    return s[:a] + t + s[b:]


def help_(s):
    return edit(s, GLASS, [('    metal::float4 _e8 = g.origin;\n', '''    // All derivatives are taken in f1_landscape before this call, and a helper thread writes no colour.
    if (metal::simd_is_helper_thread() && (fp_5 > @HELP@)) {
        return metal::float3(0.0);
    }
    metal::float4 _e8 = g.origin;
''')])


def transform(src, lib, steps=MAIN, null=False, limit=None):
    """limit overrides single limits, for the negative controls only."""
    if lib not in PIN or sha(src) != PIN[lib]: raise ValueError(f'{lib!r} is not frozen F')
    if len(set(steps)) != len(steps) or not steps: raise ValueError(steps)
    for k in steps:
        if k in NEEDS and NEEDS[k] not in steps: raise ValueError(f'{k} needs {NEEDS[k]}')
    if 'help' in steps and len(steps) > 1: raise ValueError('help is a single variable')
    periods(src); s = src
    for k in steps:
        if k in NEEDS: continue
        s = {'sky': sky, 'trim': trim, 'help': help_, 'wall': lambda x: wall(x, 'lobe' in steps), 'sea': lambda x: sea(x, 'pave' in steps)}[k](s)
    for k, v in LIMIT.items(): s = s.replace(f'@{k}@', (limit or {}).get(k, v[null]))
    if '@' in s: raise ValueError('limit left open')
    audit(src, s, lib, steps); return s


def functions(s):
    """Top level definitions by name (naga names are unique); a second one raises."""
    out = {}
    for m in re.finditer(r'(?m)^(?:__attribute__\(\(noinline\)\) |inline |vertex |fragment |kernel )?[\w:]+ (\w+)\(\n?[^{;]*\{', s):
        if m[1] in out: raise ValueError(m[1])
        out[m[1]] = s[m.start():s.index('\n}\n', m.start()) + 3]
    return out


TOUCH = {'sky': 'facade_glass', 'trim': 'facade_glass', 'help': 'facade_glass', 'wall': 'building_light', 'lobe': 'building_light', 'sea': 'terrainReturn', 'pave': 'terrainReturn'}
KEEP = ('tracer.intersect(', 'opaque.intersect(', 'intersection_query<triangle_data>', 'accept_any_intersection(true)', 'min_distance', 'max_distance',
        'metal::dfdx(', 'metal::dfdy(', 'metal::fwidth(', '.sample(', '.sample_compare(', '.read(', 'metal::level(', 'city_reflection(', 'scene_ray(', 'reliefHit(', 'city_ray(')


def audit(f, s, lib, steps):
    """Source facts the host relies on, checked on every generated text."""
    a, b = functions(f), functions(s)
    if set(b) - set(a) != ({'q2c_back_sky'} if 'wall' in steps else set()) or set(a) - set(b): raise ValueError('function set')
    if {k for k in a if a[k] != b[k]} != {TOUCH[k] for k in steps}: raise ValueError('changed functions')
    for k in KEEP:
        if f.count(k) != s.count(k): raise ValueError((k, f.count(k), s.count(k)))
    for k in ('g.sun.w', 'g.climate.x', 'g.atmosphere.x'):
        if (k in s) != (lib == 'daylight'): raise ValueError(('period', k))


def outputs():
    """Relative path -> text for everything this file owns."""
    out, pins = {}, {}
    for lib in PIN:
        f = frozen(lib)
        for arm, steps in ARMS.items():
            for null in (False, True):
                d = '/'.join(x for x in ('control' if null else ('split' if arm else ''), arm) if x)
                p = f'{d}/{lib}' if d else lib; s = transform(f, lib, steps, null)
                out[p + '.metal'] = s; pins[p + '.metal'] = sha(s)
                out[p + '.diff'] = ''.join(difflib.unified_diff(f.splitlines(1), s.splitlines(1), f'F/{lib}.metal', p + '.metal'))
                out[(d + '/' if d else '') + 'variant.json'] = '{"entry":"facade_fs","fc":null,"route":"all"}\n'
    out['pins.json'] = json.dumps(pins, indent=1) + '\n'; return out


if __name__ == '__main__':
    out = outputs()
    if sys.argv[1:] == ['--check']:
        bad = [p for p, s in out.items() if not (HERE / p).is_file() or (HERE / p).read_text() != s]
        print('FAIL ' + ' '.join(bad) if bad else f'PASS {len(out)} files replay'); sys.exit(bool(bad))
    if sys.argv[1:]: raise SystemExit(__doc__)
    for p, s in out.items(): (HERE / p).parent.mkdir(parents=True, exist_ok=True); (HERE / p).write_text(s)
    print(len(out), 'files'); print(out['pins.json'])
