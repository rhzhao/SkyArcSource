"""CPU run of the real F and candidate f1_landscape source (231 A2 harness: mocked textures and hits, real shader arithmetic).
Added here: ordered hash of every ray (leaf, origin, direction, far bound), terrain-like heights, evaluation counts, colour distance."""
import re, sys, json, subprocess
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
H = Path(__file__).resolve().parent; R = H.parent; sys.path[:0] = [str(R), '/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/A2/glass']
sys.dont_write_bytecode = True
import gen, cpu_check as K
T = R / 'tmp/cpu'; T.mkdir(parents=True, exist_ok=True)
def one(s, a, b, n=1):
    assert s.count(a) == n, (a, s.count(a)); return s.replace(a, b)
shim = (Path(K.__file__).parent / 'shim.h').read_text()
shim = one(shim, 'struct Tally{long shadow_ray,reflect_ray,sample,compare,read,sky;};', 'struct Tally{long shadow_ray,reflect_ray,sample,compare,read,sky,skyfrom,albedo,powers;unsigned trace;};')
shim = one(shim, 'return id==2?r*600.f:r;', 'if(id==2){float w[3]={floorf(p.x/8),floorf(p.y/8),g_salt};float k=hashf(w,3,9);return k<.2f?r*8.f-9.f:k<.75f?r*85.f+.3f:r*(k<.9f?600.f:2400.f);}return r;')
shim = one(shim, 'inline float pow(float a,float b){return powf(a,b);}', 'inline float pow(float a,float b){tally.powers++;return powf(a,b);}')
(T / 'shim.h').write_text(shim)
base = K.port
def port(s):
    s = base(s)
    s = one(s, 'float h=hashf(v,8,77u);', 'float h=hashf(v,8,77u);{float q[9];memcpy(q,v,32);q[8]=NEAR_;tally.trace=tally.trace*16777619u^(unsigned)(hashf(q,9,99u)*16777216.f)^(unsigned)KIND_;}', 6)
    for i, n in enumerate(K.NAMES):                       # tell the six leaves and their near bounds apart
        a = s.index(f'leafc[{i}]++'); b = s.index('KIND_', a); near = re.search(r'metal::mix\((\w+),', s[b:])[1]
        s = s[:a] + s[a:b].replace('NEAR_', near) + str(i + 1) + s[b + 5:]
    for f, c in (('sky_from', 'skyfrom'), ('slope_albedo', 'albedo')):
        m = re.search(r'metal::float3 ' + f + r'\([^{}]*\{', s); s = s[:m.end()] + f' tally.{c}++;' + s[m.end():]
    return s
K.port = port; K.TMP = T; K.CC = [str(T) if x == str(K.HERE) else x for x in K.CC]
d = K.DRIVER
d = one(d, 'long bad=0,', 'long tr=0,lsb=0;double worst=0;long bad=0,')
d = one(d, 'diff+=!eq;', 'diff+=!eq;tr+=x.t.trace!=y.t.trace;bool l=false;for(int j=0;j<3;j++){double e=fabs((double)x.c[j]-y.c[j]);if(e>worst)worst=e;l|=lrintf(fminf(fmaxf(x.c[j],0),1)*255)!=lrintf(fminf(fmaxf(y.c[j],0),1)*255);}lsb+=l;N0[0]+=x.t.skyfrom;N1[0]+=y.t.skyfrom;N0[1]+=x.t.albedo;N1[1]+=y.t.albedo;N0[2]+=x.t.sample;N1[2]+=y.t.sample;N0[3]+=x.t.read;N1[3]+=y.t.read;N0[4]+=x.t.powers;N1[4]+=y.t.powers;')
d = one(d, 'int main(', 'long N0[5],N1[5];\nint main(')
d = one(d, 'printf(",\\"cases\\":', 'printf(",\\"trace\\":%ld,\\"byte\\":%ld,\\"worst\\":%g,\\"work\\":[[%ld,%ld,%ld,%ld,%ld],[%ld,%ld,%ld,%ld,%ld]]",tr,lsb,worst,N0[0],N0[1],N0[2],N0[3],N0[4],N1[0],N1[1],N1[2],N1[3],N1[4]);printf(",\\"cases\\":')
def run(lib, x, tag, n, tags, tweak=None):
    a = gen.frozen(lib); drv = d.replace('TAGLIST', tags)
    if tweak: drv = one(drv, 'g_miss=false;g_helper=false;Out x', tweak + 'g_miss=false;g_helper=false;Out x')
    objs = []
    for role, src, nm in (('ref', a, 'F_' + tag), ('alt', x, 'X_' + tag)):
        f = K.obj(src, nm); o = f.with_suffix('.o')
        subprocess.run(K.CC + ['-DROLE=' + role, '-c', str(f), '-o', str(o)], check=True); objs.append(str(o))
    c = T / f'drv_{tag}.cpp'; c.write_text(drv); e = T / f'run_{tag}'
    subprocess.run(K.CC + [str(c)] + objs + ['-o', str(e)], check=True)
    r = json.loads(subprocess.run([str(e), str(int(lib == 'clear_dusk')), str(n), '0'], capture_output=True, text=True, check=True).stdout)
    return {k: r[k] for k in ('cases', 'diff', 'trace', 'byte', 'worst', 'nonfinite', 'leaf', 'work')}
GLASS, REST = '32,37,59,63', '0,1,2,3,4,5,31,33,40,43,46,48,49,54,58,60,65,66'
MUT = {'mut_sky_early': ('(blend_1 != 0.0)) {\n        environment', '(blend_1 > 0.3)) {\n        environment'),
       'mut_gloss_off': ('if (!(_e18) && (blend_1 != 0.0))', 'if (!(_e18) && (blend_1 > 0.5))'),
       'mut_wall_any_dir': ('(q2c_ray.y <= 0.0) &&', '(q2c_ray.y <= 0.5) &&'),
       'mut_paved_wide': ('(urban == 1.0)', '(urban > 0.2)'),
       'mut_sea_wide': ('if (!(_e7 < 0.2)) {', 'if (!(_e7 < 5.0)) {'),
       'mut_bias': ('reflectedHit(p_17, ray_3, limit_2, 0.11, nativeScene)', 'reflectedHit(p_17, ray_3, limit_2, 0.12, nativeScene)')}
WIDE = 'q.p.x+=U(-2500,2500);q.p.z+=U(-4500,4500);q.eye.x+=q.p.x*0;'   # leave the inner city so that urban passes 0..1
# Low sun and a pane turned to mirror it at the eye, across blend_1 = 0, 0..1 and 1.
GLINT = 'q.sun.y=U(-.09f,.09f);q.sun.xyz=metal::normalize(q.sun.xyz);{metal::float3 e=metal::normalize(q.p-q.eye.xyz-q.origin.xyz);q.n=metal::normalize(q.sun.xyz-e+metal::float3{U(-.01f,.01f),U(-.01f,.01f),U(-.01f,.01f)});}'
def job(a):
    lib, k, n = a; f = gen.frozen(lib); c = gen.transform(f, lib); t, w = GLASS, None
    if k == 'rest': t = REST
    if k == 'wide': w = WIDE
    if k in ('glint', 'mut_gloss_off'): w = GLINT
    if k in ('only_sky', 'only_wall', 'only_land'): c = gen.transform(f, lib, (k[5:],))
    if k == 'exact': c = one(gen.transform(f, lib), '(urban == 1.0)', '(urban == 2.0)')   # everything but the paving term
    if k in MUT: c = one(c, *MUT[k])
    if k == 'mut_paved_wide' or k == 'mut_sea_wide': w = WIDE
    return a, run(lib, c, f'{lib}_{k}', n, t, w)
if __name__ == '__main__':
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 20000; res = {}; ok = True
    kinds = ['glass', 'glint', 'wide', 'rest', 'exact', 'only_sky', 'only_wall', 'only_land', *MUT]
    with ThreadPoolExecutor(6) as p:
        for a, r in p.map(job, [(l, k, n) for l in gen.PIN for k in kinds]):
            k = a[1]; same = r['trace'] == 0 and r['leaf'][0] == r['leaf'][1] and r['leaf'][0][3] > 0
            if k in ('exact', 'only_sky', 'only_wall'): good = same and r['diff'] == 0
            elif k == 'mut_bias': good = r['trace'] > 0
            elif k in MUT: good = r['byte'] > 0
            else: good = same and r['byte'] == 0 and r['worst'] < 1e-6
            ok &= good; res['/'.join(a[:2])] = r
            print('PASS' if good else 'FAIL', f"{a[0]}/{k}", *(f'{q}={r[q]}' for q in ('cases', 'diff', 'byte', 'worst', 'trace', 'nonfinite')), 'rays', r['leaf'][0], 'sky_from,albedo,sample,read,pow', *r['work'], flush=True)
    (H / 'check.json').write_text(json.dumps(res, indent=1)); print('ALL PASS' if ok else 'FAILED'); sys.exit(not ok)
