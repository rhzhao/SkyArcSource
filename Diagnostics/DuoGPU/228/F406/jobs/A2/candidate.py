"""A2 · glass-only elimination of zero-weight work. Input is frozen F (227/OldTown/R2).

(sun) back-facing glass (tags 32, 37, 59, 63): light only reaches facade_glass, where every
      use is multiplied by sat(n.l) or smoothstep(0, .07, n.l). Skip the town shadow query,
      fbm and cloud visibility. flight_sun / crown_sun (implicit-LOD sample_compare) stay put.
(sky) downward glass reflection: mix(C, environment, blend_1) with blend_1 == 0 is C.
      Skip window_sky only when that branch is certain to run.
Pure function: no I/O, no globals mutated. Anything unexpected raises ValueError.
"""
import hashlib
import re

BASE = {
    'daylight': 'd9148967f64ce605b3cbac2dcfeda91934b2ad2a6ac4b8209141c321d0a47378',
    'clear_dusk': '01fbce1ec3ab591e1ca28dbb06c6e46411f6638687c8a4c2bae5d0ae5bff2fdc',
}
LAND = 'inline metal::float4 f1_landscape('
GLASS = 'metal::float3 facade_glass('


def _need(ok, why):
    if not ok:
        raise ValueError('A2: ' + why)


def _span(src, sig):
    hits = [m.start() for m in re.finditer(r'(?m)^' + re.escape(sig), src)]
    _need(len(hits) == 1, 'function ' + sig)
    end = src.find('\n}\n', hits[0])
    _need(end > 0, 'unterminated ' + sig)
    return hits[0], end + 3


def _swap(body, old, new):
    _need(body.count(old) == 1, 'anchor ' + old.strip().splitlines()[0][:70])
    return body.replace(old, new)


def cut_sun(src):
    a, b = _span(src, LAND)
    f = src[a:b]
    f = _swap(f, '    if (!(_e90)) {\n        float _e128 = flight_sun(',
'''    float a2_tag = metal::rint(s_22.paint.w);
    bool a2_unlit = (s_22.part == 3.5) && ((a2_tag == 32.0) || (a2_tag == 37.0) || (a2_tag == 59.0) || (a2_tag == 63.0)) && (metal::dot(n_27, g.sun.xyz) <= 0.0);
    if (!(_e90)) {
        float _e128 = flight_sun(''')
    f = _swap(f, '            if (_e173 < 0.5) {\n                float _e176 = town_sun(',
                 '            if ((_e173 < 0.5) && !(a2_unlit)) {\n                float _e176 = town_sun(')
    f = _swap(f, '    float _e226 = fbm(p_72.xz * 0.00073, noise_tex, repeat_samp);\n'
                 '    float _e231 = sun_visibility(p_72, g, noise_tex, repeat_samp);\n',
'''    float _e226 = 0.0;
    float _e231 = 0.0;
    if (!(a2_unlit)) {
        _e226 = fbm(p_72.xz * 0.00073, noise_tex, repeat_samp);
        _e231 = sun_visibility(p_72, g, noise_tex, repeat_samp);
    }
''')
    return src[:a] + f + src[b:]


def cut_sky(src):
    a, b = _span(src, GLASS)
    f = src[a:b]
    blend = '    float blend_1 = metal::smoothstep(-0.04, 0.06, ray_9.y);\n'
    f = _swap(f, blend, '')
    f = _swap(f, '    metal::float3 _e28 = window_sky(p_41, ray_9, exposure_2, g, noise_tex, repeat_samp, twilight_map);\n'
                 '    environment = _e28;\n', blend +
'''    bool a2_ridge = (g.optics.x >= 0.0) && ((g.optics.x < 0.5) || (g.origin.w > 0.5));
    if (a2_ridge || !(ray_9.y < 0.0) || (blend_1 != 0.0)) {
        environment = window_sky(p_41, ray_9, exposure_2, g, noise_tex, repeat_samp, twilight_map);
    }
''')
    _need('if ((_e88 >= 0.0) && ((_e94 < 0.5) || (_e100 > 0.5))) {' in f
          and 'environment = metal::mix(metal::float3(0.042, 0.097, 0.105), _e163, blend_1);' in f
          and '(ray_9.y > 0.025)' in f, 'environment data flow')
    return src[:a] + f + src[b:]


def transform(src: str, lib: str) -> str:
    _need(lib in BASE, 'library ' + repr(lib))
    _need(hashlib.sha256(src.encode()).hexdigest() == BASE[lib], 'input is not frozen F')
    return cut_sky(cut_sun(src))
