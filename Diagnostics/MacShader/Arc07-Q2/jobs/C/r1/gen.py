#!/usr/bin/env python3
"""C r1. Replays daylight.metal / clear_dusk.metal and the HLP alternate from the frozen F. Reads F only, writes next to this file.
transform(src, lib) edits three function bodies; no ray query, argument, bound, order or derivative is touched.
  sky   facade_glass    window_sky and the sun lobe are evaluated only if their blend weight is not exactly 0
  wall  building_light  sky behind a reflected wall: horizon() when sky_from reduces to it, or when its weight is exactly 0
  land  terrainReturn   mountain albedo is evaluated only if the sea or the inner-city paving does not replace it entirely
"""
import difflib, hashlib, json, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
F = Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/work/lab5-fc/graphics/src/apple/bench219/F')
PIN = {'daylight': 'd9148967f64ce605b3cbac2dcfeda91934b2ad2a6ac4b8209141c321d0a47378',
       'clear_dusk': '01fbce1ec3ab591e1ca28dbb06c6e46411f6638687c8a4c2bae5d0ae5bff2fdc'}
sha = lambda s: hashlib.sha256(s.encode()).hexdigest()


def body(src, head, edits):
    if src.count(head) != 1: raise ValueError(head)
    a = src.index(head); b = src.index('\n}\n', a); t = src[a:b]
    for old, new in edits:
        if t.count(old) != 1: raise ValueError((head, old, t.count(old)))
        t = t.replace(old, new)
    return src[:a] + t + src[b:]


BLEND = '    float blend_1 = metal::smoothstep(-0.04, 0.06, ray_9.y);\n'
SKY = ('metal::float3 facade_glass(\n', [
    (BLEND, ''),
    ('    metal::float3 _e28 = window_sky(p_41, ray_9, exposure_2, g, noise_tex, repeat_samp, twilight_map);\n    environment = _e28;\n',
     BLEND + '''    // The sky enters only through mix(ground, sky, blend_1) when the ray points down; the ridge path keeps it.
    bool q2c_ridge = (g.optics.x >= 0.0) && ((g.optics.x < 0.5) || (g.origin.w > 0.5));
    if ((q2c_ridge || !(ray_9.y < 0.0)) || (blend_1 != 0.0)) {
        environment = window_sky(p_41, ray_9, exposure_2, g, noise_tex, repeat_samp, twilight_map);
    }
'''),
    ('    float gloss_1 = _e18 ? 0.0 : metal::pow(_e183, 1650.0 / (1.0 + (metal::min(fp_5, 3.0) * 2.0)));\n',
     '''    float gloss_1 = 0.0;
    if (!(_e18) && (blend_1 != 0.0)) {
        gloss_1 = metal::pow(_e183, 1650.0 / (1.0 + (metal::min(fp_5, 3.0) * 2.0)));
    }
''')])
WALL = ('metal::float3 building_light(\n', [
    ('        metal::float3 _e124 = sky_from(q_14, metal::reflect(ray_5, hit_2.face), g, noise_tex, repeat_samp, twilight_map);\n',
     '''        // Below the horizon and away from the sun, day and clear dusk sky_from() is horizon() + 0.
        metal::float3 q2c_ray = metal::reflect(ray_5, hit_2.face);
        metal::float3 _e124 = horizon(g);
        if ((filtered != 0.0) && !((q2c_ray.y <= 0.0) && (metal::dot(q2c_ray, g.sun.xyz) <= 0.0))) {
            _e124 = sky_from(q_14, q2c_ray, g, noise_tex, repeat_samp, twilight_map);
        }
''')])
URBAN = '    float urban = 1.0 - metal::smoothstep(0.71, 1.22, metal::length((h_4.xz - metal::float2(2160.0, -2430.0)) / metal::float2(1730.0, 3370.0)));\n'
LAND = ('Bounce terrainReturn(\n', [
    (URBAN, ''),
    ('    metal::float2 step = metal::float2(16.0, 0.0);\n',
     URBAN + '''    // Below 0.2 m the sea colour replaces shade. Where urban is exactly 1 the paving does.
    bool q2c_paved = ((_e7 > 0.2) && (_e7 < 90.0)) && (urban == 1.0);
    if (!(_e7 < 0.2)) {
    metal::float2 step = metal::float2(16.0, 0.0);
'''),
    ('    float rock_1 = metal::smoothstep(0.1, 0.58, 1.0 - n_30.y);\n', ''),
])


def land(src):
    """Same statements as F, moved into the two guards. shade stays 0 where it is replaced, so mix(0, paving, 1) = paving."""
    head, edits = LAND; src = body(src, head, edits)
    a = src.index(head); b = src.index('\n}\n', a); t = src[a:b]
    i = t.index('    float _e41 = noise('); j = t.index('    metal::float4 _e67 = g.sun;')      # albedo
    k = t.index('    metal::float3 _e120 = sunColor(g);'); m = t.index('    if (_e7 < 0.2) {')  # shade
    if not i < j < k < m: raise ValueError('land order')
    t = (t[:i] + t[j:k] + '    if (!(q2c_paved)) {\n    float rock_1 = metal::smoothstep(0.1, 0.58, 1.0 - n_30.y);\n'
         + t[i:j] + t[k:m] + '    }\n    }\n' + t[m:])
    return src[:a] + t + src[b:]


STEPS = {'sky': lambda s: body(s, *SKY), 'wall': lambda s: body(s, *WALL), 'land': land}
HLP = ('metal::float3 facade_glass(\n', [('    metal::float3 _e166 = city_reflection(',
       '    metal::float3 _e166 = _e165;\n    if (!metal::simd_is_helper_thread()) _e166 = city_reflection(')])


def frozen(lib):
    s = (F / f'{lib}.metal').read_text()
    if sha(s) != PIN[lib]: raise ValueError('not frozen F')
    return s


def transform(src, lib, steps=('sky', 'wall', 'land')):
    if lib not in PIN or sha(src) != PIN[lib]: raise ValueError(f'{lib!r} is not frozen F')
    for k in steps: src = STEPS[k](src)
    return src


if __name__ == '__main__':
    out = {}
    for lib in PIN:
        f = frozen(lib)
        for d, s in ((HERE, transform(f, lib)), (HERE / 'hlp', body(f, *HLP))):
            d.mkdir(exist_ok=True); (d / f'{lib}.metal').write_text(s)
            (d / f'{lib}.diff').write_text(''.join(difflib.unified_diff(f.splitlines(1), s.splitlines(1), f'F/{lib}.metal', f'{d.name}/{lib}.metal')))
            out[str((d / f'{lib}.metal').relative_to(HERE))] = sha(s)
    (HERE / 'variant.json').write_text('{"entry":"facade_fs","fc":null,"route":"all"}\n')
    (HERE / 'hlp/variant.json').write_text('{"entry":"facade_fs","fc":null,"route":"all"}\n')
    for k, v in out.items(): print(v, k)
