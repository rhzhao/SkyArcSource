#!/usr/bin/env python3
"""Run the real F and candidate f1_landscape on the CPU (textures and traversal are hash stand-ins).
Compares output bits and the ordered ray log. Harness derived from 228/A2 cpu_check.py."""
import json, re, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
H = Path(__file__).resolve().parent; sys.path.insert(0, str(H.parent)); import gen as G
TMP = H.parent / 'tmp/check'; TMP.mkdir(parents=True, exist_ok=True)
sys.path.insert(0, '/dev/null')
FN = re.compile(r'(?m)^(?:__attribute__\(\(noinline\)\) |inline )?[\w:]+\s+(\w+)\s*\([^{};]*\)\s*\{')
KIND = {'nativeAny': 1, 'nativeHit': 2, 'reflectedHit': 3, 'airHit': 4, 'reliefHit': 5, 'reliefAny': 6}
def port(s):
    s = re.sub(r'//[^\n]*', '', s)
    for h in ('metal_raytracing', 'metal_stdlib', 'simd/simd.h'): s = s.replace('#include <%s>' % h, '')
    s = s.replace('using metal::uint;', '')
    s = s[:re.search(r'(?m)^struct \w+(?:Input|Output) \{|^(?:vertex|fragment|kernel) ', s).start()]
    sp = {m.group(1): (m.start(), s.find('\n}\n', m.start()) + 3) for m in FN.finditer(s)}
    seen = set(); work = ['f1_landscape']
    while work:
        k = work.pop()
        if k in seen: continue
        seen.add(k); a, b = sp[k]; work += [f for f in re.findall(r'(?<![:.\w])(\w+)\s*\(', s[a:b]) if f in sp]
    for k, (a, b) in sorted(sp.items(), key=lambda x: -x[1][0]):
        if k not in seen: s = s[:a] + s[b:]
    for m in reversed(list(FN.finditer(s))):
        e = s.find('\n}\n', m.start()); body = s[m.end():e]
        if 'intersector<' in body or 'intersection_query<' in body:
            o, d, far, near = re.findall(r'(\w+)\s*(?:,|\n\))', s[m.start():m.end()])[:4]; k = KIND[m.group(1)]
            s = s[:m.end()] + f'\n float v[8]={{{o}.x,{o}.y,{o}.z,{d}.x,{d}.y,{d}.z,{far},g_salt}};raylog({k},v,{near});float h=hashf(v,8,77u);if(h<.45f)return mk_float2({far},-1.f);float t=hashf(v,8,78u);return mk_float2(metal::mix({near},{far},t*t),floorf(h*900.f));' + s[e:]
    s = s.replace('metal::raytracing::primitive_acceleration_structure', 'int')
    s = re.sub(r'(?<![\w.])(\d+\.\d*(?:[eE][-+]?\d+)?|\.\d+)(?![\w.])', r'\1f', s)
    s = re.sub(r'static_cast<metal::(\w+)>\(', r'metal::mk_\1(', s)
    s = re.sub(r'metal::((?:float|int|uint)[234])\(', r'metal::mk_\1(', s)
    return re.sub(r'metal::mk_(\w+)', r'mk_\1', s)
HEAD = '''#include "shim.h"
struct In{metal::float4 sun,origin,eye,paint;metal::float3 p,n,dx,dy;float part,climate,fogr,seat,salt,optics;};struct Log{int n;struct{int k;float v[8],near;}r[64];};extern Log g_log;struct Out{metal::float4 c;};
inline void raylog(int k,const float*v,float near){if(g_log.n>=64)__builtin_trap();auto&r=g_log.r[g_log.n++];r.k=k;memcpy(r.v,v,32);r.near=near;}
'''
MAIN = r'''
Out run(const In&q){
 static metal::float4 buf[768*768+20480]; static bool init=false; if(!init){init=true;for(int i=0;i<768*768+20480;i++){float v[1]={(float)i};float h=hashf(v,1,5);buf[i]=metal::float4{h,0,(float)((400|(500<<12))),0}; if(i>=589824){buf[i].x=buf[i].y=h<.5f?-99.f:900.f;} if(i<4096)buf[i].w=(float)((int)(h*65535.f)|((3+(i%6))<<16));}}
 const type_15&B=*(const type_15*)buf; _mslBufferSizes z={1u<<24,1u<<24,1u<<24};
 metal::texture2d<float> n{1},h{2},tw{3},sv{4},rm{5};metal::depth2d<float> sh{6},dd{7},lf{8};metal::sampler s;
 Globals g; memset(&g,0,sizeof g);
 g.sun=q.sun;g.origin=q.origin;g.eye=q.eye;g.optics=metal::float4{q.optics,1,0,0};g.climate.x=q.climate;g.atmosphere.x=q.fogr;g.flap.w=1;g.seat.z=q.seat;
 for(int i=0;i<4;i++){g.body[i]=metal::float4{0,0,0,0};g.body[i][i]=1;g.light[i]=g.body[i]*.02f;g.vp[i]=g.body[i];g.inv[i]=g.body[i];g.district[i]=g.body[i];}
 g.canopy_origin.x=16384.f+589824.f;g_salt=q.salt;metal::ddx=q.dx;metal::ddy=q.dy;
 Surface f; memset(&f,0,sizeof f);f.p=q.p;f.n=q.n;f.paint=q.paint;f.local=q.p-q.eye.xyz;f.part=q.part;
 g_log.n=0;Out o;o.c=f1_landscape(f,g,n,s,h,tw,sh,s,sv,dd,B,0,0,B,0,rm,B,lf,z);return o;}
'''
DRIVER = HEAD + r'''
#include <random>
#include <cstdlib>
Tally tally;float g_salt;Log g_log;namespace metal{float3 ddx,ddy;}
Out ref(const In&);Out alt(const In&);
int main(int c,char**argv){int dusk=atoi(argv[1]),N=atoi(argv[2]);std::mt19937 r(210722);auto U=[&](float a,float b){return a+(b-a)*(r()>>8)/16777216.f;};
 float tags[]={0,1,2,3,4,5,6,11,14,24,27,29,30,31,31.5f,32,32.4f,33,34,35,36.6f,37,38,40,42,44,45,46,47,48,49,50,51,52,53,54,55,57,58,58.6f,59,60,62.6f,63,64,65,66,67};int T=sizeof tags/4;
 long diff=0,nonfinite=0,raydiff=0,idle=0,skipped=0,rays=0,kept=0,all=0;
 for(int k=0;k<T;k++)for(int i=0;i<N;i++){In q;memset(&q,0,sizeof q);
   metal::float3 sun=dusk?metal::float3{-.46f,.162f,-1.f}:metal::float3{.63f,.92f,.42f};sun=metal::normalize(sun);q.sun=metal::float4{sun.x,sun.y,sun.z,dusk?.24f:1.f};
   q.eye=metal::float4{U(-60,60),U(20,900),U(-60,60),U(0,500)};q.origin.w=i%11==0;q.optics=i%13==0?0.f:i%29==0?-1.f:1.f;
   float d=U(0,1);d=20+4000*d*d;float th=U(0,6.2831853f);q.p=q.eye.xyz+metal::float3{cosf(th)*d,-U(-.25f,.6f)*fminf(d,900.f),sinf(th)*d};
   float a0=U(0,6.2831853f);metal::float3 n={cosf(a0),i%4?0.f:U(-.9f,.9f),sinf(a0)};
   if(i%7==0){n=metal::normalize(metal::float3{-sun.z,0,sun.x});float e[]={0.f,1e-7f,-1e-7f,1e-6f,-1e-6f,-9e-6f,-1.1e-5f,1e-3f,-1e-3f};n+=sun*e[(i/7)%9];}
   q.n=metal::normalize(n);if(metal::dot(q.n,q.p-q.eye.xyz)>0)q.n=-q.n;
   q.p.x+=2000;q.p.z-=2500;q.eye.x+=2000;q.eye.z-=2500;q.seat=i%2?0.f:-6.f;
   q.paint=metal::float4{U(0,.6f),U(0,.6f),U(0,.6f),tags[k]};q.part=3.5f;q.climate=(float)(i%3);q.fogr=i%5?0.f:U(1000,16000);q.salt=(float)(i%97);
   q.dx=metal::float3{U(0,.4f),U(-.2f,.2f),U(0,.4f)};q.dy=metal::float3{0,U(.01f,.5f),0};
   Out x=ref(q);static Log a;a=g_log;Out y=alt(q);const Log&b=g_log;all++;rays+=a.n;kept+=b.n;
   bool fin=true;for(int j=0;j<4;j++)fin&=std::isfinite(x.c[j]);nonfinite+=!fin;diff+=memcmp(&x.c,&y.c,16)!=0;
   // Independent rule: only shadow rays to the city set may vanish, and only on back-lit glass.
   float t=rintf(tags[k]);float nl=metal::dot(q.n,sun);bool glass=t==32||t==37||t==59||t==63;
   static Log w;w.n=0;for(int j=0;j<a.n;j++)if(a.r[j].k>2)w.r[w.n++]=a.r[j];
   auto same=[&](const Log&u){return u.n==b.n&&!memcmp(u.r,b.r,sizeof(u.r[0])*u.n);};
   bool full=same(a),cut=same(w);bool may=glass&&nl<-9e-6f,must=glass&&nl<-1.2e-5f;
   raydiff+=!( (full&&!must)||(cut&&may)||(full&&cut) );idle+=may;skipped+=a.n-b.n;}
 printf("{\"cases\":%ld,\"nonfinite\":%ld,\"pixel_diff\":%ld,\"ray_rule_breaks\":%ld,\"backlit_glass\":%ld,\"rays_F\":%ld,\"rays_out\":%ld,\"skipped\":%ld}\n",all,nonfinite,diff,raydiff,idle,rays,kept,skipped);}
'''
def build(src, tag, role, flags):
    f = TMP / f'{tag}.cpp'
    f.write_text(HEAD + 'namespace ' + tag + '{using metal::operator*;\n' + re.sub(r'(?<![\w.:>])mk_(\w+)\(', r'metal::mk_\1(', port(src)) + MAIN + '}\nOut ' + role + '(const In&q){return ' + tag + '::run(q);}\n')
    o = f.with_suffix('.o'); p = subprocess.run(['clang++', '-std=c++17', '-O1', '-w', '-I', str(H), *flags, '-c', str(f), '-o', str(o)], capture_output=True, text=True)
    if p.returncode: raise SystemExit(p.stderr[:5000])
    return str(o)
STRICT = ['-ffp-contract=off']
def job(a):
    lib, name, src, n = a; t = lib + '_' + name
    b = build(src, 'X_' + t, 'alt', STRICT); exe = TMP / ('t_' + t); d = TMP / ('d_' + t + '.cpp'); d.write_text(DRIVER)
    subprocess.run(['clang++', '-std=c++17', '-O1', '-w', '-I', str(H), str(d), str(TMP / f'F_{lib}.o'), b, '-o', str(exe)], check=True)
    return lib, name, json.loads(subprocess.run([str(exe), str(int(lib == 'clear_dusk')), str(n)], capture_output=True, text=True, check=True).stdout)
def main():
    jobs = []; rej = {}
    for lib in G.BASE:
        s = (G.SRC / (lib + '.metal')).read_text(); g = G.transform(s, lib); assert g == (H.parent / (lib + '.metal')).read_text()
        build(s, 'F_' + lib, 'ref', STRICT)
        def sw(o, n): assert g.count(o) == 1, o; return g.replace(o, n)
        keep = 'if (!q2d_idle) {'; gate = 'metal::dot(n_27, g.sun.xyz) < -1.0e-5'
        jobs += [(lib, 'same', g, 4000), (lib, 'F_vs_F', s, 500), (lib, 'control_shape', G.transform(s, lib, '-2.0'), 1500),
                 # any value may stand in for the skipped visibility
                 (lib, 'value_zero', sw(keep, 'if (q2d_idle) { vis_3 = 0.0; }\n                ' + keep), 1500),
                 (lib, 'value_one', sw(keep, 'if (q2d_idle) { vis_3 = 1.0; }\n                ' + keep), 1500),
                 (lib, 'BAD_all_materials', sw('bool q2d_idle = q2d_glass && ', 'bool q2d_idle = '), 1000),
                 (lib, 'BAD_front_lit', sw(gate, 'metal::dot(n_27, g.sun.xyz) < 0.35'), 1000),
                 (lib, 'BAD_kovik_58', sw('(q2d_tag == 59.0)', '(q2d_tag == 58.0)'), 1000),
                 (lib, 'BAD_skip_all_glass', sw('(' + gate + ')', 'true'), 1000)]
        n = 0
        for bad, l in ((s + ' ', lib), (g, lib), (s, 'night'), (s, 'daylight' if lib != 'daylight' else 'clear_dusk'), (s.replace('town_sun', 'town_sum'), lib)):
            try: G.transform(bad, l)
            except ValueError: n += 1
        rej[lib] = n
    with ThreadPoolExecutor(6) as p: res = list(p.map(job, jobs))
    ok = all(v == 5 for v in rej.values())
    for lib, name, r in res:
        bad = name.startswith('BAD')
        good = r['nonfinite'] == 0 and ((r['pixel_diff'] > 0 and r['ray_rule_breaks'] > 0) if bad else (r['pixel_diff'] == 0 and (r['skipped'] == 0 if name in ('F_vs_F', 'control_shape') else r['ray_rule_breaks'] == 0 and r['skipped'] > 0)))
        r['ok'] = good; ok &= good; print('ok ' if good else 'BAD', lib, name, r)
    print('rejected inputs', rej); print('PASS' if ok else 'FAIL')
    (H / 'check.json').write_text(json.dumps({'results': {f'{a}/{b}': r for a, b, r in res}, 'rejected_of_5': rej, 'pass': ok}, indent=1))
    sys.exit(not ok)
main()
