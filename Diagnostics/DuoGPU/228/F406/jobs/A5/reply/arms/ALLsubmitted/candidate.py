"""A5 reply: one independently removable water arm. ARM = 'ALLsubmitted'  (all nine items, equals the submitted A5)

transform(src, lib) -> str is pure and is the only public entry.
daylight / clear_dusk must be 227/OldTown/R2 F byte for byte; other libraries
are returned unchanged. No other file is read or imported.
"""
import hashlib

ARM = 'ALLsubmitted'
_ITEMS = {
    'S3': ('S3',),
    'S3early': ('S3early',),
    'S124': ('S1', 'S2', 'S4'),
    'S56': ('S5', 'S6'),
    'L': ('L1', 'L2', 'L3'),
    'ALLsubmitted': ('S1', 'S2', 'S3early', 'S4', 'S5', 'S6', 'L1', 'L2', 'L3'),
}
_PINS = {
    'daylight': 'd9148967f64ce605b3cbac2dcfeda91934b2ad2a6ac4b8209141c321d0a47378',
    'clear_dusk': '01fbce1ec3ab591e1ca28dbb06c6e46411f6638687c8a4c2bae5d0ae5bff2fdc',
}
_CALL = '_e274 = fbm(w_4 * 0.52, noise_tex, repeat_samp);\n'
_SAND = '(shallows * metal::smoothstep(0.54, 0.92, sand)) > 0.0'
_CREST = ('(metal::smoothstep(0.88, 1.55, s_9.local[2] + (0.136 * _e62)) > 0.0)'
          ' && ((1.0 - metal::smoothstep(56.0, 206.0, dist_17)) > 0.0)')


def _gate(surf, call):
    return ('    float _e274 = 0.0;\n    if ((((period_has(PERIOD_COAST_SPRAY, g) || (' + surf + ')) || ('
            + _SAND + ')) || (' + _CREST + '))) {\n        ' + call + '    }\n')


def _need(ok, why):
    if not ok:
        raise ValueError('A5: ' + why)


def _span(s, head):
    _need(s.count(head) == 1, 'function ' + head.strip())
    a = s.index(head)
    return a, s.index('\n}\n', a) + 3


def _sub(body, old, new, tag):
    _need(body.count(old) == 1, 'anchor ' + tag)
    return body.replace(old, new)


def _lines(body, first, last, tag):
    _need(body.count(first) == 1 and body.count(last) == 1, 'range ' + tag)
    a = body.rindex('\n', 0, body.index(first)) + 1
    b = body.index('\n', body.index(last)) + 1
    _need(a < b, 'range order ' + tag)
    return body[a:b]


def _wrap(body, first, last, cond, names, tag):
    old = _lines(body, first, last, tag)
    pad = old[:len(old) - len(old.lstrip())]
    decl, calc, seen = '', '', []
    for line in old.splitlines():
        left, right = line.strip().split(' = ', 1)
        kind, name = left.split(' ')
        if name in names:
            seen.append(name)
            decl += f'{pad}{kind} {name} = {kind}(0.0);\n'
            left = name
        calc += f'{pad}    {left} = {right}\n'
    _need(seen == names, 'names ' + tag)
    return body.replace(old, f'{decl}{pad}if ({cond}) {{\n{calc}{pad}}}\n')


def _indent(text):
    return ''.join('    ' + r + '\n' for r in text.splitlines())


def _sea(b, on):
    if 'S1' in on:
        k = 'metal::float2 _e160 = gradient('
        b = _wrap(b, k, k, 'metal::smoothstep(150.0, 1200.0, dist_17) > 0.0', ['_e160'], 'S1')
    if 'S2' in on:
        k = 'float _e228 = noise('
        b = _wrap(b, k, k, 'at_night(g) || (glint_3 > 0.0)', ['_e228'], 'S2')
    if 'S3early' in on:
        # As submitted: just after sand, before the sun queries.
        b = _sub(b, '    float ' + _CALL, '', 'S3 old')
        at = '    float _e419 = kelp;\n    float _e420 = sand;\n'
        b = _sub(b, at, _gate('(1.0 - metal::smoothstep(0.88, 4.33, depth)) > 0.0', _CALL) + at, 'S3 new')
    if 'S3' in on:
        # Next to its consumer. w_4 is restated from values that already live
        # this far (xz_9, _e62) or come from g, so neither w_4 nor _e274 has to
        # cross the sun queries.
        w = '(xz_9 + drift_2) + (metal::float2(0.31, 0.51) * _e62)'
        _need(b.count('metal::float2 w_4 = ' + w + ';') == 1, 'anchor S3 warp')
        b = _sub(b, '    float ' + _CALL, '', 'S3 old')
        at = '    float _e962 = sand;\n'
        b = _sub(b, at, _gate('surf > 0.0', _CALL.replace('w_4', '(' + w + ')')) + at, 'S3 new')
    if 'S4' in on:
        old = _lines(b, 'metal::float2 smudge = ', 'metal::float4 mixed = ', 'S4')
        rows = old.splitlines()
        mix = 'metal::mix(mirror_1, blur_3, 0.61 * glint_3);'
        _need(len(rows) == 5 and rows[4].strip() == 'metal::float4 mixed = ' + mix, 'S4 shape')
        b = b.replace(old, '        metal::float4 mixed = mirror_1;\n        if (glint_3 > 0.0) {\n'
                      + _indent('\n'.join(rows[:4])) + '            mixed = ' + mix + '\n        }\n')
    if 'S5' in on:
        old = _lines(b, 'metal::float3 _e890 = c_2;', 'c_2 = _e890 + (', 'S5')
        b = b.replace(old, '    if (shine > 0.0) {\n' + _indent(old) + '    }\n')
    if 'S6' in on:
        # The ray itself stays above this block, unconditional as in F.
        old = _lines(b, 'float _e1093 = sat(', 'c_2 = metal::mix(_e1119, ', 'S6')
        b = b.replace(old, '        if (coverage > 0.0) {\n' + _indent(old) + '        }\n')
    return b


def _lake(b, on):
    if 'L1' in on:
        call = 'noise((p_72.xz - next) * 0.115, noise_tex, repeat_samp);'
        b = _sub(b, 'float _e320 = ' + call, 'float _e320 = _e315;\n        if (_e266 > 0.0) {\n            _e320 = '
                 + call + '\n        }', 'L1')
    if 'L2' in on:
        b = _wrap(b, 'float _e329 = g.eye.w;', 'metal::float2 _e353 = gradient(',
                  '(1.0 - metal::smoothstep(95.0, 675.0, dist_16)) > 0.0', ['_e335', '_e353'], 'L2')
    if 'L3' in on:
        b = _wrap(b, 'float _e524 = noise(', 'float _e531 = noise(', 'rapid > 0.0', ['_e524', '_e531'], 'L3')
        b = _wrap(b, 'float _e547 = noise(', 'float _e547 = noise(', 'rapid > 0.0', ['_e547'], 'L3b')
    return b


def _edit(src):
    on = _ITEMS[ARM]
    for head, change in (('metal::float4 landscape(\n', _lake), ('fragment sea_fsOutput sea_fs(\n', _sea)):
        a, b = _span(src, head)
        src = src[:a] + change(src[a:b], on) + src[b:]
    return src


def transform(src: str, lib: str) -> str:
    if not isinstance(src, str) or not isinstance(lib, str):
        raise TypeError('A5: src and lib must be str')
    if lib not in _PINS:
        return src
    _need(hashlib.sha256(src.encode()).hexdigest() == _PINS[lib], 'input is not F ' + lib)
    return _edit(src)
