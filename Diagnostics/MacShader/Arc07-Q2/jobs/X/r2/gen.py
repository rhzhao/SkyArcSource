#!/usr/bin/env python3
"""X r2 text generator. python3 -B gen.py writes, python3 -B gen.py --check compares. Compiles and runs nothing.

host/      libraries that apply.py copies into the X test host
  xresolve_r2.metal              day R2 resolve
  pilot231_clear_dusk.metal      dusk B/C/D/N library
  xresolve_r1_clear_dusk.metal   dusk R1 resolve
  xresolve_r2_clear_dusk.metal   dusk R2 resolve
forward/   independent facade_fs libraries for the native host
  r1/   F + what R1 did to the resolve (inline landscape, four explicit level 0 compares)   tag XI
  r2/   r1/ + what R2 does to the resolve (one exit, one window sky)                        tag XI2
  null/ F + one comment line                                                                tag XI0
"""
import hashlib, json, re, sys
from pathlib import Path
if not __debug__: raise RuntimeError('assertions required')
H = Path(__file__).resolve().parent
A = Path('/Volumes/SkyArcStorage/Diagnostics/MacShader/Arc07-Q2/work/x1fix/graphics/src/apple')
PIN = {'bench219/F/daylight.metal': 'd9148967f64ce605b3cbac2dcfeda91934b2ad2a6ac4b8209141c321d0a47378',
       'bench219/F/clear_dusk.metal': '01fbce1ec3ab591e1ca28dbb06c6e46411f6638687c8a4c2bae5d0ae5bff2fdc',
       'pilot231.metal': '67d7530bbdff079d0ca16c2e3417426330bcc2d8aba77bb71e3a6c8ea53078c7',
       'xresolve_r1.metal': '106c504f751823bc27ca6366d18b08b2ad99078260671509cdd4f47fa6991467'}
SPLIT = '// ---- X2 begin (F above is untouched) ----\n'
DUSK = {'g.sun.w': '0.24f', 'g.climate.x': '0.0f', 'g.atmosphere.x': '0.0f'}
INLINE = '__attribute__((always_inline)) '
LAND = {'x2': 'inline metal::float4 x2_landscape(\n', 'f1': 'inline metal::float4 f1_landscape(\n'}
FN = re.compile(r'^(?:__attribute__\(\(\w+\)\) )?(?:inline )?[\w:]+ (\w+)\(\n', re.M)
sha = lambda s: hashlib.sha256(s.encode()).hexdigest()

def once(s, a, b):
    assert s.count(a) == 1, (s.count(a), a[:110])
    return s.replace(a, b)

def dusk(s):
    """The rule that turns frozen daylight F into frozen clear_dusk F, byte for byte (asserted in build)."""
    for a, b in DUSK.items(): s = s.replace(a, b)
    return s

def frozen(name):
    s = (A/name).read_text()
    assert sha(s) == PIN[name], name + ' is not the pinned input'
    return s

def body(s, name):
    m = [m for m in FN.finditer(s) if m[1] == name]
    assert len(m) == 1, (name, len(m))
    return m[0].start(), s.index('\n}\n', m[0].start()) + 3

def edit(s, name, change):
    a, b = body(s, name)
    return s[:a] + change(s[a:b]) + s[b:]

COMPARES = ['district_depth.sample_compare(shadow_sampler, uv_6, v_24.z - 0.00049)',
            'shadow_tex.sample_compare(shadow_sampler, uv_13, z)',
            'shadow_tex.sample_compare(shadow_sampler, tap, z)',
            'leafDepth.sample_compare(shadow_sampler, uv_14, _e26.z - (bias / 4096.0))']
def levels(s):
    for c in COMPARES: s = once(s, c, c[:-1] + ', metal::level(0.0))')
    return s

# ---- R2, step 1: one exit. f1_forward fogs and tone-maps at nine returns. Let it hand back the colour instead.
FOG = ', s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);\n'
EXIT = re.compile(r'metal::float3 (_e\d+) = fog\((.+)' + re.escape(FOG) + r' +metal::float4 (_e\d+) = tonemap\(\1\);\n +return F1Surface \{ \3, true \};\n')
def colour_only(t):
    t, n = EXIT.subn(r'return F1Surface { metal::float4(\2, 0.0), true };' + '\n', t)
    assert n == 9 and not re.search(r'\b(fog|tonemap)\(', t) and t.count(', true };') == 9 and t.count(', false };') == 1, n
    return t

# ---- R2, step 2: one window sky. district_paving evaluates window_sky(p, reflect(view, n), sat(n.sun)*light)
# and then calls facade_glass with the same p, n and light, which evaluates the same call again.
SKY_CALL = '    metal::float3 _e28 = window_sky(p_41, ray_9, exposure_2, g, noise_tex, repeat_samp, twilight_map);\n'
GLASS_ARGS = {'eyeRay': '    metal::float3 eyeRay = metal::normalize((p_41 - _e8.xyz) - _e13.xyz);\n    metal::float3 ray_9 = metal::reflect(eyeRay, n_11);\n    bool _e18 = no_direct_sun(g);\n    metal::float4 _e21 = g.sun;\n    float _e24 = sat(metal::dot(n_11, _e21.xyz));\n    float exposure_2 = _e18 ? 0.0 : (light * _e24);\n',
              'origin': '    metal::float4 _e8 = g.origin;\n    metal::float4 _e13 = g.eye;\n'}
PAVE_ARGS = '''        metal::float4 _e463 = g.origin;
        metal::float4 _e468 = g.eye;
        metal::float3 dir_2 = metal::reflect(metal::normalize((p_42 - _e463.xyz) - _e468.xyz), n_12);
        metal::float4 _e475 = g.sun;
        float _e478 = sat(metal::dot(n_12, _e475.xyz));
        bool _e481 = no_direct_sun(g);
        float exposure_3 = _e481 ? 0.0 : (_e478 * light_1);
        metal::float3 _e483 = window_sky(p_42, dir_2, exposure_3, g, noise_tex, repeat_samp, twilight_map);
'''
PAVE_CALL = 'facade_glass(p_42, n_12, coating, light_1, fp_6, false, g, '
def shared_sky(s):
    a, b = body(s, 'facade_glass'); t = s[a:b]
    for k in GLASS_ARGS.values(): assert t.count(k) == 1, k[:60]
    t = once(t, 'metal::float3 facade_glass(\n', 'metal::float3 x2_glass(\n')
    t = once(t, '    bool framed,\n', '    bool framed,\n    metal::float3 x2_sky,\n')
    t = once(t, SKY_CALL, '    metal::float3 _e28 = x2_sky;\n')
    s = s[:b] + '\n// facade_glass for a caller that already holds window_sky() of the same point, ray and exposure\n' + t + s[b:]
    def pave(u):
        i = u.index(PAVE_ARGS); assert u.count(PAVE_ARGS) == 1 and u.index(PAVE_CALL) > i
        # neither the point, the normal nor the light is written between the two evaluations
        assert not re.search(r'\b(p_42|n_12|light_1|_e483)(\.\w+)? = ', u[i+len(PAVE_ARGS):u.index(PAVE_CALL)])
        return once(u, PAVE_CALL, 'x2_glass(p_42, n_12, coating, light_1, fp_6, false, _e483, g, ')
    return edit(s, 'district_paving', pave)

# ---- the landscape body with part == 3.5, the only value a facade has
NIGHT = '    bool _e60 = at_night(g);\n    if (_e60) {\n'
HILLS = '    if ((base_5 && (dist_16 >= 5180.0)) && !(airport_2)) {\n'
CHAIN = ['s_22.part == 7.0', 's_22.part < 0.5', 's_22.part >= 90.0', 's_22.part == 88.0', 's_22.part == 87.0',
         's_22.part == 86.0', 's_22.part == 85.0', 's_22.part == 3.5']
CALL = re.compile(r' +const F1Surface valueF1 = (f1_forward\(.+\));\n +if \(valueF1\.complete\) \{ return valueF1\.color; \}\n +c_23 = valueF1\.color\.xyz;\n')
LANDING = '    if (landing_1) {\n        float _e3030 = gear_contact(s_22.p, g);\n'
TAIL_A = '    metal::float3 _e3031 = c_23;\n'
TAIL_B = '    metal::float3 _e3051 = fog(lit_9' + FOG
def block(t, head):
    """Remove one `    if (...) {` block at function level. Its last line is the first `    }`."""
    assert t.count(head) == 1, head
    a = t.index(head); return t[:a] + t[t.index('\n    }\n', a) + 7:]
def path(t, at):
    """Conditions on the way to position `at`: (condition, taken as then or as else), outermost first."""
    out, depth, lines = [], None, t[:at].split('\n')[:-1]
    depth = len(re.match(' *', t[at:])[0])
    i = len(lines) - 1
    while depth > 4:
        ind = ' ' * (depth - 4)
        while not (lines[i].startswith(ind) and lines[i][len(ind):len(ind)+1] not in ('', ' ')): i -= 1
        l = lines[i][len(ind):]
        if l == '} else {':
            i -= 1
            while not lines[i].startswith(ind + 'if ('): 
                assert lines[i].startswith(ind + ' ') or not lines[i].strip(), lines[i]
                i -= 1
            out.append((re.fullmatch(r'if \((.*)\) \{', lines[i][len(ind):])[1], False))
        else: out.append((re.fullmatch(r'if \((.*)\) \{', l)[1], True))
        depth -= 4; i -= 1
    return out[::-1]
def fold(t):
    m = CALL.search(t); assert m and len(CALL.findall(t)) == 1
    assert path(t, m.start()) == [(c, c == CHAIN[-1]) for c in CHAIN], path(t, m.start())
    for c in CHAIN:                                             # and the taken path is what 3.5 takes
        op, v = re.fullmatch(r's_22\.part (==|<|>=) ([\d.]+)', c).groups()
        assert {'==': 3.5 == float(v), '<': 3.5 < float(v), '>=': 3.5 >= float(v)}[op] == (c == CHAIN[-1])
    a, b = t.index('    if (s_22.part == 7.0) {\n        float _e242'), t.index(LANDING)
    t = t[:a] + '    const F1Surface valueF1 = ' + m[1] + ';\n    c_23 = valueF1.color.xyz;\n' + t[b:]
    t = block(block(t, NIGHT.split('\n', 1)[1]), HILLS)
    x, y = t.index(TAIL_A), t.index(TAIL_B); lit = t[x:y]
    assert lit.count('\n') == 7 and lit.count('metal::float3 lit_9 = ') == 1
    lit = '    metal::float3 lit_9 = c_23;\n    if (!(valueF1.complete)) {\n' + ''.join('    ' + l + '\n' for l in lit.replace('metal::float3 lit_9 = ', 'lit_9 = ').splitlines()) + '    }\n'
    t = t[:x] + lit + t[y:]
    assert t.count('return ') == 1 and len(re.findall(r'\bfog\(', t)) == len(re.findall(r'\btonemap\(', t)) == 1
    return t

def r2_steps(s, which):
    """The same edits, in the same order, for the resolve (x2) and for forward F (f1)."""
    s = shared_sky(edit(s, 'f1_forward', colour_only))
    return edit(s, which + '_landscape', fold)

# ---- library assembly
def forward(F, step):
    s = once(levels(F), LAND['f1'], INLINE + LAND['f1'])
    if step == 2: s = r2_steps(s, 'f1')
    a, b = F.index('struct facade_fsInput'), F.index('struct facade_clip_fsInput')
    assert s.count(F[a:b]) == 1                                 # stage inputs, bindings and entry are F's own text
    return s
ENTRY60 = 'fragment facade_fsOutput x2_resolve60(X2Screen v [[stage_in]], X2G60 q, X2_RESOURCES) {\n'
def piece(s, a, b):
    assert s.count(a) == 1, a
    i = s.index(a); return s[i:s.index(b, i) + len(b)]
def resolve2(r1):
    """R1 resolve + r2_steps, then only what x2_screen and the resolve can reach."""
    lib, tail = r1.split(SPLIT)
    s = r2_steps(lib + SPLIT + tail, 'x2'); lib, tail = s.split(SPLIT)
    entry = ENTRY60.replace('x2_resolve60(', 'x2_resolve60_r1(')
    end = '\n}\n'
    keep = [tail[slice(*body(tail, 'x2_landscape'))],
            piece(tail, 'struct X2G60 {', '\n};\n'), piece(tail, 'struct X2Screen {', '};\n'),
            piece(tail, 'vertex X2Screen x2_screen(', end), piece(tail, '#define X2_RESOURCES', '[[buffer(20)]]\n'),
            piece(tail, '#define X2_LIGHT(', '\n'), piece(tail, entry, end).replace('x2_resolve60_r1(', 'x2_resolve60_r2(')]
    fns = {m[1]: lib[slice(*body(lib, m[1]))] for m in FN.finditer(lib)}
    first = lib.index('metal::float3 packet(\n'); word = re.compile(r'\b[A-Za-z_]\w*\b')
    want, todo = set(), set(word.findall(''.join(keep))) & set(fns)
    while todo:
        n = todo.pop(); want.add(n); todo |= (set(word.findall(fns[n])) & set(fns)) - want
    assert 'fbm' in want and fns['fbm'].count('#define LOOP_IS_BOUNDED') == 1
    order = [m[1] for m in FN.finditer(lib)]; kept = [n for n in order if n in want]
    assert next(n for n in kept if 'LOOP_IS_BOUNDED' in fns[n]) == 'fbm'     # defined before its first use
    out = [lib[:first], *(('' if n != 'f1_forward' else piece(lib, 'struct F1Surface {', '\n};\n') + '\n') + fns[n] + '\n' for n in kept),
           piece(lib, 'struct facade_fsOutput {', '\n};\n') + '\n', SPLIT, *(k + '\n' for k in keep)]
    s = ''.join(out)
    assert re.findall(r'(?m)^(?:vertex|fragment|kernel) .*?(\w+)\(', s) == ['x2_screen', 'x2_resolve60_r2']
    assert not re.search(r'metal::(dfdx|dfdy|fwidth)\(', s[s.index(SPLIT):])
    return s, kept, sorted(set(order) - want)

def tokens(s): return {t: s.count(t) for t in DUSK}
def build():
    F, K, P, R1 = (frozen(n) for n in PIN)
    assert dusk(F) == K, 'the dusk rule no longer reproduces frozen clear_dusk'
    assert P.startswith(F) and P.count(SPLIT) == R1.count(SPLIT) == 1
    pk, r1k = dusk(P), dusk(R1)
    assert pk.startswith(K) and not any(tokens(pk + r1k).values())
    out, info = {}, {}
    r2, kept, gone = resolve2(R1); r2k, kept2, _ = resolve2(r1k)
    assert r2k == dusk(r2) and kept == kept2                    # derived from dusk R1 = day R2 under the rule
    out['host/xresolve_r2.metal'] = r2
    out['host/pilot231_clear_dusk.metal'] = pk
    out['host/xresolve_r1_clear_dusk.metal'] = r1k
    out['host/xresolve_r2_clear_dusk.metal'] = r2k
    for name, f in (('daylight', F), ('clear_dusk', K)):
        r = r2 if name == 'daylight' else r2k
        out[f'forward/r1/{name}.metal'] = forward(f, 1)
        out[f'forward/r2/{name}.metal'] = two = forward(f, 2)
        out[f'forward/null/{name}.metal'] = f + '\n// X r2 null control: F text, separate library and pipeline.\n'
        # every function under the deferred resolve is the same text as under the forward control
        for n in kept: assert r[slice(*body(r, n))] == two[slice(*body(two, n))], n
        x, y = (s[slice(*body(s, n))] for s, n in ((r, 'x2_landscape'), (two, 'f1_landscape')))
        x = x.replace('x2_landscape(', 'f1_landscape(').replace('    metal::float3 x2_normal,\n    float x2_footprint,\n', '')
        x = x.replace('metal::float3 _e22 = x2_normal;', 'metal::float3 _e22 = district_normal(s_22.n, s_22.local, s_22.part == 3.5, g);')
        x = x.replace('    float footprint_1 = x2_footprint;\n', '    metal::float3 _e54 = metal::fwidth(s_22.local);\n    float footprint_1 = metal::max(0.01, metal::length(_e54));\n')
        assert x == y, 'forward control and resolve differ beyond normal and footprint'
        if name == 'daylight':
            assert all(tokens(out[f'forward/{k}/{name}.metal'])[t] for k in ('r1', 'r2', 'null') for t in DUSK)
        else: assert not any(tokens(''.join(out[f'forward/{k}/{name}.metal'] for k in ('r1', 'r2', 'null'))).values())
    pins = dict(input=PIN, output={k: sha(v) for k, v in out.items()}, kept_functions=kept, dropped_functions=gone,
                lines={k: v.count('\n') for k, v in out.items()})
    out['pins.json'] = json.dumps(pins, indent=1) + '\n'
    return out

if __name__ == '__main__':
    files, check = build(), sys.argv[1:] == ['--check']
    assert check or not sys.argv[1:], __doc__
    for n, s in files.items():
        p = H/n
        if check: assert p.read_text() == s, n + ' differs'
        else: p.parent.mkdir(parents=True, exist_ok=True); p.write_text(s)
    print('same' if check else 'wrote', len(files), 'files')
