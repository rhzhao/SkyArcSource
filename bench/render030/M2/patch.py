#!/usr/bin/env python3
"""M2 · facade_glass tail RGB composite in FP16 (isolated MSL mixed-precision A/B).

apply(src) rewrites ONE generated MSL library text (M03stable layout). Only the
tail of facade_glass() is touched: from `back` to the two returns. Called by
K/stock_programs.py with key=M2 on the five libs it hands to apply()
(clear_dusk, daylight, hardware, night, nocturnal; apple/post untouched there).

FP16 (half) : back colour, reflection/transmission colour blend, interior glow
              colour, mullion colour delta.
FP32 (kept) : world position / eyeRay / cells / joint, depth-like distances,
              ridge loop, fresnel pow, gloss pow, sun phase (g.sun.*), all blend
              weights (computed in FP32, cast to half only at the mix),
              sunColor*gloss specular, and every accumulation into glass_2 /
              the returned colour (base + spec, base + glow, base + mullion delta).
Overflow guard: env (city_reflection) clamped to +-32768 before x m2_r (<=1.09);
glass_2 clamped to +-65504 before the mullion delta, so half never holds inf
(inf*0 -> NaN). Values beyond the clamp differ from FP32 by design (see report).

  apply(src)                  -> FP16 candidate (raises if anything is off)
  apply(src, enabled=False)   -> src unchanged, byte for byte (A/B off switch)
  apply(src, keys=['off'])    -> same as enabled=False
"""
import hashlib
import re

MARK = '// M2 fp16 glass tail.'
FN_HEAD = 'metal::float3 facade_glass(\n'
# sun.w is either the uniform (daylight/hardware/night/nocturnal) or folded (clear_dusk).
SUN = r'(?:g\.sun\.w|0\.24f)'

# (name, regex on the original line(s), replacement template). Each must match
# exactly once inside facade_glass and nowhere is any FP32 weight line touched.
EDITS = [
    ('back',
     r'(    float _e198 = ' + SUN + r';\n)'
     r'    metal::float3 back = \(tint_3 \* \(0\.28 \+ \(0\.23 \* _e198\)\)\) \+ metal::float3\(0\.009, 0\.016, 0\.021\);\n',
     r'\1'
     '    ' + MARK + ' Colour in half; weights, pow, spec and accumulation stay FP32.\n'
     '    metal::half3 back = (metal::half3(tint_3) * half(0.28 + (0.23 * _e198))) + metal::half3(0.009h, 0.016h, 0.021h);\n'),
    ('glass',
     r'    metal::float3 glass_2 = metal::mix\(back \* \(0\.5 \+ \(0\.71 \* exposure_2\)\), _e166 \* \(1\.0 - \(_e235 \* \(0\.43 - \(0\.52 \* metal::smoothstep\(0\.0, 0\.46, exposure_2\)\)\)\)\), metal::mix\(faceWeight, 0\.965, fresnel\)\) \+ '
     r'(\(\(\(\(\(_e250 \* gloss_1\) \* light\) \* metal::smoothstep\(0\.0, 0\.07, metal::dot\(n_11, _e257\.xyz\)\)\) \* \(0\.69 \+ \(1\.6 \* fresnel\)\)\) \* blend_1\));\n',
     '    float m2_w = metal::mix(faceWeight, 0.965, fresnel);\n'
     '    float m2_k = 0.5 + (0.71 * exposure_2);\n'
     '    float m2_r = 1.0 - (_e235 * (0.43 - (0.52 * metal::smoothstep(0.0, 0.46, exposure_2))));\n'
     '    metal::half3 m2_env = metal::half3(metal::clamp(_e166, metal::float3(-32768.0), metal::float3(32768.0)));\n'
     '    metal::half3 m2_base = metal::mix(back * half(m2_k), m2_env * half(m2_r), half(m2_w));\n'
     r'    metal::float3 glass_2 = metal::float3(m2_base) + \1;' '\n'),
    ('framed',
     r'        return glass_2 \+ \(\(metal::float3\(0\.63, 0\.34, 0\.14\) \* occupied\) \* \(1\.0 - fresnel\)\);\n',
     '        return glass_2 + metal::float3(metal::half3(0.63h, 0.34h, 0.14h) * half(occupied * (1.0 - fresnel)));\n'),
    ('mullion',
     r'    return metal::mix\(glass_2, metal::float3\(0\.024, 0\.036, 0\.051\), \(0\.67 \* mullion\) \* \(1\.0 - metal::smoothstep\(0\.15, 0\.56, fp_5\)\)\);\n',
     '    float m2_t = (0.67 * mullion) * (1.0 - metal::smoothstep(0.15, 0.56, fp_5));\n'
     '    metal::half3 m2_g = metal::half3(metal::clamp(glass_2, metal::float3(-65504.0), metal::float3(65504.0)));\n'
     '    return glass_2 + metal::float3((metal::half3(0.024h, 0.036h, 0.051h) - m2_g) * half(m2_t));\n'),
]
NEW_IDS = ['m2_w', 'm2_k', 'm2_r', 'm2_env', 'm2_base', 'm2_t', 'm2_g']
# Text that must keep its exact count in the whole library (FP32 guards).
KEEP = ['g.sun.w', 'g.climate.x', 'g.atmosphere.x', 'metal::pow(', 'metal::reflect(',
        'metal::normalize(', 'intersect(', 'city_reflection(', 'sunColor(', 'twilight(',
        'curb_line(', 'discard_fragment();', '[[fragment]]', '[[kernel]]', '[[vertex]]']


def _span(src):
    if src.count(FN_HEAD) != 1:
        raise ValueError('facade_glass definition count %d' % src.count(FN_HEAD))
    a = src.index(FN_HEAD)
    b = src.index('\n}\n', a) + 3
    return a, b


def apply(src, keys=None, enabled=True):
    if keys is not None:
        keys = list(keys)
        if keys == ['off']:
            enabled = False
        elif keys not in ([], ['fp16']):
            raise ValueError('unknown M2 keys %r' % keys)
    if not enabled:
        return src
    if MARK in src or 'metal::half3' in src or any(re.search(r'\b%s\b' % i, src) for i in NEW_IDS):
        raise ValueError('M2 already applied or identifiers taken')
    a, b = _span(src)
    body = src[a:b]
    for name, pat, rep in EDITS:
        if len(re.findall(pat, src)) != 1 or len(re.findall(pat, body)) != 1:
            raise ValueError('anchor %s not unique inside facade_glass' % name)
        body, n = re.subn(pat, rep, body)
        assert n == 1, name
    out = src[:a] + body + src[b:]
    # Nothing outside facade_glass moved.
    a2, b2 = _span(out)
    assert out[:a2] == src[:a] and out[b2:] == src[b:]
    for k in KEEP:
        assert out.count(k) == src.count(k), k
    assert out.count(MARK) == 1 and out.count('metal::half3') == 10
    assert out.count('\n') == src.count('\n') + 8
    return out


def digest_text(s):
    return hashlib.sha256(s.encode()).hexdigest()


if __name__ == '__main__':
    import sys
    from pathlib import Path
    for p in sys.argv[1:]:
        s = Path(p).read_text()
        print(p, digest_text(s)[:12], '->', digest_text(apply(s))[:12])
