"""CPU checks, two groups that pass or fail on their own. Replaces fix2/cpu.py. MAIN THREAD, own compile slot:
  python3 -B cpu.py resolve|forward <0|1>   -> cpu-<group>-<period>.json      0 daylight, 1 clear dusk
  python3 -B cpu.py text                    writes the C++ of all four and compiles nothing
Every arm runs next to frozen F of the same period on the X2 round-1 inputs and must match it float bit for bit.
resolve  G-buffer from the original store, then   base = original D (control)   r1 = X1   r2 = X2
forward  f1_landscape with live derivatives:      base = XI0 (control)          r1 = XI   r2 = XI2
other    r2 of the other period: a planted fault by day, provably equal at dusk
fault    r2 with 24 planted faults behind one switch. Switch off must equal F, every fault must show.
The shared window sky (r2 only) has its own gate:
  scenes 0-21 are the original ones. The camera looks down, so every pane reflects a ray with y <= -0.04 and facade_glass itself
  gives the sky weight 0. The original fault `sky` cannot show there. That miss is recorded, scene by scene, and must be explained
  by live == 0. Scenes 22-28 add upward rays: the same scene mirrored about the eye height, and the real x1-day camera with pane ids.
  same value  at every x2_glass call the received sky is compared bit for bit with a fresh window_sky of the glass's own arguments
  sky         0 instead of the sky      sky_ray  the sky of the opposite ray      sky_1pct  the right sky times 1.01
Limits: this checks the data path and the removed branches, not Apple's compiler. shade() is an invented depth map. It proves
the level argument is wired at all four sites. It does not model how a real one-level map is filtered."""
import importlib.util, json, os, re, subprocess, sys
import hashlib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
sys.dont_write_bytecode = True
if not __debug__: raise RuntimeError('assertions required')
H = Path(__file__).resolve().parent; R = H.parent/'r2'; (H/'tmp').mkdir(exist_ok=True)
JOBS = [(g, p) for g in ('resolve', 'forward') for p in (0, 1)]
assert sys.argv[1:] == ['text'] or (len(sys.argv) == 3 and (sys.argv[1], sys.argv[2]) in [(g, str(p)) for g, p in JOBS]), __doc__
os.environ['TMPDIR'] = str(H/'tmp')
X = Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/X2')     # read only
def load(name, path):
    s = importlib.util.spec_from_file_location(name, path); m = importlib.util.module_from_spec(s); s.loader.exec_module(m); return m
G = load('xr2_gen', R/'gen.py'); sys.path.insert(0, str(X)); cpp = load('x2_gen', X/'gen.py').cpp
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
def counted(s, name):
    """Count real executions of one function"""
    m = re.findall(rf'(?ms)^[\w:]+ {name}\(\n.*?^\) \{{\n', s); assert len(m) == 1, (name, len(m)); return once(s, m[0], m[0] + '    metal::count.sky++;\n')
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
    return counted(marked(cpp(head + f1 + body + '\n' + tail[:i] + plain(io + tail[i:]))), 'window_sky')
def arm(group, text):
    """The library of one arm, renamed so that it lives next to the reference."""
    if group == 'forward':
        names, body = bodies(text, ['f1_landscape']); return counted(marked(cpp(renamed(body, names, '_arm'))), 'window_sky_arm')
    lib, tail = text.split(G.SPLIT); land = tail[slice(*G.body(tail, 'x2_landscape'))]
    names, body = bodies(lib + land, ['x2_landscape'])
    entry = re.search(r'(?ms)^fragment facade_fsOutput x2_resolve60\w*\(.*?^\}\n', tail)[0]
    entry = re.sub(r'x2_resolve60\w*\(', 'arm_resolve(', entry, count=1).replace('X2_LIGHT(', 'ARM_LIGHT(')
    macro = re.search(r'(?m)^#define X2_LIGHT\(.*\n', tail)[0].replace('X2_LIGHT(', 'ARM_LIGHT(')
    return counted(marked(cpp(renamed(body, names, '_arm'))), 'window_sky_arm') + renamed(cpp(macro), names, '_arm') + cpp(plain(entry))

# ---- harness: the X2 round-1 one, with real compare counts and chosen uniforms
shim = (X/'cpu/shim.h').read_text()
shim = once(shim, 'struct Count{long tex=0,ray=0;} count;', 'struct Count{long tex=0,ray=0,at[4]={},imp=0,sky=0,glass=0,live=0,wrong=0;} count;\n'
  'inline float shade(float2 u,float z,float l){float v=::sinf(u.x*37.f+l*2.f)*::cosf(u.y*29.f)+::sinf(z*41.f);return .5f+.5f*::sinf(v*3.f);}')
shim = once(shim, 'template<class T,access A> struct texture2d{', 'inline sampler site(int i,sampler s){count.at[i]++;return s;}\ntemplate<class T,access A> struct texture2d{')
shim = once(shim, 'float sample_compare(sampler,float2,float)const{count.tex++;return 1.f;}',
  'float sample_compare(sampler,float2 u,float z)const{count.tex++;count.imp++;return shade(u,z,0.f);}\n'
  ' float sample_compare(sampler,float2 u,float z,level l)const{count.tex++;return shade(u,z,l.l);}')
main = (X/'cpu/main.cpp').read_text()
main = once(main, '#include "../tmp/f_cpu.inc"', 'using metal::site; static int x2_fault=0;\n#include REF\n#include ARM')
main = once(main, 's.ray+=c[i].ray;}', 's.ray+=c[i].ray;s.imp+=c[i].imp;s.sky+=c[i].sky;s.glass+=c[i].glass;s.live+=c[i].live;s.wrong+=c[i].wrong;for(int k=0;k<4;k++)s.at[k]+=c[i].at[k];}')
# argv: in out optics.x view(0 as recorded, 1 near the aircraft, 2 mirrored about the eye height) optics.y sun.w(-1 keeps the input) turn(-1 keeps the input, else wall pair j gets material (j+turn)%69) fault(0 none)
main = once(main, 'bool rt=c<4||atoi(v[3]);', 'if(c!=9)return 3;x2_fault=atoi(v[8]);int turn=atoi(v[7]);if(turn>=0)for(int j=0;j<h.T;j++)if(T[j].kind)for(int i=0;i<3;i++)T[j].paint[i][3]=float((j/2+turn)%69);\n'
  '  // a camera below the walls: the whole scene and the picture upside down. Swapping two corners keeps each normal on its own side\n'
  '  if(atoi(v[4])==2){for(auto&t:T){for(int i=0;i<3;i++){t.p[i][1]=2.f*h.eye[1]-t.p[i][1];t.n[i][1]=-t.n[i][1];t.xy[i][1]=h.H*256-t.xy[i][1];}'
  'std::swap(t.xy[1],t.xy[2]);std::swap(t.w[1],t.w[2]);std::swap(t.p[1],t.p[2]);std::swap(t.n[1],t.n[2]);std::swap(t.paint[1],t.paint[2]);}'
  'h.cy=h.fh-h.H-h.cy;h.right[1]=-h.right[1];h.look[1]=-h.look[1];h.up[0]=-h.up[0];h.up[2]=-h.up[2];}\n  ')
main = once(main, 'g.optics=mkfloat4(rt?1:0,1,0,0);', 'g.optics=mkfloat4(float(atof(v[3])),float(atof(v[5])),0,0);if(atof(v[6])>=0)g.sun.w=float(atof(v[6]));')
main = once(main, 'g.leaf_center=mkfloat4(1e6f,0,1e6f,0);', 'g.leaf_center=mkfloat4(0,0,0,0);\n'
  '  // move the eye-relative frame next to the aircraft so its shadow cone meets the walls\n'
  '  if(atoi(v[4])==1){float3 a=mkfloat3(h.eye[0],h.eye[1],h.eye[2]);int j=h.T/2;for(int k=0;k<3;k++)a[k]=(T[j].p[0][k]+T[j].p[1][k]+T[j].p[2][k])/3;'
  'for(auto&t:T)for(int i=0;i<3;i++)for(int k=0;k<3;k++)t.p[i][k]-=a[k];for(int k=0;k<3;k++){h.eye[k]-=a[k];g.eye[k]-=a[k];h.origin[k]+=a[k];g.origin[k]+=a[k];}}')
i = main.index('  auto screen=[&]('); assert main.count('  auto screen=[&](') == 1        # the old lambda goes with the rest: r2 kept it and declared a second one
main = main[:i] + r'''  std::vector<float4> got(N,mkfloat4(0));
#if GROUP==0
  Count q=par(H,[&](int y){for(int x=0;x<W;x++){int i=y*W+x;if(sten[i]!=1)continue;X2Screen s{mkfloat4(x+h.cx+.5f,y+h.cy+.5f,0,1)};got[i]=arm_resolve(s,A[i],g,RES).member_50;}});
#else
  Count q=par(H,[&](int y){for(int x=0;x<W;x++)pixel(y*W+x,[&](Lane&a,const Tri&){Surface s=x2_surface(a.v,a.pos);got[y*W+x]=f1_landscape_arm(s,g,RES);});});
#endif
  std::vector<unsigned char> m(N);for(int i=0;i<N;i++)m[i]=own[i]>=0&&sten[i]==1;
  FILE*k=fopen(v[2],"wb");if(!k)return 4;fwrite(Fl.data(),16,N,k);fwrite(got.data(),16,N,k);fwrite(m.data(),1,N,k);if(fclose(k))return 4;
  auto say=[&](const char*n,Count q,const char*e){printf("\"%s\":{\"sites\":[%ld,%ld,%ld,%ld],\"implicit\":%ld,\"tex\":%ld,\"ray\":%ld,\"sky\":%ld,\"glass\":%ld,\"live\":%ld,\"wrong\":%ld}%s",n,q.at[0],q.at[1],q.at[2],q.at[3],q.imp,q.tex,q.ray,q.sky,q.glass,q.live,q.wrong,e);};
  std::vector<char> tag(69,0);for(int i=0;i<N;i++)if(m[i]){int t=int(lrintf(T[own[i]].paint[0][3]));if(t>=0&&t<69)tag[t]=1;}
  printf("{\"tags\":[");bool first=true;for(int t=0;t<69;t++)if(tag[t]){printf(first?"%d":",%d",t);first=false;}printf("],");say("F",cf,",");say("arm",q,"}\n");}
'''
assert [main.count(f'auto {n}=') for n in ('screen', 'say', 'pixel')] == [0, 1, 1] and main.count('{') == main.count('}')

# ---- arms
P = [(G.A/'pilot231.metal').read_text(), (R/'host/pilot231_clear_dusk.metal').read_text()]
R1 = [(G.A/'xresolve_r1.metal').read_text(), (R/'host/xresolve_r1_clear_dusk.metal').read_text()]
R2 = [(R/f'host/xresolve_r2{s}.metal').read_text() for s in ('', '_clear_dusk')]
FW = {k: [(R/f'forward/{k}/{p}.metal').read_text() for p in PERIOD] for k in ('null', 'r1', 'r2')}
LIBS = dict(resolve=(P, R1, R2), forward=(FW['null'], FW['r1'], FW['r2']))
FAULTS = ['level_'+n for n in SITE] + ['depth_'+n for n in SITE] + ['complete', 'no_ground', 'no_fog', 'sky'] + [f'exit_{i}' for i in range(9)] + ['part', 'sky_ray', 'sky_1pct']
SKY = ['sky', 'sky_ray', 'sky_1pct']
def faulty(group, t):
    """r2 with every planted fault behind x2_fault. 0 leaves each expression at its own value."""
    f = lambda n: f'(x2_fault == {FAULTS.index(n)+1})'
    for i, n in enumerate(SITE):
        a = G.COMPARES[i][:-1]
        t = once(t, a + ', metal::level(0.0))', a + f' + ({f("depth_"+n)} ? 0.01 : 0.0), metal::level({f("level_"+n)} ? 1.0 : 0.0))')
    t = once(t, 'if (!(valueF1.complete)) {', f'if ((!(valueF1.complete) != {f("complete")}) && !{f("no_ground")}) {{')
    a = 'fog(lit_9' + G.FOG                                    # a forward library also keeps the unused old landscape() with the same line
    t = G.edit(t, ('x2' if group == 'resolve' else 'f1') + '_landscape', lambda b: once(b, 'metal::float3 _e3051 = ' + a, f'metal::float3 _e3051 = {f("no_fog")} ? lit_9 : {a}'))
    fresh = lambda ray: f'window_sky(p_41, {ray}, exposure_2, g, noise_tex, repeat_samp, twilight_map)'
    assert G.SKY_CALL.strip() == f'metal::float3 _e28 = {fresh("ray_9")};'      # what facade_glass itself evaluates
    t = once(t, '    metal::float3 _e28 = x2_sky;\n', f"""    metal::float3 _e28 = x2_sky;
    if {f("sky")} {{ _e28 = metal::float3(0.0); }}
    if {f("sky_ray")} {{ _e28 = {fresh("-(ray_9)")}; }}
    if {f("sky_1pct")} {{ _e28 = x2_sky * 1.01; }}
    {{
        const long x2_runs = metal::count.sky; const long x2_reads = metal::count.tex;
        const metal::float3 x2_again = {fresh("ray_9")};
        metal::count.sky = x2_runs; metal::count.tex = x2_reads;
        metal::count.glass++; metal::count.live += ray_9.y > -0.04; metal::count.wrong += memcmp(&x2_again, &_e28, 12) != 0;
    }}
""")
    e = t.split(', 0.0), true };\n'); assert len(e) == 10
    t = e[0] + ''.join(f', 0.0), !{f(f"exit_{i}")} }};\n' + x for i, x in enumerate(e[1:]))
    if group == 'resolve': t = once(t, 'q.b.xyz, 3.5, metal::float2(0.0) };', f'q.b.xyz, ({f("part")} ? 1.0f : 3.5f), metal::float2(0.0) }};')
    return t
def faults(group): return [n for n in FAULTS if group == 'resolve' or n != 'part']           # `part` is an edit of the resolve entry
def arms(group, p):
    base, r1, r2 = LIBS[group]
    return dict(base=base[p], r1=r1[p], r2=r2[p], other=r2[1-p], fault=faulty(group, r2[p]))
def write(group, p):
    T = H/f'tmp/cpu/{group}-{p}'; T.mkdir(parents=True, exist_ok=True)
    (T/'shim.h').write_text(shim); (T/'main.cpp').write_text(main); (T/'ref.inc').write_text(reference(P[p]))
    for n, t in arms(group, p).items(): (T/f'{n}.inc').write_text(arm(group, t))
    return T
if sys.argv[1:] == ['text']:
    for j in JOBS: print('text', write(*j))
    raise SystemExit
group, p = sys.argv[1], int(sys.argv[2]); T = write(group, p)

import numpy as np
# libm must be called, not folded at compile time: a folded sin or pow of a constant may round differently
STRICT = ['-ffp-contract=off', *(f'-fno-builtin-{f}' for f in ('sinf', 'cosf', 'expf', 'exp2f', 'powf', 'fmodf', 'atan2f'))]
def build(n):
    r = subprocess.run(['clang++', '-std=c++20', '-O2', *STRICT, '-w', '-ferror-limit=0', f'-DGROUP={int(group == "forward")}', '-DREF="ref.inc"', f'-DARM="{n}.inc"', f'-I{T}', str(T/'main.cpp'), '-o', str(T/n)], capture_output=True, text=True)
    (T/f'{n}.build.log').write_text(r.stderr); return n, r.returncode                  # one log per arm, never interleaved
with ThreadPoolExecutor(3) as e: failed = [n for n, c in e.map(build, arms(group, p)) if c]
if failed: raise SystemExit(f'did not compile: {failed}, see {T}/<arm>.build.log')
# input, optics.x, near, optics.y, turn. Mac desktop has optics.y = 0. The two 1 cases are the mobile value.
SCENES = [('synthetic-day', 1, near, 0, turn) for turn in (0, 17, 34, 51) for near in (0, 1)]      # all 69 material ids, mixed
SCENES += [('synthetic-day', 0, 0, 0, -1), ('synthetic-day', 1, 1, 0, -1), ('synthetic-lowsun', 1, 1, 0, -1), ('synthetic-day', -1, 1, 0, -1)]
SCENES += [(c, 1, 0, 0, -1) for c in ('synthetic-day', 'synthetic-lowsun', 'synthetic-delete', 'synthetic-recolour', 'synthetic-move', 'x1-day')]
SCENES += [('x1-day', 0, 0, 0, -1), ('x1-day', 1, 1, 0, -1), ('x1-day', 1, 0, 1, -1), ('synthetic-day', 1, 1, 1, -1)]
ORIGINAL = len(SCENES); assert ORIGINAL == 22
SCENES += [('synthetic-day', 1, 2, 0, turn) for turn in (0, 17, 34, 51)] + [('synthetic-lowsun', 1, 2, 0, 34), ('x1-day', 1, 0, 0, 0), ('x1-day', 1, 0, 0, 34)]
def run(job):
    n, j, fault = job; c, ox, near, oy, turn = SCENES[j]; o = T/f'{n}-{j}-{fault}.f32'
    r = subprocess.run([str(T/n), str(X/f'tmp/{c}.bin'), str(o), str(ox), str(near), str(oy), '0.24' if p else '-1', str(turn), str(fault)], capture_output=True, text=True)
    assert r.returncode == 0, (job, r.returncode, r.stderr[-300:])
    b = o.read_bytes(); o.unlink(); k = len(b)//33; assert k and len(b) == 33*k
    a = np.frombuffer(b, '<u4', k*8).reshape(2, k, 4); m = np.frombuffer(b, 'u1', k, k*32) == 1
    assert m.any(); return int(m.sum()), int((a[0][m] != a[1][m]).any(1).sum()), json.loads(r.stdout)
def hunt(n):
    """First scene in which a planted fault shows, and how many pixels it changes."""
    for j in range(len(SCENES)):
        d = run(('fault', j, FAULTS.index(n)+1))[1]
        if d: return dict(scene=j, pixels=d)
    return dict(scene=None, pixels=0)
grid = [(n, j, 0) for n in ('base', 'r1', 'r2', 'other', 'fault') for j in range(len(SCENES))]
with ThreadPoolExecutor(2) as e:
    got = dict(zip(grid, e.map(run, grid))); found = dict(zip(faults(group), e.map(hunt, faults(group))))
    every = [('fault', j, FAULTS.index(n)+1) for n in SKY for j in range(len(SCENES))]; skies = dict(zip(every, e.map(run, every)))
out = dict(group=group, period=PERIOD[p], sources={n: hashlib.sha256(t.encode()).hexdigest() for n, t in arms(group, p).items()}, scenes=[], faults=found)
seen = [0]*4; saved = 0; tags = set(); bad = []
def need(ok, *why):
    if not ok: bad.append(' '.join(map(str, why)))
for j, s in enumerate(SCENES):
    F = got['base', j, 0][2]['F']; row = dict(scene=s, pixels=got['base', j, 0][0], F=F)
    need(F['implicit'] == sum(F['sites']), 'F compares', s)
    for n in ('base', 'r1', 'r2', 'fault'):
        _, d, q = got[n, j, 0]; a = q['arm']; row[n] = dict(diff=d, tex=a['tex'], ray=a['ray'], window_sky=a['sky'])
        need(d == 0, n, s, 'differs from F in', d, 'pixels'); need(q['F'] == F, n, s, 'reference changed')
        need(a['ray'] == F['ray'], n, s, 'ray count'); need(a['sites'] == F['sites'], n, s, 'shadow reads')
        need(a['implicit'] == (F['implicit'] if n == 'base' else 0), n, s, 'implicit compares')
        need(a['tex'] == F['tex'], n, s, 'texture reads')                         # clear day and dusk window_sky reads no texture
        need(a['sky'] == F['sky'] if n in ('base', 'r1') else a['sky'] <= F['sky'], n, s, 'window_sky runs')
    row['other'] = got['other', j, 0][1]; out['scenes'].append(row)
    seen = [x+y for x, y in zip(seen, F['sites'])]; saved += F['sky'] - row['r2']['window_sky']; tags |= set(got['base', j, 0][2]['tags'])
other = sum(r['other'] for r in out['scenes'])
need(all(seen), 'a compare site was never exercised', seen); need(saved > 0, 'the shared window sky was never exercised')
# ---- the shared window sky
sky = {n: [] for n in SKY}; same = dict(calls=0, live=0, wrong=0)
for j, s in enumerate(SCENES):
    a = got['fault', j, 0][2]['arm']; same = {k: same[k] + a[q] for k, q in (('calls', 'glass'), ('live', 'live'), ('wrong', 'wrong'))}
    need(a['wrong'] == 0, 'shared sky is not the sky facade_glass would compute', s, a['wrong'], 'of', a['glass'])
    for n in SKY:
        _, d, q = skies['fault', j, FAULTS.index(n)+1]; q = q['arm']; sky[n].append(dict(scene=j, calls=a['glass'], live=a['live'], wrong=q['wrong'], pixels=d))
        need((q['glass'], q['live']) == (a['glass'], a['live']), n, s, 'fault moved the glass calls')
        need(a['live'] or d == 0, n, s, 'shows although no ray can see the sky: the explanation is wrong')
        need(a['live'] < 20 or d > 0, n, s, 'planted sky fault not seen with', a['live'], 'live rays')
        need(not a['glass'] or q['wrong'] > 0, n, s, 'value comparison is blind')
need(same['calls'] > 0 and all(sum(r['live'] for r in sky['sky'] if (r['scene'] < 27) == m and r['scene'] >= ORIGINAL) >= 20 for m in (True, False)), 'too few live rays in the added scenes')
old = sky['sky'][:ORIGINAL]; miss = dict(fault='sky', scenes='0-21', calls=sum(r['calls'] for r in old), live=sum(r['live'] for r in old), pixels=sum(r['pixels'] for r in old))
need(miss['calls'] > 0 and miss['live'] == miss['pixels'] == 0, 'the recorded miss of the original scenes changed', miss)
need(len(tags) == 69, 'materials never visible', sorted(set(range(69)) - tags))
need(other == 0 if p else other > 0, 'other period', other)                       # at sun.w 0.24 the day library equals dusk: only digests can tell
for n, v in found.items(): need(v['pixels'] > 0, 'planted fault not seen:', n)
out.update(site_calls=dict(zip(SITE, seen)), window_sky_runs_saved_by_r2=saved, shared_sky=same, recorded_miss=miss, sky_faults=sky, other_period_pixels=other, failures=bad)
(H/f'cpu-{group}-{p}.json').write_text(json.dumps(out, indent=1) + '\n')          # everything is on disk before the verdict
print(json.dumps({k: v for k, v in out.items() if k not in ('scenes', 'sources', 'sky_faults')}, indent=1))
if bad: raise SystemExit(f'cpu {group} {PERIOD[p]} FAILED: {len(bad)}')
print('cpu', group, PERIOD[p], 'ok')
