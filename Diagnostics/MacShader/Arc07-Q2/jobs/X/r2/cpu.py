"""CPU only, MAIN THREAD runs it in its own compile slot:  python3 -B cpu.py <0|1>  -> cpu-<period>.json
The two periods are separate processes and may run side by side.
Each period: frozen F of that period against every resolve and every forward control, float bit for bit, on the X2 round-1
inputs. The MSL text itself is compiled as C++ (always_inline kept). `cpu.py text` writes the C++ of both periods and compiles nothing.
Limits: this checks the data path and the removed branches, not Apple's compiler. shade() is an invented depth map that
depends on coordinate, reference and level. It proves the level argument is wired at all four sites. It does not model how
a real one-level map is filtered."""
import importlib.util, json, os, re, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
sys.dont_write_bytecode = True
if not __debug__: raise RuntimeError('assertions required')
H = Path(__file__).resolve().parent; T = H/'tmp/cpu'; T.mkdir(parents=True, exist_ok=True)
os.environ['TMPDIR'] = str(H/'tmp')
X = Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/X2')     # read only
def load(name, path):
    s = importlib.util.spec_from_file_location(name, path); m = importlib.util.module_from_spec(s); s.loader.exec_module(m); return m
G = load('xr2_gen', H/'gen.py'); sys.path.insert(0, str(X)); cpp = load('x2_gen', X/'gen.py').cpp
once, sha = G.once, G.sha
PERIOD = ['daylight', 'clear_dusk']
SITES = ['district_depth.sample_compare(shadow_sampler,', 'shadow_tex.sample_compare(shadow_sampler, uv_13',
         'shadow_tex.sample_compare(shadow_sampler, tap', 'leafDepth.sample_compare(shadow_sampler,']
SITE = ['district', 'flight_one', 'flight_disc', 'canopy']

# ---- MSL text to C++
def closure(lib, roots):
    fns = {m[1]: lib[slice(*G.body(lib, m[1]))] for m in G.FN.finditer(lib)}; seen, todo = set(), list(roots)
    while todo:
        n = todo.pop()
        if n not in seen: seen.add(n); todo += [w for w in set(re.findall(r'\b(\w+)\(', fns[n])) if w in fns]
    return [n for n in fns if n in seen], fns
def bodies(lib, roots):
    names, fns = closure(lib, roots)
    return names, re.sub(r'#define LOOP_IS_BOUNDED.*\n', '', '\n'.join(fns[n] for n in names))
def marked(s):
    for i, n in enumerate(SITES): s = once(s, n, n.replace('(shadow_sampler', f'(site({i},shadow_sampler)'))
    return s
def renamed(s, names, tag):
    return re.sub(r'(?<![\w:.])(' + '|'.join(names) + r')\(', lambda m: m[1] + tag + '(', s)
def plain(s): return re.sub(r'^(fragment|vertex) ', 'inline ', re.sub(r'\s*\[\[[^\]]*\]\]', '', s), flags=re.M)
def reference(pilot):
    """F's own closure and the original store and resolve of one period."""
    lib, tail = pilot.split(G.SPLIT); _, body = bodies(lib, ['f1_landscape', 'unpack_survey', 'place'])
    head = lib[lib.index('struct _mslBufferSizes'):lib.index('\nmetal::float3 packet(')]
    io = lib[lib.index('struct facade_fsInput'):lib.index('fragment facade_fsOutput facade_fs(')]
    tail = tail[:tail.index('\n// F opaque fragments with every attachment written\n')]
    f1 = 'struct F1Surface {\n    metal::float4 color;\n    bool complete;\n};\n#define LOOP_IS_BOUNDED {}\n'
    i = tail.index('// X2 · single-pass deferred facade')
    return marked(cpp(head + f1 + body + '\n' + tail[:i] + plain(io + tail[i:])))
def arm(resolve, forward):
    """The resolve library and the forward library of one arm, renamed so that they live next to the reference."""
    lib, tail = resolve.split(G.SPLIT); land = tail[slice(*G.body(tail, 'x2_landscape'))]
    names, body = bodies(lib + land, ['x2_landscape'])
    entry = re.search(r'(?ms)^fragment facade_fsOutput x2_resolve60\w*\(.*?^\}\n', tail)[0]
    entry = re.sub(r'x2_resolve60\w*\(', 'arm_resolve(', entry, count=1).replace('X2_LIGHT(', 'ARM_LIGHT(')
    macro = re.search(r'(?m)^#define X2_LIGHT\(.*\n', tail)[0].replace('X2_LIGHT(', 'ARM_LIGHT(')
    x = marked(cpp(renamed(body, names, '_x'))) + renamed(cpp(macro), names, '_x') + cpp(plain(entry))
    names, body = bodies(forward, ['f1_landscape'])
    return x + marked(cpp(renamed(body, names, '_f')))

# ---- harness: the X2 round-1 one, with real compare counts and chosen uniforms
shim = (X/'cpu/shim.h').read_text()
shim = once(shim, 'struct Count{long tex=0,ray=0;} count;', 'struct Count{long tex=0,ray=0,at[4]={},imp=0;} count;\n'
  'inline float shade(float2 u,float z,float l){float v=::sinf(u.x*37.f+l*2.f)*::cosf(u.y*29.f)+::sinf(z*41.f);return .5f+.5f*::sinf(v*3.f);}')
shim = once(shim, 'template<class T,access A> struct texture2d{', 'inline sampler site(int i,sampler s){count.at[i]++;return s;}\ntemplate<class T,access A> struct texture2d{')
shim = once(shim, 'float sample_compare(sampler,float2,float)const{count.tex++;return 1.f;}',
  'float sample_compare(sampler,float2 u,float z)const{count.tex++;count.imp++;return shade(u,z,0.f);}\n'
  ' float sample_compare(sampler,float2 u,float z,level l)const{count.tex++;return shade(u,z,l.l);}')
main = (X/'cpu/main.cpp').read_text()
main = once(main, '#include "../tmp/f_cpu.inc"', 'using metal::site;\n#include REF\n#include ARM')
main = once(main, 's.ray+=c[i].ray;}', 's.ray+=c[i].ray;s.imp+=c[i].imp;for(int k=0;k<4;k++)s.at[k]+=c[i].at[k];}')
# argv: in out optics.x near optics.y sun.w(-1 keeps the input) turn(-1 keeps the input, else wall pair j gets material (j+turn)%69)
main = once(main, 'bool rt=c<4||atoi(v[3]);', 'if(c!=8)return 3;int turn=atoi(v[7]);if(turn>=0)for(int j=0;j<h.T;j++)if(T[j].kind)for(int i=0;i<3;i++)T[j].paint[i][3]=float((j/2+turn)%69);')
main = once(main, 'g.optics=mkfloat4(rt?1:0,1,0,0);', 'g.optics=mkfloat4(float(atof(v[3])),float(atof(v[5])),0,0);if(atof(v[6])>=0)g.sun.w=float(atof(v[6]));')
main = once(main, 'g.leaf_center=mkfloat4(1e6f,0,1e6f,0);', 'g.leaf_center=mkfloat4(0,0,0,0);\n'
  '  // move the eye-relative frame next to the aircraft so its shadow cone meets the walls\n'
  '  if(atoi(v[4])){float3 a=mkfloat3(h.eye[0],h.eye[1],h.eye[2]);int j=h.T/2;for(int k=0;k<3;k++)a[k]=(T[j].p[0][k]+T[j].p[1][k]+T[j].p[2][k])/3;'
  'for(auto&t:T)for(int i=0;i<3;i++)for(int k=0;k<3;k++)t.p[i][k]-=a[k];for(int k=0;k<3;k++){h.eye[k]-=a[k];g.eye[k]-=a[k];h.origin[k]+=a[k];g.origin[k]+=a[k];}}')
i = main.index('  FILE*out=fopen(v[2],"wb");')
main = main[:i] + r'''  std::vector<float4> base(N,mkfloat4(0)),res(N,mkfloat4(0)),fwd(N,mkfloat4(0));
  auto screen=[&](auto fn,std::vector<float4>&l){return par(H,[&](int y){for(int x=0;x<W;x++){int i=y*W+x;if(sten[i]!=1)continue;X2Screen s{mkfloat4(x+h.cx+.5f,y+h.cy+.5f,0,1)};l[i]=fn(i,s);}});};
  Count q0=screen([&](int i,X2Screen s){return x2_resolve60(s,A[i],g,RES).member_50;},base);
  Count q1=screen([&](int i,X2Screen s){return arm_resolve(s,A[i],g,RES).member_50;},res);
  Count q2=par(H,[&](int y){for(int x=0;x<W;x++)pixel(y*W+x,[&](Lane&a,const Tri&){Surface s=x2_surface(a.v,a.pos);fwd[y*W+x]=f1_landscape_f(s,g,RES);});});
  std::vector<unsigned char> m(N);for(int i=0;i<N;i++)m[i]=own[i]>=0&&sten[i]==1;
  FILE*k=fopen(v[2],"wb");for(auto*p:{&Fl,&base,&res,&fwd})fwrite(p->data(),16,N,k);fwrite(m.data(),1,N,k);fclose(k);
  auto say=[&](const char*n,Count q,const char*e){printf("\"%s\":{\"sites\":[%ld,%ld,%ld,%ld],\"implicit\":%ld,\"tex\":%ld,\"ray\":%ld}%s",n,q.at[0],q.at[1],q.at[2],q.at[3],q.imp,q.tex,q.ray,e);};
  std::vector<char> tag(69,0);for(int i=0;i<N;i++)if(m[i]){int t=int(lrintf(T[own[i]].paint[0][3]));if(t>=0&&t<69)tag[t]=1;}
  printf("{\"tags\":[");bool first=true;for(int t=0;t<69;t++)if(tag[t]){printf(first?"%d":",%d",t);first=false;}printf("],");say("F",cf,",");say("base",q0,",");say("resolve",q1,",");say("forward",q2,"}\n");}
'''

# ---- arms
P = [(G.A/'pilot231.metal').read_text(), (H/'host/pilot231_clear_dusk.metal').read_text()]
R1 = [(G.A/'xresolve_r1.metal').read_text(), (H/'host/xresolve_r1_clear_dusk.metal').read_text()]
R2 = [(H/f'host/xresolve_r2{s}.metal').read_text() for s in ('', '_clear_dusk')]
FW = {k: [(H/f'forward/{k}/{p}.metal').read_text() for p in PERIOD] for k in ('null', 'r1', 'r2')}
def negatives(p):
    """Planted faults in the R2 resolve. Each must change at least one pixel."""
    t, o = R2[p], {}
    for i, n in enumerate(SITE):
        a = G.COMPARES[i][:-1]; b = a + ', metal::level(0.0))'
        o['bad_level_' + n] = once(t, b, a + ', metal::level(1.0))')
        o['bad_depth_' + n] = once(t, b, a + ' + 0.01, metal::level(0.0))')
    o['bad_part'] = once(t, 'q.b.xyz, 3.5, metal::float2(0.0) };', 'q.b.xyz, 1.0, metal::float2(0.0) };')
    o['bad_complete'] = once(t, 'if (!(valueF1.complete)) {', 'if (valueF1.complete) {')
    o['bad_no_ground'] = once(t, 'if (!(valueF1.complete)) {', 'if (false) {')
    o['bad_no_fog'] = once(t, 'metal::float3 _e3051 = fog(lit_9' + G.FOG, 'metal::float3 _e3051 = lit_9;\n')
    o['bad_sky'] = once(t, 'metal::float3 _e28 = x2_sky;', 'metal::float3 _e28 = metal::float3(0.0);')
    e = [m.start() for m in re.finditer(r', 0\.0\), true \};\n', t)]; assert len(e) == 9
    for i, k in enumerate(e): o[f'exit_{i}'] = t[:k] + t[k:].replace('true', 'false', 1)
    return o
ARMS = []
for p in (0, 1):
    N = negatives(p); assert not p or all(N[k] == G.dusk(v) for k, v in negatives(0).items())
    if p: N = {k: N[k] for k in ('bad_part', 'bad_complete', 'bad_no_fog', 'bad_sky')}
    ARMS += [(p, 'base', P[p], FW['null'][p]), (p, 'r1', R1[p], FW['r1'][p]), (p, 'r2', R2[p], FW['r2'][p]), (p, 'other_period', R2[1-p], FW['r2'][1-p])]
    ARMS += [(p, n, t, FW['r2'][p]) for n, t in N.items()]
assert sys.argv[1:] in (['0'], ['1'], ['text']), __doc__
T = T/sys.argv[1]; T.mkdir(exist_ok=True)
(T/'shim.h').write_text(shim); (T/'main.cpp').write_text(main)
for p in (0, 1): (T/f'ref{p}.inc').write_text(reference(P[p]))
for p, n, r, f in ARMS: (T/f'{p}-{n}.inc').write_text(arm(r, f))
print('text', len(ARMS), 'arms')
if sys.argv[1:] == ['text']: raise SystemExit
p = int(sys.argv[1]); ARMS = [a for a in ARMS if a[0] == p]

import numpy as np
def build(a):
    p, n = a[:2]
    subprocess.run(['clang++', '-std=c++20', '-O2', '-ffp-contract=off', '-w', f'-DREF="ref{p}.inc"', f'-DARM="{p}-{n}.inc"', f'-I{T}', str(T/'main.cpp'), '-o', str(T/f'{p}-{n}')], check=True)
with ThreadPoolExecutor(6) as e: list(e.map(build, ARMS))
# input, optics.x, near, optics.y, turn. Mac desktop has optics.y = 0. The two 1 cases are the mobile value.
SCENES = [(c, 1, 0, 0, -1) for c in ('x1-day', 'synthetic-day', 'synthetic-lowsun', 'synthetic-delete', 'synthetic-recolour', 'synthetic-move')]
SCENES += [('x1-day', 0, 0, 0, -1), ('synthetic-day', 0, 0, 0, -1), ('synthetic-day', 1, 1, 0, -1), ('synthetic-lowsun', 1, 1, 0, -1), ('synthetic-day', -1, 1, 0, -1), ('x1-day', 1, 1, 0, -1)]
SCENES += [('x1-day', 1, 0, 1, -1), ('synthetic-day', 1, 1, 1, -1)]
SCENES += [('synthetic-day', 1, near, 0, turn) for turn in (0, 17, 34, 51) for near in (0, 1)]     # all 69 material ids, mixed
def run(job):
    n, j = job; c, ox, near, oy, turn = SCENES[j]; o = T/f'{n}-{j}.f32'
    r = subprocess.run([str(T/f'{p}-{n}'), str(X/f'tmp/{c}.bin'), str(o), str(ox), str(near), str(oy), '0.24' if p else '-1', str(turn)], check=True, capture_output=True, text=True)
    b = o.read_bytes(); o.unlink(); k = len(b)//65; a = np.frombuffer(b, '<u4', k*16).reshape(4, k, 4); m = np.frombuffer(b, 'u1', k, k*64) == 1
    assert m.any(); d = lambda i: int((a[0][m] != a[i][m]).any(1).sum())
    return dict(pixels=int(m.sum()), base=d(1), resolve=d(2), forward=d(3)), json.loads(r.stdout)
jobs = [(a[1], j) for a in ARMS for j in range(len(SCENES))]
with ThreadPoolExecutor(3) as e: R = dict(zip(jobs, e.map(run, jobs)))
out = dict(period=PERIOD[p], cases=[], negatives={}, unexercised=[]); seen = [0]*4; saved = 0; tags = set()
for j, s in enumerate(SCENES):
    F = R['base', j][1]['F']
    for n in ('base', 'r1', 'r2'):
        d, q = R[n, j]
        assert d['base'] == d['resolve'] == d['forward'] == 0, (s, n, d)
        assert q['F'] == F and F['implicit'] == sum(F['sites']) and q['base'] == F, (s, n)
        for k in ('resolve', 'forward'):
            assert q[k]['ray'] == F['ray'] and q[k]['sites'] == F['sites'], (s, n, k)          # no ray and no shadow read lost
            assert q[k]['implicit'] == (F['implicit'] if n == 'base' else 0), (s, n, k)
            assert q[k]['tex'] <= F['tex'] if n == 'r2' else q[k]['tex'] == F['tex'], (s, n, k)
    seen = [a+b for a, b in zip(seen, F['sites'])]; saved += F['tex'] - q['resolve']['tex']; tags |= set(q['tags'])
    out['cases'].append(dict(scene=s, pixels=d['pixels'], F_tex=F['tex'], r2_tex=q['resolve']['tex'], ray=F['ray']))
out.update(site_calls=dict(zip(SITE, seen)), texture_reads_saved_by_r2=saved, materials_seen=len(tags))
for _, n, *_ in ARMS:
    if n in ('base', 'r1', 'r2'): continue
    out['negatives'][n] = hit = sum(R[n, j][0]['resolve'] for j in range(len(SCENES)))
    if n.startswith('exit_') and not hit: out['unexercised'].append(n)
(H/f'cpu-{p}.json').write_text(json.dumps(out, indent=1) + '\n')          # on disk before the verdict
print(json.dumps({k: v for k, v in out.items() if k != 'cases'}, indent=1))
assert all(seen), 'a compare site was never exercised'
assert saved > 0, 'the shared window sky was never exercised'
assert len(tags) == 69, ('materials never visible', sorted(set(range(69)) - tags))
for n, hit in out['negatives'].items():
    if n == 'other_period' and p == 1: assert hit == 0      # at sun.w 0.24 the day library equals dusk: only digests can tell
    elif not n.startswith('exit_'): assert hit > 0, (n, 'planted fault was not seen')
print('cpu ok', PERIOD[p])
