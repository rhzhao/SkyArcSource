"""CPU comparison of real shader source, F against every r2 arm, its null control and mutants. Reads frozen F and r2/gen.py, writes here only.
Textures and hits are mocked, so this says nothing about hardware traversal, Metal rounding or speed.
cpu.py [cases per tag]     cpu.py --port   writes the C++ text only and compiles nothing"""
import hashlib, json, re, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
sys.dont_write_bytecode = True
H = Path(__file__).resolve().parent; R = H.parent / 'r2'
GEN = 'b9af203670dff48e8ad5e35f68d8d36370b9d62109c8b4853fefb19e0bd30d60'
if hashlib.sha256((R / 'gen.py').read_bytes()).hexdigest() != GEN: raise SystemExit('r2/gen.py is not the frozen one')
sys.path.insert(0, str(R))
import gen, cross
T = H / 'tmp/cpu'
LEAF = ('airHit', 'nativeAny', 'nativeHit', 'reflectedHit', 'reliefHit', 'reliefAny'); REFLECT, SHADOW = (0, 3, 4), (1, 2, 5)
FN = re.compile(r'(?m)^(?:__attribute__\(\(noinline\)\) |inline )?[\w:]+\s+(\w+)\s*\([^{};]*\)\s*\{')
ROOTS = ('f1_landscape', 'building_light', 'terrainReturn', 'facade_glass')
MAIN = r'''
Out run(const In&q){
 static metal::float4 buf[768*768+20480]; static bool init=false; if(!init){init=true;for(int i=0;i<768*768+20480;i++){float v[1]={(float)i};float h=hashf(v,1,5);buf[i]=metal::float4{0,0,(float)((400|(500<<12))),0};buf[i].x=h;buf[i].y=0; if(i>=589824){buf[i].x=buf[i].y=h<.5f?-99.f:900.f;} if(i<18)buf[i]=metal::float4{i%2?20.f:-20.f,i%2?20.f:-20.f,i%2?20.f:-20.f,1.f};else if(i<4096)buf[i].w=(float)((int)(h*65535.f)|((3+(i%6))<<16));}}
 const type_15&B=*(const type_15*)buf; _mslBufferSizes z={1u<<24,1u<<24,1u<<24};
 metal::texture2d<float> n{1},h{2},tw{3},sv{4},rm{5};metal::depth2d<float> sh{6},dd{7},lf{8};metal::sampler s;
 Globals g; memset(&g,0,sizeof g);
 g.sun=q.sun;g.origin=q.origin;g.eye=q.eye;g.optics=metal::float4{q.optics_x,1,0,0};g.climate.x=q.climate;g.atmosphere.x=q.fogr;g.flap.w=q.flap;g.canopy_origin.z=q.canopy;g.seat.z=q.seat;
 for(int i=0;i<4;i++){g.body[i]=metal::float4{0,0,0,0};g.body[i][i]=1;g.light[i]=g.body[i]*.02f;g.vp[i]=g.body[i];g.inv[i]=g.body[i];g.district[i]=g.body[i];}
 g.leaf_center=metal::float4{0,0,0,0};g.canopy_origin.x=16384.f+589824.f;g_salt=q.salt;g_fix=q.fix;g_bits=q.bits;g_nosun=q.nosun;g_night=q.night;metal::ddx=q.dx;metal::ddy=q.dy;
 tally=Tally{};memset(leafc,0,sizeof leafc);Out o;
 if(q.mode==1){metal::float3 r=building_light(q.ho,q.hr,CityHit{q.hd,{},q.hf,q.hc},q.hfp,q.hdist,g,n,s,tw);o.c=metal::float4{r.x,r.y,r.z,0};}
 else if(q.mode==2){Bounce b=terrainReturn(q.ho,q.hr,q.hd,q.flag,g,n,s,h,rm);o.c=metal::float4{b.rgb.x,b.rgb.y,b.rgb.z,b.weight};}
 else if(q.mode==3){metal::float3 t=q.hc.xyz;metal::float3 r=facade_glass(q.ho,q.hf,t,q.hd,q.hfp,q.flag,g,n,s,h,tw,B,0,0,B,0,rm,z);o.c=metal::float4{r.x,r.y,r.z,0};}
 else{Surface f; memset(&f,0,sizeof f);f.p=q.p-q.origin.xyz;f.n=q.n;f.paint=q.paint;f.local=q.p-q.eye.xyz-q.origin.xyz;f.part=q.part;o.c=f1_landscape(f,g,n,s,h,tw,sh,s,sv,dd,B,0,0,B,0,rm,B,lf,z);}
 o.t=tally;memcpy(o.l,leafc,sizeof leafc);return o;}
'''


def one(s, a, b):
    if s.count(a) != 1: raise ValueError((a, s.count(a)))
    return s.replace(a, b)


def port(s):
    """MSL text to C++: reachable functions only, hardware leaves replaced by a deterministic hit that also hashes its ray."""
    for name, live in (('period_has', '(bit & g_bits) != 0u'), ('no_direct_sun', 'g_nosun'), ('at_night', 'g_night')):
        a, b = gen.span(s, f'bool {name}(\n'); s = s[:a] + one(s[a:b], 'return false;', f'return {live};') + s[b:]
    s = re.sub(r'//[^\n]*', '', s)
    for x in ('#include <metal_raytracing>', '#include <metal_stdlib>', '#include <simd/simd.h>', 'using metal::uint;'): s = s.replace(x, '')
    s = s[:re.search(r'(?m)^struct \w+(?:Input|Output) \{|^(?:vertex|fragment|kernel) ', s).start()]
    at = {m[1]: (m.start(), s.find('\n}\n', m.start()) + 3) for m in FN.finditer(s)}
    seen, todo = set(), list(ROOTS)
    while todo:
        k = todo.pop()
        if k in seen: continue
        seen.add(k); a, b = at[k]; todo += [f for f in re.findall(r'(?<![:.\w])(\w+)\s*\(', s[a:b]) if f in at]
    for k, (a, b) in sorted(at.items(), key=lambda x: -x[1][0]):
        if k not in seen: s = s[:a] + s[b:]
    leaves = set()
    for m in reversed(list(FN.finditer(s))):
        e = s.find('\n}\n', m.start()); body = s[m.end():e]
        if 'intersector<' not in body and 'intersection_query<' not in body: continue
        o, d, far, near = re.findall(r'(\w+)\s*(?:,|\n\))', s[m.start():m.end()])[:4]; i = LEAF.index(m[1]); leaves.add(i)
        kind = 'shadow_ray' if i in SHADOW else 'reflect_ray'
        s = s[:m.end()] + f'\n leafc[{i}]++;if(g_miss)return mk_float2({far},-1.f);tally.{kind}++; float v[8]={{{o}.x,{o}.y,{o}.z,{d}.x,{d}.y,{d}.z,{far},g_salt}};float h=hashf(v,8,77u);' \
            f'{{float q[9];memcpy(q,v,32);q[8]={near};tally.trace=tally.trace*16777619u^(unsigned)(hashf(q,9,99u)*16777216.f)^{i + 1}u;}}' \
            f'if(h<.45f)return mk_float2({far},-1.f);float t=hashf(v,8,78u);return mk_float2(metal::mix({near},{far},t*t),floorf(h*900.f));' + s[e:]
    if leaves != set(range(6)): raise ValueError(f'ray leaves {leaves}')
    s = s.replace('metal::raytracing::primitive_acceleration_structure', 'int')
    for f, c in (('window_sky', 'sky'), ('sky_from', 'skyfrom'), ('slope_albedo', 'albedo')):
        m = list(re.finditer(r'metal::float3 ' + f + r'\([^{}]*\{', s))
        if len(m) != 1: raise ValueError(f)
        s = s[:m[0].end()] + f' tally.{c}++;' + s[m[0].end():]
    s = re.sub(r'(?<![\w.])(\d+\.\d*(?:[eE][-+]?\d+)?|\.\d+)(?![\w.])', r'\1f', s)
    s = re.sub(r'static_cast<metal::(\w+)>\(', r'metal::mk_\1(', s)
    return re.sub(r'metal::((?:float|int|uint)[234])\(', r'metal::mk_\1(', s)


def unit(text, ns, role):
    body = re.sub(r'(?<![\w.:>])mk_(\w+)\(', r'metal::mk_\1(', port(text))
    return f'#include "host.h"\nnamespace {ns}{{using metal::operator*;\n{body}{MAIN}}}\nOut {role}(const In&q){{return {ns}::run(q);}}\n'


GLASS, PANE, REST = (32, 37, 59, 63), (32, 63), (0, 1, 2, 3, 4, 5, 31, 33, 40, 43, 46, 48, 49, 54, 58, 60, 65, 66)
SETS = {k: GLASS for k in ('glass', 'glint', 'wide', 'ridge', 'sentinel', 'period')} | {'fp': PANE, 'rest': REST} | {k: (32,) * 8 for k in ('glass_y', 'glass_ulp', 'wall', 'wall_edge', 'wall_period', 'sea')}
ALL, PERIOD = [k for k in SETS if 'period' not in k], ['period', 'wall_period']
SEEN = {'': ALL + PERIOD, 'sky': ['glass', 'ridge', 'glass_y', 'glass_ulp', 'period'], 'trim': ['glint', 'fp', 'glass_y', 'glass_ulp', 'period'], 'wall': ['glass', 'wall', 'wall_edge', 'wall_period'],
        'sea': ['wide', 'rest', 'sea', 'period'], 'pave': ['glass', 'wide', 'sea'], 'lobe': ['glass', 'wall', 'wall_edge', 'wall_period'], 'help': ['glass', 'rest', 'glass_y']}
# name: steps, limits, text edit, set, what must show up
GUARD = 'if ((at_night(g) || sunset(g)) || afterglow(g)) {'; HELPER = 'if (metal::simd_is_helper_thread() &&'
MUT = {'sky_early': (('sky',), {'SKY': '0.03'}, None, 'glass_y', 'diff'), 'ridge_lost': (('sky',), {}, ('if (q2c_ridge || ', 'if ('), 'ridge', 'diff'),
       'gloss_y': (('trim',), {'SKY': '0.05'}, None, 'glint', 'diff'), 'gloss_face': (('trim',), {'GLOSS': '0.5'}, None, 'glint', 'diff'), 'joint_near': (('trim',), {'JOINT': '0.2'}, None, 'fp', 'diff'),
       'glaze_wide': (('wall',), {'GLAZE': '0.3'}, None, 'wall', 'diff'), 'dome_wide': (('wall',), {'DOME': '0.25'}, None, 'wall_edge', 'diff'), 'sun_wide': (('wall',), {'SUN': '0.6'}, None, 'wall_edge', 'diff'),
       'guard_lost': (('wall',), {}, (GUARD, 'if (false) {'), 'wall_period', 'diff'), 'sea_wide': (('sea',), {'SEA': '5.0'}, None, 'sea', 'diff'),
       'pave_wide': (('sea', 'pave'), {'PAVE': '0.2'}, None, 'sea', 'large'), 'lobe3': (('wall', 'lobe'), {'L3': '0.95'}, None, 'wall_edge', 'diff'), 'lobe4': (('wall', 'lobe'), {'L4': '0.995'}, None, 'wall_edge', 'diff'),
       'help_inverted': (('help',), {}, (HELPER, HELPER.replace('metal', '!metal')), 'glass', 'diff'),
       'ray_bias': (gen.MAIN, {}, ('reflectedHit(p_17, ray_3, limit_2, 0.11, nativeScene)', 'reflectedHit(p_17, ray_3, limit_2, 0.12, nativeScene)'), 'glass', 'trace'),
       'ray_lost': (gen.MAIN, {}, ('_e72.y >= 0.0) && (!(water_1)', '_e72.y >= 0.0) && ((_e72.x < 900.0) && !(water_1)'), 'glass', 'diff'),
       'nan': (('trim',), {}, ('float gloss_1 = 0.0;', 'float gloss_1 = 0.0 / 0.0;'), 'glass_y', 'nan')}
FLAGS = {'': '-ffp-contract=off', 'fma': '-ffp-contract=fast'}


def texts():
    """(library, unit) -> MSL text. Units: F, x-<arm>, n-<arm>, m-<mutant>."""
    out = {}
    for lib in gen.PIN:
        f = gen.frozen(lib); out[lib, 'F'] = f
        for a, st in gen.ARMS.items(): out[lib, 'x-' + a], out[lib, 'n-' + a] = gen.transform(f, lib, st), gen.transform(f, lib, st, True)
        for k, (st, lim, ed, *_) in MUT.items():
            s = gen.transform(f, lib, st, limit=lim); out[lib, 'm-' + k] = one(s, *ed) if ed else s
            if out[lib, 'm-' + k] == gen.transform(f, lib, st): raise ValueError(f'{k} changes nothing')
    return out


def judge(k, st, r, helper):
    """Empty string if the result is what this kind of run must give."""
    if 'error' in r: return r['error']                      # a run that broke is never a pass, for a mutant either
    F, X = r['F'], r['X']; bad = []; kind, name = k.split('-', 1) if '-' in k else (k, '')
    worse = r['nonfinite'][1] > r['nonfinite'][0]           # F and the candidate are both tested
    if r['nonfinite'][0] == r['cases']: bad.append('F never finite')
    if st == 'glass_ulp' and not all(r['edge']): bad.append('limit not hit on both sides')
    if kind == 'm':
        want = MUT[name][4]; hit = {'diff': r['diff'], 'trace': r['trace'], 'large': r['worst'] > 1e-3, 'nan': worse}[want]
        return ' '.join(bad + ([] if hit else [f'{want} not detected']))
    if worse or r['lost']: bad.append('candidate not finite')
    work = ('pow', 'sample', 'read', 'albedo')
    if helper:
        if any(F['leaf'][i] != X['leaf'][i] for i in SHADOW): bad.append('shadow rays')
        if kind == 'x' and (any(X['leaf'][i] for i in REFLECT) or not all(F['leaf'][i] for i in REFLECT)): bad.append('helper still reflects')
        if kind == 'n' and (r['diff'] or r['trace'] or any(X[w] < F[w] for w in work)): bad.append('null helper skipped')
        return ' '.join(bad)
    if r['trace'] or F['leaf'] != X['leaf']: bad.append('rays')
    if kind == 'n' and any(X[w] < F[w] for w in work): bad.append('null skipped work')
    if kind == 'x' and any(X[w] > F[w] for w in work): bad.append('more work than F')
    if kind == 'x' and name == 'pave':
        if r['worst'] > 1e-6: bad.append('worst')
    elif r['diff']: bad.append('diff')
    return ' '.join(bad)


SAVES = {'sky': ('glass_y', 'sky_from'), 'trim': ('glass_y', 'pow'), 'wall': ('wall', 'pow'), 'sea': ('sea', 'read'), 'pave': ('sea', 'sample'), 'lobe': ('wall', 'pow')}


def plan():
    """(library, unit, flags, set, helper). Runs with flags are for information only."""
    runs = []
    for lib in gen.PIN:
        for a in gen.ARMS:
            for s in SEEN[a]: runs.append((lib, 'x-' + a, '', s, 0)); runs.append((lib, 'n-' + a, '', s, 0))
        for k in 'xn': runs.append((lib, k + '-help', '', 'glass', 1))
        for k, m in MUT.items(): runs.append((lib, 'm-' + k, '', m[3], 0))
        for a in ('', 'lobe'):
            for s in ('glass', 'glass_y', 'wall', 'wall_edge'): runs.append((lib, 'x-' + a, 'fma', s, 0))
    return runs


def main(n):
    cross.check(sys.modules[__name__], (H / 'driver.cpp').read_text(), (H / 'host.h').read_text(), True)   # before any compiler starts
    T.mkdir(parents=True, exist_ok=True); src = texts(); cc = ['clang++', '-std=c++17', '-O1', '-w', '-I', str(H)]
    jobs = [(lib, k, '') for lib, k in src] + [(lib, k, 'fma') for lib in gen.PIN for k in ('F', 'x-', 'x-lobe')]
    def compile_(j):
        lib, k, fl = j; p = T / f'{lib}_{k}{fl}.cpp'; p.write_text(unit(src[lib, k], 'F' if k == 'F' else 'X', 'ref' if k == 'F' else 'alt'))
        subprocess.run(cc + [FLAGS[fl], '-c', str(p), '-o', str(p.with_suffix('.o'))], check=True)
    runs = plan()
    def go(r):
        lib, k, fl, s, helper = r
        a = [str(T / f'{lib}_{k}{fl}'), str(int(lib == 'clear_dusk')), str(n), s, str(helper), *map(str, SETS[s])]
        q = subprocess.run(a, capture_output=True, text=True)
        if q.returncode: return r, {'error': f'exit {q.returncode}: {q.stderr.strip()[-200:]}'}
        out = json.loads(q.stdout); want = n * len(SETS[s])
        return r, out if out['cases'] == want else {'error': f"{out['cases']} cases, not {want}"}
    with ThreadPoolExecutor(6) as p:
        subprocess.run(cc + [FLAGS[''], '-c', str(H / 'driver.cpp'), '-o', str(T / 'driver.o')], check=True); list(p.map(compile_, jobs))
        link = [j for j in jobs if j[1] != 'F']
        list(p.map(lambda j: subprocess.run(['clang++', str(T / 'driver.o'), str(T / f'{j[0]}_F{j[2]}.o'), str(T / f'{j[0]}_{j[1]}{j[2]}.o'), '-o', str(T / f'{j[0]}_{j[1]}{j[2]}')], check=True), link))
        out = list(p.map(go, runs))
    fails, book = 0, {}
    q = subprocess.run([str(T / 'daylight_x-'), '0', '1', 'no_such_set', '0', '32'], capture_output=True, text=True)
    ok = q.returncode == 2 and 'unknown set' in q.stderr; fails += not ok; print('PASS' if ok else 'FAIL', 'driver refuses an unknown set')
    for (lib, k, fl, s, helper), r in out:
        why = '' if fl else judge(k, s, r, helper)            # fma runs only show how much contraction moves; they decide nothing
        name = f"{lib}/{k}{'/' + fl if fl else ''}/{s}{'/helper' if helper else ''}"; book[name] = r | {'verdict': why or 'PASS'}; fails += bool(why)
        if 'error' in r: print('FAIL', name, r['error']); fails += bool(fl); continue      # judged runs are already counted
        print('INFO' if fl else 'FAIL' if why else 'PASS', name, 'cases', r['cases'], 'diff', r['diff'], 'trace', r['trace'], 'byte', r['byte'], 'worst', r['worst'], 'nonfinite', r['nonfinite'], 'lost', r['lost'], *(['edge', r['edge']] if s == 'glass_ulp' else []), why)
    for lib in gen.PIN:                                   # a step that skips nothing would pass everything above
        for a, (s, w) in SAVES.items():
            pair = book[f'{lib}/x-{a}/{s}'], book[f'{lib}/x-/{s}']
            if any('error' in x for x in pair): fails += 1; print('FAIL', f'{lib}/{a} saves {w}: run broke'); continue
            new = pair[0]['X'][w]; old = pair[1]['X' if a in gen.NEEDS else 'F'][w]; ok = new < old; fails += not ok
            print('PASS' if ok else 'FAIL', f'{lib}/{a} saves {w}:', old, '->', new)
    (H / 'cpu.json').write_text(json.dumps(book, indent=1) + '\n'); print('CPU ALL PASS' if not fails else f'CPU {fails} FAILED'); return fails


if __name__ == '__main__':
    if sys.argv[1:] == ['--port']:
        T.mkdir(parents=True, exist_ok=True)
        for (lib, k), s in texts().items(): (T / f'{lib}_{k}.cpp').write_text(unit(s, 'F' if k == 'F' else 'X', 'ref' if k == 'F' else 'alt'))
        print('ported', len(texts()), 'units, nothing compiled'); sys.exit()
    sys.exit(bool(main(int(sys.argv[1]) if len(sys.argv) > 1 else 6000)))
