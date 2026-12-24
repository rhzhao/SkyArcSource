"""A2 rev 2 · zero-weight sky in glass only. Input is frozen F (227/OldTown/R2).

facade_glass ends its non-ridge, downward path with mix(C, environment, blend_1).
When blend_1 == 0 that is C, so window_sky need not be evaluated. Nothing else changes:
every hardware query, its arguments and its order are those of F.
daylight / clear_dusk are transformed; any other library is returned untouched.
"""
import hashlib
import re

BASE = {
    'daylight': 'd9148967f64ce605b3cbac2dcfeda91934b2ad2a6ac4b8209141c321d0a47378',
    'clear_dusk': '01fbce1ec3ab591e1ca28dbb06c6e46411f6638687c8a4c2bae5d0ae5bff2fdc',
}
GLASS = 'metal::float3 facade_glass('
BLEND = '    float blend_1 = metal::smoothstep(-0.04, 0.06, ray_9.y);\n'
SKY = ('    metal::float3 _e28 = window_sky(p_41, ray_9, exposure_2, g, noise_tex, repeat_samp, twilight_map);\n'
       '    environment = _e28;\n')
GATE = BLEND + '''    bool a2_ridge = (g.optics.x >= 0.0) && ((g.optics.x < 0.5) || (g.origin.w > 0.5));
    if (a2_ridge || !(ray_9.y < 0.0) || (blend_1 != 0.0)) {
        environment = window_sky(p_41, ray_9, exposure_2, g, noise_tex, repeat_samp, twilight_map);
    }
'''
FLOW = (
    'if ((_e88 >= 0.0) && ((_e94 < 0.5) || (_e100 > 0.5))) {',
    '        if (ray_9.y < 0.0) {\n            metal::float3 _e163 = environment;\n'
    '            environment = metal::mix(metal::float3(0.042, 0.097, 0.105), _e163, blend_1);\n',
    'if (((_e33 > 0.5) && (ray_9.y > 0.025)) && !(_e40)) {',
)


def _need(ok, why):
    if not ok:
        raise ValueError('A2: ' + why)


def _cut_sky(src):
    starts = [m.start() for m in re.finditer(r'(?m)^' + re.escape(GLASS), src)]
    _need(len(starts) == 1, 'facade_glass count')
    a = starts[0]
    b = src.find('\n}\n', a)
    _need(b > 0, 'facade_glass end')
    f = src[a:b]
    for anchor in (BLEND, SKY) + FLOW:
        _need(f.count(anchor) == 1, 'anchor ' + anchor.strip()[:60])
    return src[:a] + f.replace(BLEND, '').replace(SKY, GATE) + src[b:]


def transform(src: str, lib: str) -> str:
    _need(isinstance(src, str) and isinstance(lib, str), 'src and lib must be str')
    if lib not in BASE:
        return src
    _need(hashlib.sha256(src.encode()).hexdigest() == BASE[lib], 'input is not frozen F')
    return _cut_sky(src)
