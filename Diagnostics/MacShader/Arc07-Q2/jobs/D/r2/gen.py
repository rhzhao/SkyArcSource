#!/usr/bin/env python3
"""Q2-D r2. Back-lit glass: leave out shadow and cloud-light work whose weight is exactly zero.

One predicate, evaluated once after every normal flip, gates two separate items:
  ray    town_sun (one hardware shadow query)
  noise  fbm + sun_visibility (explicit level-0 noise samples)
  both   ray + noise
facade_glass uses `light` only as light*sat(n.sun) and gloss*light*smoothstep(0,.07,n.sun), so both
items have weight 0 when n.sun < 0. Tags 32/37/63 go there directly, 59 through kovik_surface.
F's own rint(paint.w) is computed once in f1_landscape and handed to f1_forward (its only callee use).
null/*   same text with limit -2, which no unit normal reaches: every ray and sample of F is kept.
witness  paints the predicate magenta. For counting pixels only, never for timing or quality.
Text only: compiles nothing. Usage: python3 -B gen.py [--check]
"""
import difflib, hashlib, re, sys
from pathlib import Path
H = Path(__file__).resolve().parent
F = Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/work/lab5-fc/graphics/src/apple/bench219/F')
BASE = {'daylight': 'd9148967f64ce605b3cbac2dcfeda91934b2ad2a6ac4b8209141c321d0a47378',
        'clear_dusk': '01fbce1ec3ab591e1ca28dbb06c6e46411f6638687c8a4c2bae5d0ae5bff2fdc'}
ARMS = {'ray': (1, 0), 'noise': (0, 1), 'both': (1, 1)}
LIMIT, NEVER = '-1.0e-5', '-2.0'
RINT = '    float material_1 = metal::rint(s_22.paint.w);\n'
HEAD = 'inline F1Surface f1_forward(\n    Surface s_22,\n'
CALL = 'f1_forward(s_22, p_72, '
SUN = '    if (!(_e90)) {\n        float _e128 = flight_sun('
RAY = '            if (_e173 < 0.5) {\n                float _e176 = town_sun('
NOISE = '''    float _e226 = fbm(p_72.xz * 0.00073, noise_tex, repeat_samp);
    float _e231 = sun_visibility(p_72, g, noise_tex, repeat_samp);
'''
GATE = '''    // Q2-D r2: back-lit glass multiplies town shadow and cloud light by zero.
    float q2d_tag = metal::rint(s_22.paint.w);
    bool q2d_glass = (s_22.part == 3.5) && (((q2d_tag == 32.0) || (q2d_tag == 37.0)) || ((q2d_tag == 59.0) || (q2d_tag == 63.0)));
    bool q2d_idle = q2d_glass && (metal::dot(n_27, g.sun.xyz) < LIMIT);
'''
NOISE2 = '''    float _e226 = 0.0;
    float _e231 = 0.0;
    if (!(q2d_idle)) {
        _e226 = fbm(p_72.xz * 0.00073, noise_tex, repeat_samp);
        _e231 = sun_visibility(p_72, g, noise_tex, repeat_samp);
    }
'''
LIGHT = '    float light_5 = _e90 ? 1.0 : ((0.9 + (0.1 * _e226)) * _e231);\n'
SHOW = '    if (q2d_idle) { return metal::float4(1.0, 0.0, 1.0, 1.0); }\n'

def need(ok, why):
    if not ok: raise ValueError('Q2-D r2: ' + why)
def body(src, head):
    at = [m.start() for m in re.finditer('(?m)^' + re.escape(head), src)]; need(len(at) == 1, head)
    return at[0], src.index('\n}\n', at[0]) + 3
def once(s, old, new):
    need(s.count(old) == 1, 'anchor ' + old.strip()[:50]); return s.replace(old, new)
def explicit(src):
    """Everything fbm and sun_visibility reach: no derivative, no implicit level, no ray."""
    sp = {m[1]: m.start() for m in re.finditer(r'(?m)^[\w:]+ (\w+)\($', src)}; seen, todo = set(), ['fbm', 'sun_visibility']
    while todo:
        k = todo.pop()
        if k in seen: continue
        seen.add(k); t = src[sp[k]:src.index('\n}\n', sp[k])]
        need(not re.search(r'dfd[xy]|fwidth|sample_compare|discard|native\w+\(|intersect|sample_[bg]', t), 'implicit work in ' + k)
        need(all('metal::level(0.0)' in l for l in t.split('\n') if '.sample(' in l), 'implicit level in ' + k)
        todo += [f for f in re.findall(r'(?<![:.\w])(\w+)\(', t) if f in sp]
    return sorted(seen)
def transform(src, lib, arm, limit=LIMIT, show=False):
    need(lib in BASE, 'library ' + repr(lib)); need(arm in ARMS, 'arm ' + repr(arm))
    need(hashlib.sha256(src.encode()).hexdigest() == BASE[lib], 'input is not frozen F')
    need(src.count('f1_landscape(') == 2 and src.count('f1_forward(') == 2, 'callers'); explicit(src)
    ray, noise = ARMS[arm]
    a, b = body(src, 'inline metal::float4 f1_landscape('); t = src[a:b]
    t = once(t, SUN, GATE.replace('LIMIT', limit) + SUN); t = once(t, CALL, 'f1_forward(s_22, q2d_tag, p_72, ')
    if ray: t = once(t, RAY, RAY.replace('(_e173 < 0.5)', '((_e173 < 0.5) && !(q2d_idle))'))
    if noise: t = once(t, NOISE, NOISE2)
    if show: t = once(t, LIGHT, LIGHT + SHOW)
    # order that must hold: normal flip, predicate, moving-shadow samples, ray, noise, dispatch
    order = [t.index(k) for k in ('n_27 = -(_e50);', 'metal::fwidth(', 'q2d_tag = ', 'flight_sun(', 'crown_sun(', 'town_sun(', 'fbm(', 'q2d_tag, p_72')]
    need(order == sorted(order), 'order'); src = src[:a] + t + src[b:]
    a, b = body(src, HEAD); t = once(once(src[a:b], RINT, ''), HEAD, HEAD + '    float material_1,\n')
    return src[:a] + t + src[b:]
def outputs():
    out = {}
    for lib in BASE:
        s = (F / (lib + '.metal')).read_text(); at = {'both': '', 'ray': 'ray/', 'noise': 'noise/'}
        for arm, d in at.items():
            t, z = transform(s, lib, arm), transform(s, lib, arm, NEVER)
            x = [(p, q) for p, q in zip(t.split('\n'), z.split('\n')) if p != q]
            need(len(t.split('\n')) == len(z.split('\n')) and len(x) == 1 and x[0][0].replace(LIMIT, NEVER) == x[0][1], 'null differs in more than the limit')
            for p, u in ((d, t), ('null/' + arm + '/', z)):
                out[p + lib + '.metal'] = u
                out[p + lib + '.diff'] = ''.join(difflib.unified_diff(s.splitlines(1), u.splitlines(1), 'F/' + lib, 'D-r2/' + p + lib))
        out['witness/' + lib + '.metal'] = transform(s, lib, 'both', show=True)
    return out
def main():
    check = sys.argv[1:] == ['--check']; need(check or not sys.argv[1:], 'usage')
    for n, t in outputs().items():
        p = H / n
        if check: need(p.read_text() == t, 'stale ' + n)
        else: p.parent.mkdir(parents=True, exist_ok=True); p.write_text(t)
        if n.endswith('.metal'): print(hashlib.sha256(t.encode()).hexdigest(), n)
if __name__ == '__main__': main()
