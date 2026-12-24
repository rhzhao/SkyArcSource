"""C2-R: drop the constant part/occlusion from the facade interface. Standalone.

16 -> 13 float32 scalars, all center_perspective on both sides of the interface.
Pure function; every lib except daylight and clear_dusk is returned unchanged.
"""
import hashlib
import re

PINS = {
    'daylight': 'd9148967f64ce605b3cbac2dcfeda91934b2ad2a6ac4b8209141c321d0a47378',
    'clear_dusk': '01fbce1ec3ab591e1ca28dbb06c6e46411f6638687c8a4c2bae5d0ae5bff2fdc',
}
OLD_FIELDS = '''\
    metal::float3 p [[user(loc0), center_perspective]];
    metal::float3 n [[user(loc1), center_perspective]];
    metal::float4 paint [[user(loc2), center_perspective]];
    metal::float3 local [[user(loc3), center_perspective]];
    float part [[user(loc4), flat]];
    metal::float2 occlusion [[user(loc5), center_perspective]];
};
'''
NEW_FIELDS = '''\
    metal::float3 p [[user(loc0), center_perspective]];
    metal::float3 n [[user(loc1), center_perspective]];
    metal::float2 paint_xy [[user(loc2), center_perspective]];
    metal::float3 local [[user(loc3), center_perspective]];
    metal::float2 paint_zw [[user(loc4), center_perspective]];
};
'''


def _once(text, old, new):
    if text.count(old) != 1:
        raise ValueError(f'anchor count {text.count(old)}: {old[:70]!r}')
    return text.replace(old, new)


def _body(src, head):
    if src.count(head) != 1:
        raise ValueError('function anchor: ' + head)
    start = src.index(head)
    return src[start:src.index('\n}\n', start)]


def premises(src):
    """Source facts that make part == 3.5 and occlusion == 0 true for any facade vertex."""
    vs = _body(src, 'vertex facade_vsOutput facade_vs(')
    unpack = _body(src, 'MeshIn unpack_survey(')
    place = _body(src, 'Surface place(')
    guards = ('        if (v_16.part == 7.0) {\n',
              '            if ((v_16.part == 86.0) || (v_16.part == 89.0)) {\n')
    ok = ('metal::int4(a_2.normal_material.xyz, 127)' in vs
          and 'Surface _e13 = place(_e12,' in vs
          and '(tag_1 == 127) ? 3.5 :' in unpack
          and 'float ridge_1 = 0.0;' in place
          and re.findall(r'\bridge_1 = ([^;]+);', place) == ['0.0', '-1.0 - v_16.c.w', '_e415', '_e424']
          and all(place.count(g) == 1 for g in guards)
          and place.index(guards[0]) < place.index('ridge_1 = -1.0')
          < place.index('ridge_1 = _e415') < place.index(guards[1]) < place.index('ridge_1 = _e424')
          and place.count('v_16.part, metal::float2(_e433, 0.0)};') == 1)
    if not ok:
        raise ValueError('facade constants no longer proven')


def transform(src: str, lib: str) -> str:
    if lib not in PINS:
        return src
    if hashlib.sha256(src.encode()).hexdigest() != PINS[lib]:
        raise ValueError(f'{lib}: input is not the pinned F source')
    premises(src)
    clip = '    metal::float4 clip [[position]];\n'
    out = _once(src, 'struct facade_vsOutput {\n' + clip + OLD_FIELDS,
                'struct facade_vsOutput {\n' + clip + NEW_FIELDS)
    out = _once(out,
                'return facade_vsOutput { _tmp.clip, _tmp.p, _tmp.n, _tmp.paint, _tmp.local, _tmp.part, _tmp.occlusion };',
                'return facade_vsOutput { _tmp.clip, _tmp.p, _tmp.n, _tmp.paint.xy, _tmp.local, _tmp.paint.zw };')
    for entry, v, clip_name, surface in (('facade_fs', 'varyings_50', 'clip_26', 's_16'),
                                         ('facade_clip_fs', 'varyings_51', 'clip_27', 's_17')):
        out = _once(out, f'struct {entry}Input {{\n' + OLD_FIELDS, f'struct {entry}Input {{\n' + NEW_FIELDS)
        out = _once(out,
                    f'const Surface {surface} = {{ {clip_name}, {v}.p, {v}.n, {v}.paint, {v}.local, {v}.part, {v}.occlusion }};',
                    f'const Surface {surface} = {{ {clip_name}, {v}.p, {v}.n, metal::float4({v}.paint_xy, {v}.paint_zw), {v}.local, 3.5, metal::float2(0.0) }};')
    return out
