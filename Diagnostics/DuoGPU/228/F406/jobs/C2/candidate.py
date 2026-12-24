"""C2: narrow the facade vertex->fragment interface on top of F.

16 declared scalars (15 perspective + 1 flat) become 13 (8 perspective + 5 flat).
Pure function; every lib except daylight and clear_dusk is returned unchanged.
transform()       main view: drop constants, n and paint.zw flat.
transform_exact() fallback: drop constants only, all interpolation as in F.
The mirror entry point keeps perspective interpolation in both.
"""
import hashlib

PINS = {
    'daylight': 'd9148967f64ce605b3cbac2dcfeda91934b2ad2a6ac4b8209141c321d0a47378',
    'clear_dusk': '01fbce1ec3ab591e1ca28dbb06c6e46411f6638687c8a4c2bae5d0ae5bff2fdc',
}
P = 'center_perspective'
OLD_FIELDS = (
    f'    metal::float3 p [[user(loc0), {P}]];\n'
    f'    metal::float3 n [[user(loc1), {P}]];\n'
    f'    metal::float4 paint [[user(loc2), {P}]];\n'
    f'    metal::float3 local [[user(loc3), {P}]];\n'
    '    float part [[user(loc4), flat]];\n'
    f'    metal::float2 occlusion [[user(loc5), {P}]];\n'
    '};\n')


def _fields(mode):
    # Interpolation is a fragment-side property, so the vertex side leaves it out.
    tail = lambda q: f', {q}' if q else ''
    s = tail('' if mode is None else P)
    c = tail(mode or '')
    return (f'    metal::float3 p [[user(loc0){s}]];\n'
            f'    metal::float3 n [[user(loc1){c}]];\n'
            f'    metal::float2 paint_xy [[user(loc2){s}]];\n'
            f'    metal::float3 local [[user(loc3){s}]];\n'
            f'    metal::float2 paint_zw [[user(loc4){c}]];\n'
            '};\n')


def _once(text, old, new):
    if text.count(old) != 1:
        raise ValueError(f'anchor count {text.count(old)}: {old[:70]!r}')
    return text.replace(old, new)


def _rewrite(src, lib, main):
    if lib not in PINS:
        return src
    if hashlib.sha256(src.encode()).hexdigest() != PINS[lib]:
        raise ValueError(f'{lib}: input is not the pinned F source')
    clip = '    metal::float4 clip [[position]];\n'
    out = _once(src, 'struct facade_vsOutput {\n' + clip + OLD_FIELDS,
                'struct facade_vsOutput {\n' + clip + _fields(None))
    out = _once(out,
                '    return facade_vsOutput { _tmp.clip, _tmp.p, _tmp.n, _tmp.paint, _tmp.local, _tmp.part, _tmp.occlusion };\n',
                '    return facade_vsOutput { _tmp.clip, _tmp.p, _tmp.n, _tmp.paint.xy, _tmp.local, _tmp.paint.zw };\n')
    for entry, v, clip_name, surface, mode in (
            ('facade_fs', 'varyings_50', 'clip_26', 's_16', main),
            ('facade_clip_fs', 'varyings_51', 'clip_27', 's_17', P)):
        out = _once(out, f'struct {entry}Input {{\n' + OLD_FIELDS,
                    f'struct {entry}Input {{\n' + _fields(mode))
        # Facade pages are always part 3.5, for which place() leaves occlusion at zero.
        out = _once(out,
                    f'    const Surface {surface} = {{ {clip_name}, {v}.p, {v}.n, {v}.paint, {v}.local, {v}.part, {v}.occlusion }};\n',
                    f'    const Surface {surface} = {{ {clip_name}, {v}.p, {v}.n, metal::float4({v}.paint_xy, {v}.paint_zw), {v}.local, 3.5, metal::float2(0.0) }};\n')
    return out


def transform(src: str, lib: str) -> str:
    return _rewrite(src, lib, 'flat')


def transform_exact(src: str, lib: str) -> str:
    return _rewrite(src, lib, P)
