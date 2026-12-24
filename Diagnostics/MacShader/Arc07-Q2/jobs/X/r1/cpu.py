"""CPU only. Runs the MSL text of F, the original D resolve and the R1 resolve on the X2 round-1 inputs.
Old folders are read, never written. python3 -B cpu.py -> cpu.json"""
import json, os, re, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
sys.dont_write_bytecode = True
if not __debug__: raise RuntimeError
H = Path(__file__).resolve().parent; T = H/'tmp/cpu'; T.mkdir(parents=True, exist_ok=True)
os.environ['TMPDIR'] = str(H/'tmp')
D = Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07'); X = D/'jobs/X2'
sys.path[:0] = [str(H), str(X)]
import numpy as np, shader, gen, source as S
raw = (D/'work/labfull/graphics/src/apple/pilot231.metal').read_bytes()
base = raw.decode(); cand = shader.derive(raw).decode()
SITES = ['district', 'flight_one', 'flight_disc', 'canopy']

def inc(text):
    """All called functions and the deferred entries, from the exact library text under test."""
    text = text.replace('__attribute__((always_inline)) inline metal::float4 x2_landscape(', 'inline metal::float4 x2_landscape(')
    text = text.replace('x2_resolve60_r1(', 'x2_resolve60(')
    k = text.index('// ---- X2 begin'); lib = text[:k]; tail = text[k:]
    fns = S.functions(lib); names = S.closure(fns, ['f1_landscape', 'unpack_survey', 'place'])
    head = lib[lib.index('struct _mslBufferSizes'):lib.index('\nmetal::float3 packet(')]
    body = '\n'.join(fns[n][1] for n in names); body = re.sub(r'#define LOOP_IS_BOUNDED.*\n', '', body)
    land = tail[tail.index('inline metal::float4 x2_landscape('):tail.index('// X2 · single-pass deferred facade')]
    ent = tail[tail.index('// X2 · single-pass deferred facade'):]
    if shader.TAIL in ent: ent = ent[:ent.index(shader.TAIL)]
    io = lib[lib.index('struct facade_fsInput'):lib.index('fragment facade_fsOutput facade_fs(')]
    ent = re.sub(r'\s*\[\[[^\]]*\]\]', '', io + ent); ent = re.sub(r'^(fragment|vertex) ', 'inline ', ent, flags=re.M)
    f1 = 'struct F1Surface {\n    metal::float4 color;\n    bool complete;\n};\n#define LOOP_IS_BOUNDED {}\n'
    s = gen.cpp(head + f1 + body + '\n' + land + ent)
    for i, n in enumerate(['district_depth.sample_compare(shadow_sampler,', 'shadow_tex.sample_compare(shadow_sampler, uv_13', 'shadow_tex.sample_compare(shadow_sampler, tap', 'leafDepth.sample_compare(shadow_sampler,']):
        assert s.count(n) == 1, n
        s = s.replace(n, n.replace('(shadow_sampler', f'(site({i},shadow_sampler)'))
    return s

shim = (X/'cpu/shim.h').read_text()
shim = shader.once(shim, 'struct Count{long tex=0,ray=0;} count;',
  'struct Count{long tex=0,ray=0,at[4]={},imp=0;} count;\n'
    '// a map whose answer depends on the coordinate, the reference and the level\n'
  'inline float shade(float2 u,float z,float l){float v=::sinf(u.x*37.f+l*2.f)*::cosf(u.y*29.f)+::sinf(z*41.f);return .5f+.5f*::sinf(v*3.f);}')
shim = shader.once(shim, 'struct Image{', 'inline sampler site(int i,sampler s);\nstruct Image{')
shim = shader.once(shim, 'template<class T,access A> struct texture2d{', 'inline sampler site(int i,sampler s){count.at[i]++;return s;}\ntemplate<class T,access A> struct texture2d{')
shim = shader.once(shim, 'float sample_compare(sampler,float2,float)const{count.tex++;return 1.f;}',
  'float sample_compare(sampler,float2 u,float z)const{count.tex++;count.imp++;return shade(u,z,0.f);}\n'
  ' float sample_compare(sampler,float2 u,float z,level l)const{count.tex++;return shade(u,z,l.l);}')
main = (X/'cpu/main.cpp').read_text()
main = shader.once(main, '#include "../tmp/f_cpu.inc"', 'using metal::site;\n#include INC')
main = shader.once(main, 's.ray+=c[i].ray;}', 's.ray+=c[i].ray;s.imp+=c[i].imp;for(int k=0;k<4;k++)s.at[k]+=c[i].at[k];}')
main = shader.once(main, 'g.optics=mkfloat4(rt?1:0,1,0,0);', 'int mode=atoi(v[3]);g.optics=mkfloat4(mode==1?1.f:mode==0?0.f:-1.f,1,0,0);')
main = shader.once(main, 'g.leaf_center=mkfloat4(1e6f,0,1e6f,0);',
  'g.leaf_center=mkfloat4(0,0,0,0);\n'
  '  // move the eye-relative frame next to the aircraft so its shadow cone meets the walls\n'
  '  if(c>4){float3 a=mkfloat3(h.eye[0],h.eye[1],h.eye[2]);int j=h.T/2;for(int k=0;k<3;k++)a[k]=(T[j].p[0][k]+T[j].p[1][k]+T[j].p[2][k])/3;'
  'for(auto&t:T)for(int i=0;i<3;i++)for(int k=0;k<3;k++)t.p[i][k]-=a[k];for(int k=0;k<3;k++){h.eye[k]-=a[k];g.eye[k]-=a[k];h.origin[k]+=a[k];g.origin[k]+=a[k];}}')
# exact float outputs of F and of the lossless resolve, plus call counts, leave the process
main = shader.once(main, 'test("G60",[&](int i,X2Screen s){return r60(A[i],s);});',
  '{std::vector<uint32_t> o(N,0);std::vector<float4> l(N,mkfloat4(0));Count q=screen([&](int i,X2Screen s){return r60(A[i],s);},o,l);\n'
  ' std::string e=std::string(v[2])+".f32";FILE*k=fopen(e.c_str(),"wb");fwrite(Fl.data(),16,N,k);fwrite(l.data(),16,N,k);fwrite(sten.data(),1,N,k);fclose(k);\n'
  ' fprintf(stderr,"{\\"sites\\":[%ld,%ld,%ld,%ld],\\"implicit\\":%ld,\\"tex\\":%ld,\\"ray\\":%ld}",q.at[0],q.at[1],q.at[2],q.at[3],q.imp,q.tex,q.ray);}return 0;')
(T/'shim.h').write_text(shim); (T/'main.cpp').write_text(main)

def bad(i, how):
    a, b = shader.COMPARES[i]
    return shader.once(cand, b, b.replace('metal::level(0.0)', 'metal::level(1.0)') if how == 'level' else
                       b.replace(', metal::level(0.0))', ' + 0.01, metal::level(0.0))'))
arms = {'base': base, 'r1': cand}
for i, n in enumerate(SITES): arms['bad_level_' + n] = bad(i, 'level'); arms['bad_depth_' + n] = bad(i, 'depth')
wrong = cand.replace('metal::float4(q.c.w, q.d, q.b.w), q.b.xyz, 3.5,', 'metal::float4(q.c.w, q.d, q.b.w), q.b.xyz, 1.0,'); assert wrong != cand
arms['bad_part'] = wrong
def build(n):
    (T/f'{n}.inc').write_text(inc(arms[n]))
    subprocess.run(['clang++','-std=c++20','-O2','-ffp-contract=off','-w',f'-DINC="{n}.inc"',f'-I{T}',str(T/'main.cpp'),'-o',str(T/n)], check=True)
with ThreadPoolExecutor(6) as p: list(p.map(build, arms))
CASES = [(c, 1, 0) for c in ('x1-day','synthetic-day','synthetic-lowsun','synthetic-delete','synthetic-recolour','synthetic-move')]
CASES += [('x1-day', 0, 0), ('synthetic-day', 0, 0), ('synthetic-day', 1, 1), ('synthetic-lowsun', 1, 1), ('synthetic-day', -1, 1), ('x1-day', 1, 1)]
def run(arm, case):
    c, mode, near = case; o = T/f'{arm}-{c}-{mode}-{near}'
    r = subprocess.run([str(T/arm), str(X/f'tmp/{c}.bin'), str(o), str(mode)] + (['near'] if near else []), check=True, capture_output=True, text=True)
    b = Path(str(o)+'.f32').read_bytes(); n = len(b)//33
    a = np.frombuffer(b, '<u4', n*8).reshape(2, n, 4); s = np.frombuffer(b, 'u1', n, n*32)
    return a[0], a[1], s == 1, json.loads(r.stderr)
out = dict(base_sha=shader.BASE, candidate_sha=shader.sha(cand.encode()), cases=[], negatives={})
hit = {n: 0 for n in arms if n.startswith('bad')}; seen = [0]*4
for case in CASES:
    F, G, m, cb = run('base', case); _, R, m2, cr = run('r1', case)
    assert np.array_equal(m, m2) and m.any()
    diff = lambda a, b: int((a[m] != b[m]).any(1).sum())
    row = dict(case=case[0], optics=case[1], near=case[2], pixels=int(m.sum()), base_vs_F=diff(F, G), r1_vs_F=diff(F, R), base=cb, r1=cr)
    out['cases'].append(row); print(row)
    assert row['base_vs_F'] == row['r1_vs_F'] == 0
    assert cr['implicit'] == 0 and cb['implicit'] == sum(cb['sites']) and cr['sites'] == cb['sites'] and cr['ray'] == cb['ray'] and cr['tex'] == cb['tex']
    seen = [a+b for a, b in zip(seen, cr['sites'])]
    for n in hit: hit[n] += diff(F, run(n, case)[1])
out['site_calls'] = dict(zip(SITES, seen)); out['negatives'] = hit
print(out['site_calls'], hit)
(H/'cpu.json').write_text(json.dumps(out, indent=1)+'\n')
for i, n in enumerate(SITES):
    for k in ('level','depth'): assert (hit[f'bad_{k}_{n}'] > 0) == (seen[i] > 0), n
assert hit['bad_part'] > 0 and all(seen), 'a compare site was never exercised'
print('cpu ok')
