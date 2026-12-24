"""C r3: where do the 137 fused-build differences of daylight glass_y come from? CPU only, mocked textures and hits.
run.py             static checks, compile, run, write out/
run.py --static    text and arithmetic checks only, no compiler
Exit 0: controls hold and the cause is confirmed on the CPU. 1: a control failed. 2: controls hold, cause still open."""
import csv, hashlib, json, random, re, struct, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from fractions import Fraction
from pathlib import Path
sys.dont_write_bytecode = True
H = Path(__file__).resolve().parent; FIX = H.parent / 'fix'; T = H / 'tmp'; OUT = H / 'out'
PIN = json.loads((H / 'pins.json').read_text())
for p, d in PIN.items():
    if hashlib.sha256((H.parent / p).read_bytes()).hexdigest() != d: raise SystemExit(f'FAIL {p}: not the frozen file')
sys.path.insert(0, str(FIX))
import cpu
gen, one = cpu.gen, cpu.one
N, UNSET, SETS = 6000, 0x7fc0dead, {'glass_y': (32,) * 8, 'glass': cpu.GLASS}
KNOWN = {('daylight', 'glass_y'): (137, 0.015625), ('daylight', 'glass'): (3, 8.9407e-08), ('clear_dusk', 'glass_y'): (0, 0), ('clear_dusk', 'glass'): (0, 0)}   # fix/tmp/cpu.log
TAIL = 'return metal::mix(glass_2, metal::float3(0.024, 0.036, 0.051), (0.67 * mullion)'
f32 = lambda u: None if u == UNSET else struct.unpack('<f', struct.pack('<I', u))[0]
bits = lambda x: struct.unpack('<I', struct.pack('<f', x))[0]


def probe(s, x):
    """Adds stores next to existing lines. Same places in F and in the candidate (x)."""
    before = lambda s, a, t: one(s, a, t + a); after = lambda s, a, t: one(s, a, a + t)
    a, b = gen.span(s, gen.GLASS); t = s[a:b]
    t = after(t, '    float exposure_2 = _e18 ? 0.0 : (light * _e24);\n', 'P(0, ray_9.y);\nP(1, exposure_2);\nP(16, fp_5);\n')
    t = before(t, '        metal::float3 _e52 = wind_coord(', 'P(2, 1.0);\n')
    t = after(t, '    float blend_1 = metal::smoothstep(-0.04, 0.06, ray_9.y);\n', 'P(3, blend_1);\n')
    t = after(t, '    metal::float3 _e165 = environment;\n', 'P3(4, _e165);\n'); t = before(t, '    float _e169 = sat(', 'P3(7, _e166);\n')
    t = before(t, '    if (framed) {\n', 'P3(10, glass_2);\n'); t = before(t, '        float _e279 = sq(', 'P(13, 1.0);\n')
    t = before(t, '    return metal::mix(glass_2, metal::float3(0.024, 0.036, 0.051), ', 'P(14, mullion);\nP(15, 1.0 - metal::smoothstep(0.15, 0.56, fp_5));\n')
    t = after(t, ' environment = _e28;\n', 'P(17, 1.0);\n'); t = before(t, '        gloss_1 = metal::pow(' if x else '    float gloss_1 = _e18 ? ', 'P(18, 1.0);\n')
    s = s[:a] + t + s[b:]; a, b = gen.span(s, gen.LAND); t = s[a:b]
    t = after(t, '    float _e7 = bed(h_4.xz, height_tex);\n', 'P(19, _e7);\n'); t = before(t, '    float rock_1 = ', 'P(20, 1.0);\n')
    t = before(t, '        float _e174 = noise(', 'P(21, 1.0);\n')
    s = s[:a] + t + s[b:]; a, b = gen.span(s, gen.WALL); t = s[a:b]
    t = before(t, '        metal::float3 _e124 = ', 'P(22, filtered);\nP(23, metal::reflect(ray_5, hit_2.face).y);\nP(24, metal::dot(metal::reflect(ray_5, hit_2.face), g.sun.xyz));\n')
    if x: t = before(t, '            _e124 = q2c_back_sky(', 'P(25, 1.0);\n')
    s = s[:a] + t + s[b:]
    if x: s = before(before(s, '        float y_3 = metal::max(rd_6.y, 0.0);\n', 'P(26, 1.0);\n'), '        float _e20 = sat(q2c_sun);\n', 'P(27, 1.0);\n')
    a, b = gen.span(s, 'Bounce scene_ray(\n'); t = s[a:b]
    t = before(t, '            metal::float3 _e47 = building_light(', 'P(28, _e43.d);\nP(29, _e43.color.z);\n'); t = before(t, '            Bounce _e89 = terrainReturn(', 'P(30, _e72.x);\n'); t = before(t, '        hit_3 = _e25;\n', 'P(31, _e25.d);\n')
    return s[:a] + t + s[b:]


def texts():
    """(library, name) -> MSL. +fused / +plain fix the rounding of the last mix, +p adds probes, bad-* are deliberate faults."""
    out = {}
    for lib in gen.PIN:
        f = gen.frozen(lib); x = gen.transform(f, lib); out[lib, 'F'] = f; out[lib, 'x-'] = x
        if lib != 'daylight': continue
        out[lib, 'n-'] = gen.transform(f, lib, null=True)
        for a in gen.MAIN: out[lib, 'x-' + a] = gen.transform(f, lib, (a,))
        for w in ('fused', 'plain'):
            for k, s in (('F', f), ('x-', x)): out[lib, f'{k}+{w}'] = one(s, TAIL, TAIL.replace('metal::mix', 'tail_' + w))
        out[lib, 'F+p'], out[lib, 'x-+p'] = probe(f, False), probe(x, True)
        out[lib, 'bad-cloud+p'] = probe(one(x, '(_e33 > 0.5) && (ray_9.y > 0.025)', '(_e33 > 0.5) && (ray_9.y > 0.03)'), True)
        out[lib, 'bad-sky+p'] = probe(gen.transform(f, lib, limit={'SKY': '-0.03'}), True); out[lib, 'bad-joint+p'] = probe(gen.transform(f, lib, limit={'JOINT': '0.5'}), True)
        a, b = gen.span(x, gen.GLASS); i = x.index('    ' + TAIL, a); e = x.index('\n', i) + 1; line = x[i:e]      # 1 % more blue, only above 1: the old byte test cannot see it
        out[lib, 'bad-hdr'] = x[:i] + line.replace('return', 'metal::float3 bad_1 =') + '    if (bad_1.z > 1.0) {\n        bad_1.z = bad_1.z * 1.01;\n    }\n    return bad_1;\n' + x[e:]
    return out


# (reference, candidate, flags, colour table, set)
PAIRS = [(l, 'F', 'x-', 'fma', 'mock', s) for l in gen.PIN for s in SETS] + [('daylight', *p) for p in (
    ('F', 'F', 'fma', 'mock', 'glass_y'), ('n-', 'x-', 'fma', 'mock', 'glass_y'), ('F', 'n-', 'fma', 'mock', 'glass_y'), *(('F', 'x-' + a, 'fma', 'mock', 'glass_y') for a in gen.MAIN),
    ('F+fused', 'x-+fused', 'fma', 'mock', 'glass_y'), ('F+plain', 'x-+plain', 'fma', 'mock', 'glass_y'), ('F+plain', 'F+fused', '', 'mock', 'glass_y'), ('F', 'F+fused', '', 'mock', 'glass_y'),
    ('F', 'x-', '', 'mock', 'glass_y'), ('F', 'x-', '', 'real', 'glass_y'), ('F', 'x-', 'fma', 'real', 'glass_y'), ('F', 'x-', 'fma', 'real', 'glass'), ('F', 'bad-hdr', '', 'real', 'glass_y'),
    ('F+p', 'bad-cloud+p', '', 'mock', 'glass_y'), ('F+p', 'bad-sky+p', '', 'mock', 'glass_y'), ('F+p', 'bad-joint+p', '', 'mock', 'glass_y'), ('F+p', 'x-+p', '', 'mock', 'glass_y'))]
LATE = [('daylight', 'F+p', 'x-+p', 'fma', 'mock', s) for s in SETS] + [('daylight', 'F', 'x-', '', 'mock', s) for s in SETS]      # rerun on the ids found above


def unit(text, role, table):
    u = cpu.unit(text, 'F' if role == 'ref' else 'X', role)
    if re.search(r'\bP3?\(|tail_(?:fused|plain)\(', text): u = one(u, '#include "host.h"\n', '#include "host.h"\n#include "extra.h"\n')
    if table == 'mock': return u
    # The mock table also holds height limits in .z (about 2.05e6) and 0 in .y, and the shader reads both as wall colour. Here colours lie in 0..1; x, w and all hits stay.
    u = one(u, ' const type_15&B=*(const type_15*)buf;', ''' const type_15&B=*(const type_15*)buf; static metal::float4 surf_[4096],veh_[4096]; static bool made_=false;
 if(!made_){made_=true;for(int i=0;i<4096;i++){float v[1]={(float)i};float h=hashf(v,1,5);surf_[i]=metal::float4{h,hashf(v,1,21),hashf(v,1,22),(float)((int)(h*65535.f)|((3+(i%6))<<16))};veh_[i]=i<18?buf[i]:surf_[i];}}
 const type_15&S_=*(const type_15*)surf_;const type_15&V_=*(const type_15*)veh_;''')
    if u.count('B,0,0,B,0,rm') != 2: raise ValueError('table arguments')
    return u.replace('B,0,0,B,0,rm', 'V_,0,0,S_,0,rm')


def crossings(r):
    """Decisions that differ, or a term the candidate left out although F gave it weight. Each side is judged by its own computed values."""
    F, X = ([f32(u) for u in p] for p in r['probe']); o = f32(r['optics_x'][0]); ridge = o >= 0 and (o < 0.5 or f32(r['origin'][3]) > 0.5); on = lambda s, i: s[i] is not None; bad = []
    if F[0] is None or X[0] is None: return ['no probe']
    def add(n, c): bad.extend([n] if c else [])
    add('y=0', (F[0] < 0) != (X[0] < 0)); add('cloud 0.025', on(F, 2) != on(X, 2)); add('framed', on(F, 13) != on(X, 13))
    add('sky -0.04', not on(X, 17) and (ridge or F[3] != 0)); add('gloss', not on(X, 18) and F[1] > 0 and F[3] != 0)
    add('joint 0.57', on(F, 14) and not on(X, 14) and F[14] * F[15] != 0 or on(X, 14) and not on(F, 14))
    for n, i in (('city hit', 28), ('terrain hit', 30), ('urban', 21)): add(n, on(F, i) != on(X, i))
    if on(F, 31) and on(X, 31): add('aircraft hit', (F[31] < 12600) != (X[31] < 12600))
    if on(F, 19) and on(X, 19): add('sea 0.2', (F[19] < 0.2) != (X[19] < 0.2) or not on(X, 20) and F[19] >= 0.2)
    if on(F, 22) and on(X, 22): add('glazing 0', not on(X, 25) and F[22] != 0); add('dome 0', on(X, 25) and not on(X, 26) and F[23] > 0); add('sun lobes 0', on(X, 25) and not on(X, 27) and F[24] > 0)
    return bad


STAGES = (('direction', (0,)), ('exposure', (1,)), ('blend', (3,)), ('sky', (4, 5, 6)), ('hit', (28, 30, 31)), ('window share', (22, 23, 24)), ('height', (19,)), ('reflection', (7, 8, 9)), ('glass before joints', (10, 11, 12)), ('joint weight', (14, 15)))


def stage(r):
    """First recorded value that differs. If none does, only the last mix is left."""
    a, b = r['probe']
    for n, ix in STAGES:
        if any(a[i] != b[i] and UNSET not in (a[i], b[i]) for i in ix): return n
    return 'last mix' if a[14] != UNSET and b[14] != UNSET else 'after glass'


def ulps(a, b): m = lambda u: u if u < 1 << 31 else (1 << 31) - u; return abs(m(a) - m(b))
def tone(c): x = max(0.0, c * 1.02); return min(max(x * (2.51 * x + .03) / (x * (2.43 * x + .59) + .14), 0.0), 1.0)
def path(r): p = r['probe'][0]; return 'terrain' if p[30] != UNSET else 'building' if p[28] != UNSET else 'aircraft' if p[31] != UNSET and f32(p[31]) < 12600 else 'sky'


def round32(q):
    """Exact fraction to the nearest float32, ties to even."""
    if q == 0: return Fraction(0)
    a = abs(q); e = a.numerator.bit_length() - a.denominator.bit_length(); e -= a < Fraction(2) ** e; u = Fraction(2) ** (e - 23); return (1 if q > 0 else -1) * round(a / u) * u


def static():
    """No compiler. Raises or returns the number of checks."""
    n = 0
    def true(what, x):
        nonlocal n
        if not x: raise SystemExit('FAIL ' + what)
        n += 1; print('PASS', what)
    t = texts(); drop = lambda s: re.sub(r'(?m)^P3?\([^\n]*\);\n', '', s); x = t['daylight', 'x-']
    true('probes are stores only: without them the text is F / the candidate', drop(t['daylight', 'F+p']) == t['daylight', 'F'] and drop(t['daylight', 'x-+p']) == x)
    true('P, P3, tail_* and bad_1 are free names in F', not re.search(r'\b(?:P|P3|tail_\w+|bad_1)\b', re.sub(r'//[^\n]*', '', t['daylight', 'F'])))
    for a, b in (('F+fused', 'F'), ('F+plain', 'F'), ('x-+fused', 'x-'), ('x-+plain', 'x-')): true(f'{a} differs from {b} in one call', re.sub('tail_(fused|plain)', 'metal::mix', t['daylight', a]) == t['daylight', b])
    for k in ('bad-cloud+p', 'bad-sky+p', 'bad-joint+p', 'bad-hdr'): true(f'{k} is a real change', drop(t['daylight', k]) != x)
    units = {(l, k, role, tb): unit(t[l, k], role, tb) for l, a, b, _, tb, _ in PAIRS + LATE for k, role in ((a, 'ref'), (b, 'alt'))}; true(f'{len(units)} C++ units generated', all(units.values()))
    old = FIX / 'tmp/cpu'; both = [(old / f'{l}_{k}fma.cpp', units[l, k, r, 'mock']) for l, k, r in (('daylight', 'F', 'ref'), ('daylight', 'x-', 'alt'), ('clear_dusk', 'F', 'ref'), ('clear_dusk', 'x-', 'alt'))]
    if all(p.is_file() for p, _ in both): true('replayed units equal the ones fix compiled', all(p.read_text() == u for p, u in both))
    d = (H / 'trace.cpp').read_text(); f = gen.functions(t['daylight', 'F'])['tonemap']; num = lambda s: sorted({float(v) for v in re.findall(r'(?<![\w.])\d*\.\d+', s)} - {0.0, 1.0})
    true('trace.cpp uses the tone-map constants of F', num(re.search(r'static float tone\([^\n]*?\}', d)[0]) == num(f) and all(str(v) in Path(__file__).read_text() or str(v)[1:] in Path(__file__).read_text() for v in num(f)))
    keys = set(re.findall(r'\\"(\w+)\\":', d)) | set(re.findall(r'put\(f,"(\w+)"', d)); true('row and summary keys', {'id', 'F', 'X', 'optics_x', 'origin', 'framed', 'probe', 'worst_ulp', 'hidden', 'tone_byte', 'tone_saturated', 'diff', 'worst', 'byte', 'trace', 'nonfinite', 'cases', 'rows'} <= keys)
    # The classifier must see every kind of crossing, and nothing in a clean row.
    s = lambda **k: [bits(k[f'p{i}']) if f'p{i}' in k else UNSET for i in range(32)]
    def row(F=None, X=None, optics=1., w=0.):
        a = {'p0': .1, 'p1': .5, 'p2': 1., 'p3': 1., 'p14': .5, 'p15': .5, 'p17': 1., 'p18': 1.}; f, x = dict(a), dict(a); f.update(F or {}); x.update(X or {})
        for d_ in (f, x): [d_.pop(k) for k in [k for k, v in d_.items() if v is None]]
        return dict(probe=[s(**f), s(**x)], optics_x=[bits(optics)], origin=[0, 0, 0, bits(w)])
    b = dict(p28=50., p22=.4, p23=.2, p24=.3); sea = dict(p30=900., p19=.1, p20=1.); g = dict(p19=.3, p20=1., p30=900.)
    clean = {'plain': row(), 'sky left out at weight 0': row(dict(p0=-.1, p3=0.), dict(p0=-.1, p3=0., p17=None, p18=None)), 'joints left out at weight 0': row(dict(p15=0.), dict(p14=None, p15=None)), 'sea shading left out': row(sea, dict(sea, p20=None)),
             'dome left out': row(dict(b, p23=-.2), dict(b, p23=-.2, p25=1., p27=1.))}
    for k, r in clean.items(): true(f'classifier: {k} is no crossing', crossings(r) == [])
    dirty = {'y=0': row(dict(p0=1e-9), dict(p0=-1e-9)), 'cloud 0.025': row(X=dict(p2=None)), 'sky -0.04': row(X=dict(p17=None)), 'gloss': row(X=dict(p18=None)), 'joint 0.57': row(X=dict(p14=None, p15=None)), 'framed': row(X=dict(p13=1.)),
             'city hit': row(b, None), 'terrain hit': row(sea, None), 'aircraft hit': row(dict(p31=80.), dict(p31=12600.)), 'sea 0.2': row(g, dict(g, p20=None)), 'urban': row(dict(g, p21=1.), g),
             'glazing 0': row(b, b), 'dome 0': row(b, dict(b, p25=1., p27=1.)), 'sun lobes 0': row(b, dict(b, p25=1., p26=1.))}
    for k, r in dirty.items(): true(f'classifier: {k} is seen', k in crossings(r))
    true('classifier: the ridge path always needs the sky', 'sky -0.04' in crossings(row(dict(p3=0.), dict(p3=0., p17=None), 0.)))
    true('stage: last mix / glass', stage(row()) == 'last mix' and stage(row(dict(p10=1., p11=1., p12=1.), dict(p10=1., p11=1., p12=2.))) == 'glass before joints')
    # Exact arithmetic of a + (b - a) * t with one or two roundings, no shader involved.
    rng = random.Random(3); F_ = lambda v: round32(Fraction(v)); worst = {}
    for name, lo, hi in (('0.02..8', .02, 8), ('1.3e5..2.6e5', 131072, 262143)):
        w = [0, 0, 0]
        for _ in range(6000):
            a, c, k = F_(rng.uniform(lo, hi)), F_(rng.choice((.024, .036, .051))), F_(rng.uniform(1e-3, .67)); d_ = round32(c - a); one_, two = round32(a + d_ * k), round32(a + round32(d_ * k))
            w = [w[0] + (one_ != two), max(w[1], ulps(bits(float(one_)), bits(float(two)))), max(w[2], float(abs(one_ - two)))]
        worst[name] = w
    print('NOTE last mix, one rounding against two, 6000 samples each: [differ, worst ULP, worst absolute]', worst)
    true('one or two roundings stay within 3 ULP, and only large values reach 1/64', all(w[0] and w[1] <= 3 for w in worst.values()) and worst['0.02..8'][2] < 1e-5 and worst['1.3e5..2.6e5'][2] >= 1 / 64)
    print(f'STATIC PASS {n} items'); return t, units


def main():
    t, units = static(); T.mkdir(exist_ok=True); OUT.mkdir(exist_ok=True); cc = ['clang++', '-std=c++17', '-O1', '-w', '-I', str(FIX), '-I', str(H)]
    name = lambda l, k, role, tb, fl: f'{l}_{k}_{role}_{tb}_{fl or "off"}'.replace('+', '_'); need = sorted({(l, k, r, tb, fl) for l, a, b, fl, tb, _ in PAIRS + LATE for k, r in ((a, 'ref'), (b, 'alt'))})
    def build(j):
        l, k, r, tb, fl = j; p = T / (name(*j) + '.cpp'); p.write_text(units[l, k, r, tb]); subprocess.run(cc + [cpu.FLAGS[fl], '-c', str(p), '-o', str(p.with_suffix('.o'))], check=True)
    exe = lambda p: T / ('run_' + name(p[0], p[1], 'ref', p[4], p[3]) + '__' + p[2].replace('+', '_'))
    def link(p): subprocess.run(['clang++', str(T / 'trace.o'), *(str(T / (name(p[0], k, r, p[4], p[3]) + '.o')) for k, r in ((p[1], 'ref'), (p[2], 'alt'))), '-o', str(exe(p))], check=True)
    def go(p, ids='-'):
        rows = OUT / f'{name(p[0], p[1], "ref", p[4], p[3])}__{p[2].replace("+", "_")}__{p[5]}{"" if ids == "-" else "__ids"}.jsonl'
        q = subprocess.run([str(exe(p)), str(int(p[0] == 'clear_dusk')), str(N), p[5], str(rows), str(ids), *map(str, SETS[p[5]])], capture_output=True, text=True)
        if q.returncode: raise SystemExit(f'FAIL {p}: exit {q.returncode} {q.stderr[-200:]}')
        r = json.loads(q.stdout); r['data'] = [json.loads(z) for z in rows.read_text().splitlines()]
        if r['cases'] != N * len(SETS[p[5]]) or r['rows'] != len(r['data']): raise SystemExit(f'FAIL {p}: incomplete run')
        return r
    with ThreadPoolExecutor(6) as pool:
        subprocess.run(cc + [cpu.FLAGS[''], '-c', str(H / 'trace.cpp'), '-o', str(T / 'trace.o')], check=True); list(pool.map(build, need))
        list(pool.map(link, list({exe(p): p for p in PAIRS + LATE}.values()))); R = dict(zip(PAIRS, pool.map(go, PAIRS)))
    D = 'daylight'; found = {s: R[D, 'F', 'x-', 'fma', 'mock', s]['data'] for s in SETS}; L = {}
    for s in SETS:
        ids = OUT / f'ids_{s}.txt'; ids.write_text('\n'.join(str(r['id']) for r in found[s]) + '\n')
        for k in (('F+p', 'x-+p', 'fma'), ('F', 'x-', '')): L[k[2], s] = {r['id']: r for r in go((D, *k, 'mock', s), ids)['data']}
    fails, open_ = [], []
    def gate(what, ok): print('PASS' if ok else 'FAIL', what); fails.extend([] if ok else [what])
    def finding(what, ok): print('YES ' if ok else 'NO  ', what); open_.extend([] if ok else [what])
    show = lambda r: ' '.join(f'{k} {r[k]}' for k in ('diff', 'worst', 'worst_ulp', 'largest', 'byte', 'hidden', 'tone_worst', 'tone_byte', 'tone_srgb_byte', 'tone_saturated'))
    for p, r in R.items(): print('RUN ', '/'.join(x or 'off' for x in p), show(r))
    g = lambda a, b, fl, tb='mock', s='glass_y': R[D, a, b, fl, tb, s]
    print('\n-- controls: these must hold')
    for (l, s), (d, w) in KNOWN.items(): r = R[l, 'F', 'x-', 'fma', 'mock', s]; gate(f'{l}/{s}: replay of fix, {d} cases, worst {w}', r['diff'] == d and abs(r['worst'] - w) <= 1e-4 * w)
    gate('F against itself in the fused build: 0', g('F', 'F', 'fma')['diff'] == 0)
    gate('no fusing: C2 equals F with mock and with real colours', g('F', 'x-', '')['diff'] == 0 and g('F', 'x-', '', 'real')['diff'] == 0 and g('F+p', 'x-+p', '')['diff'] == 0)
    gate('same rays and finite values in every pair', all(r['trace'] == 0 and r['nonfinite'] == 0 for r in R.values()))
    h = g('F', 'bad-hdr', '', 'real'); gate('1 % HDR fault: old byte test blind, new one sees it before and after tone mapping', h['diff'] > 0 and h['byte'] == 0 and h['hidden'] == h['diff'] and h['tone_byte'] > 0 and h['worst_ulp'] > 1000)
    for k, n in (('cloud', 'cloud 0.025'), ('sky', 'sky -0.04'), ('joint', 'joint 0.57')):
        z = [crossings(r) for r in g('F+p', f'bad-{k}+p', '')['data']]; gate(f'shifted limit, {k}: {sum(n in c for c in z)} of {len(z)} differing cases show the crossing', z and any(n in c for c in z))
    a = g('F+plain', 'F+fused', ''); gate(f'one fused operation in otherwise equal code is detected: {a["diff"]} cases, worst {a["worst"]}, {a["worst_ulp"]} ULP', a['diff'] > 0)
    print('\n-- findings: these decide the cause')
    table = []
    for s in SETS:
        for r in found[s]:
            q, o = L['fma', s][r['id']], L['', s][r['id']]; ch = max(range(3), key=lambda j: abs(f32(r['F'][j]) - f32(r['X'][j]))); F, X = f32(r['F'][ch]), f32(r['X'][ch]); pf, px = ([f32(u) for u in z] for z in q['probe']); tm = tone if s == 'glass_y' else float
            table.append(dict(set=s, id=r['id'], i=r['i'], tag=r['tag'], channel='rgb'[ch], F=F, C2=X, F_unfused=f32(o['F'][ch]), abs=abs(F - X), ulp=max(ulps(r['F'][j], r['X'][j]) for j in range(3)), tone_F=tm(F), tone_C2=tm(X), path=path(q), stage=stage(q), crossing=' '.join(crossings(q)),
                              probe_kept=q['F'] == r['F'] and q['X'] == r['X'], direction_y=pf[0], exposure=pf[1], metre_per_pixel=pf[16], wall_blue=pf[29], joint=pf[14], joint_fade=pf[15], framed=r['framed'], F_to_unfused_ulp=max(ulps(r['F'][j], o['F'][j]) for j in range(3)), C2_to_unfused_ulp=max(ulps(r['X'][j], o['F'][j]) for j in range(3))))
    if table:
        with open(OUT / 'cases.csv', 'w', newline='') as f: w = csv.DictWriter(f, list(table[0])); w.writeheader(); w.writerows(table)
    y = [r for r in table if r['set'] == 'glass_y']; count = lambda k, v=table: {str(x): sum(r[k] == x for r in v) for x in sorted({r[k] for r in v}, key=str)}
    print('INFO path', count('path'), 'stage', count('stage'), 'crossing', count('crossing'), 'ULP', count('ulp')); big = [r for r in y if r['abs'] > 1e-5]
    print('INFO large absolute differences:', len(big), 'smallest value among them', min((abs(r['F']) for r in big), default=None), 'smallest wall blue', min((r['wall_blue'] or 0 for r in big), default=None))
    print('INFO distance to the unfused F in ULP: F', max((r['F_to_unfused_ulp'] for r in y), default=0), 'C2', max((r['C2_to_unfused_ulp'] for r in y), default=0))
    finding('probes left all exported colours unchanged', table and all(r['probe_kept'] for r in table)); finding('no case crosses a limit or takes another path', not any(r['crossing'] for r in table))
    finding('in glass_y every recorded value is equal up to the last mix', all(r['stage'] == 'last mix' for r in y)); finding('glass_y differs by at most 3 ULP', all(r['ulp'] <= 3 for r in y))
    finding('with the same rounding in the last mix C2 equals F (fused, plain)', g('F+fused', 'x-+fused', 'fma')['diff'] == 0 and g('F+plain', 'x-+plain', 'fma')['diff'] == 0)
    finding('only trim, the step with the early return, differs', g('F', 'x-trim', 'fma')['diff'] > 0 and all(g('F', 'x-' + k, 'fma')['diff'] == 0 for k in ('sky', 'wall', 'sea')))
    print('INFO null control C2n against F:', g('F', 'n-', 'fma')['diff'], 'cases; C2 against C2n:', g('n-', 'x-', 'fma')['diff'])
    finding('every difference above 1e-5 has a wall blue from the height bits', all((r['wall_blue'] or 0) > 1e5 for r in big)); r = g('F', 'x-', 'fma', 'real'); finding(f'with colours in 0..1 the worst difference is {r["worst"]}, below 1e-5, and no tone-mapped byte moves', r['worst'] < 1e-5 and r['tone_byte'] == 0 and r['tone_srgb_byte'] == 0)
    (OUT / 'summary.json').write_text(json.dumps({'runs': {'/'.join(x or 'off' for x in p): {k: v for k, v in r.items() if k != 'data'} for p, r in R.items()}, 'failed_controls': fails, 'open': open_}, indent=1) + '\n')
    print('\nCONTROLS FAILED: ' + '; '.join(fails) if fails else '\nP1 OPEN: ' + '; '.join(open_) if open_ else '\nP1 CONFIRMED ON THE CPU: rounding of the last mix, no limit crossed'); return 1 if fails else 2 if open_ else 0


if __name__ == '__main__':
    if sys.argv[1:] == ['--static']: static(); sys.exit()
    sys.exit(main())
