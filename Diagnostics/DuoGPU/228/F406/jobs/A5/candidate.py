"""A5 water: exact zero-factor gates for sea_fs and the lake branch of landscape.

transform(src, lib) -> str. Pure. Input must be 227/OldTown/R2 F, byte for byte.
edit(src) applies the same anchored edits without the SHA pin, for an integrator
that stacks patches; anchors must still each match exactly once.
"""
import hashlib

PINS = {
    'daylight': 'd9148967f64ce605b3cbac2dcfeda91934b2ad2a6ac4b8209141c321d0a47378',
    'clear_dusk': '01fbce1ec3ab591e1ca28dbb06c6e46411f6638687c8a4c2bae5d0ae5bff2fdc',
}

GRAIN = '''    float _e274 = 0.0;
    if ((((period_has(PERIOD_COAST_SPRAY, g) || ((1.0 - metal::smoothstep(0.88, 4.33, depth)) > 0.0)) || ((shallows * metal::smoothstep(0.54, 0.92, sand)) > 0.0)) || ((metal::smoothstep(0.88, 1.55, s_9.local[2] + (0.136 * _e62)) > 0.0) && ((1.0 - metal::smoothstep(56.0, 206.0, dist_17)) > 0.0)))) {
        _e274 = fbm(w_4 * 0.52, noise_tex, repeat_samp);
    }
'''


def need(ok, why):
    if not ok:
        raise ValueError('A5: ' + why)


def span(s, head):
    need(s.count(head) == 1, 'function ' + head.strip())
    a = s.index(head)
    b = s.index('\n}\n', a) + 3
    return a, b


def sub(body, old, new, tag):
    need(body.count(old) == 1, 'anchor ' + tag)
    return body.replace(old, new)


def wrap(body, old, cond, names, tag):
    """`T name = expr;` lines -> zeroed declarations plus one gated block."""
    need(body.count(old) == 1, 'anchor ' + tag)
    pad = old[:len(old) - len(old.lstrip())]
    decl, calc = '', ''
    seen = []
    for line in old.splitlines():
        left, right = line.strip().split(' = ', 1)
        kind, name = left.split(' ')
        if name in names:
            seen.append(name)
            decl += f'{pad}{kind} {name} = {kind}(0.0);\n'
            calc += f'{pad}    {name} = {right}\n'
        else:
            calc += f'{pad}    {left} = {right}\n'
    need(seen == names, 'names ' + tag)
    return body.replace(old, f'{decl}{pad}if ({cond}) {{\n{calc}{pad}}}\n')


def lines(body, first, last, tag):
    need(body.count(first) == 1 and body.count(last) == 1, 'range ' + tag)
    a = body.rindex('\n', 0, body.index(first)) + 1
    b = body.index('\n', body.index(last)) + 1
    need(a < b, 'range order ' + tag)
    return body[a:b]


def sea(b):
    # S1: broad gradient (4 taps) carries weight smoothstep(150, 1200, d).
    b = wrap(b, lines(b, 'metal::float2 _e160 = gradient(', 'metal::float2 _e160 = gradient(', 'S1'),
             'metal::smoothstep(150.0, 1200.0, dist_17) > 0.0', ['_e160'], 'S1')
    # S2: streak noise is only read through glint_3 in this path (night reads it too).
    b = wrap(b, lines(b, 'float _e228 = noise(', 'float _e228 = noise(', 'S2'),
             'at_night(g) || (glint_3 > 0.0)', ['_e228'], 'S2')
    # S3: foam grain, five octaves, evaluated once a foam term can be non-zero.
    b = sub(b, '    float _e274 = fbm(w_4 * 0.52, noise_tex, repeat_samp);\n', '', 'S3 old')
    at = '    float _e419 = kelp;\n    float _e420 = sand;\n'
    b = sub(b, at, GRAIN + at, 'S3 new')
    # S4: two blur taps carry weight 0.61 * glint_3.
    old = lines(b, 'metal::float2 smudge = ', 'metal::float4 mixed = ', 'S4')
    rows = old.splitlines()
    need(len(rows) == 5 and rows[4].strip() == 'metal::float4 mixed = metal::mix(mirror_1, blur_3, 0.61 * glint_3);', 'S4 shape')
    b = b.replace(old, '        metal::float4 mixed = mirror_1;\n        if (glint_3 > 0.0) {\n'
                  + ''.join('    ' + r + '\n' for r in rows[:4])
                  + '            mixed = metal::mix(mirror_1, blur_3, 0.61 * glint_3);\n        }\n')
    # S5: four sun lobes are all pow(shine, k).
    old = lines(b, 'metal::float3 _e890 = c_2;', 'c_2 = _e890 + (', 'S5')
    b = b.replace(old, '    if (shine > 0.0) {\n' + ''.join('    ' + r + '\n' for r in old.splitlines()) + '    }\n')
    # S6: a miss has zero coverage, so the RT material blend is skipped.
    old = lines(b, 'float _e1093 = sat(', 'c_2 = metal::mix(_e1119, ', 'S6')
    return b.replace(old, '        if (coverage > 0.0) {\n' + ''.join('    ' + r + '\n' for r in old.splitlines()) + '        }\n')


def lake(b):
    # L1: with no current both advected taps read the same point.
    b = sub(b, 'float _e320 = noise((p_72.xz - next) * 0.115, noise_tex, repeat_samp);',
            'float _e320 = _e315;\n        if (_e266 > 0.0) {\n'
            '            _e320 = noise((p_72.xz - next) * 0.115, noise_tex, repeat_samp);\n        }', 'L1')
    # L2: eight ripple taps carry weight 1 - smoothstep(95, 675, d).
    fade = '(1.0 - metal::smoothstep(95.0, 675.0, dist_16)) > 0.0'
    b = wrap(b, lines(b, 'float _e329 = g.eye.w;', 'metal::float2 _e353 = gradient(', 'L2'), fade, ['_e335', '_e353'], 'L2')
    # L3: riffles and whitewater are only read as rapid * (...) in foam_1.
    b = wrap(b, lines(b, 'float _e524 = noise(', 'float _e531 = noise(', 'L3'), 'rapid > 0.0', ['_e524', '_e531'], 'L3')
    return wrap(b, lines(b, 'float _e547 = noise(', 'float _e547 = noise(', 'L3b'), 'rapid > 0.0', ['_e547'], 'L3b')


def edit(src):
    a, b = span(src, 'metal::float4 landscape(\n')
    src = src[:a] + lake(src[a:b]) + src[b:]
    a, b = span(src, 'fragment sea_fsOutput sea_fs(\n')
    src = src[:a] + sea(src[a:b]) + src[b:]
    return src


def transform(src: str, lib: str) -> str:
    need(lib in PINS, 'library ' + repr(lib))
    need(hashlib.sha256(src.encode()).hexdigest() == PINS[lib], 'input is not F ' + lib)
    return edit(src)
