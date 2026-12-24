#!/usr/bin/env python3
"""CPU run of the real F and r2 f1_landscape. Textures and traversal are hash stand-ins.
Compares colour bits, the ordered ray log and the sum of all texture work.
The driver derives the shading normal and the predicate on its own, from the F rules.
Usage: python3 -B check/check.py [cases per tag, default 3000]"""
import json, re, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
H = Path(__file__).resolve().parent; sys.path.insert(0, str(H.parent)); import gen as G
TMP = H.parent / 'tmp/check'; TMP.mkdir(parents=True, exist_ok=True)
N = int(sys.argv[1]) if len(sys.argv) > 1 else 3000
FLAGS = ['-std=c++17', '-O1', '-w', '-ffp-contract=off', '-I', str(H)]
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
inline void raylog(int k,const float*v,float near){if(g_log.n>=64)__builtin_trap();auto&r=g_log.r[g_log.n++];r.k=k;for(int i=0;i<8;i++){uint32_t b=bitsof(v+i);memcpy(r.v+i,&b,4);}r.near=near;}
'''
# only=1 runs just the two calls the noise arm leaves out, to learn what they sample
MAIN = r'''
Out run(const In&q,int only){
 static metal::float4 buf[768*768+20480]; static bool init=false; if(!init){init=true;for(int i=0;i<768*768+20480;i++){float v[1]={(float)i};float h=hashf(v,1,5);buf[i]=metal::float4{h,0,(float)((400|(500<<12))),0}; if(i>=589824){buf[i].x=buf[i].y=h<.5f?-99.f:900.f;} if(i<4096)buf[i].w=(float)((int)(h*65535.f)|((3+(i%6))<<16));}}
 const type_15&B=*(const type_15*)buf; _mslBufferSizes z={1u<<24,1u<<24,1u<<24};
 metal::texture2d<float> n{1},h{2},tw{3},sv{4},rm{5};metal::depth2d<float> sh{6},dd{7},lf{8};metal::sampler s;
 Globals g; memset(&g,0,sizeof g);
 g.sun=q.sun;g.origin=q.origin;g.eye=q.eye;g.optics=metal::float4{q.optics,1,0,0};g.climate.x=q.climate;g.atmosphere.x=q.fogr;g.flap.w=1;g.seat.z=q.seat;
 for(int i=0;i<4;i++){g.body[i]=metal::float4{0,0,0,0};g.body[i][i]=1;g.light[i]=g.body[i]*.02f;g.vp[i]=g.body[i];g.inv[i]=g.body[i];g.district[i]=g.body[i];}
 g.canopy_origin.x=16384.f+589824.f;g_salt=q.salt;metal::ddx=q.dx;metal::ddy=q.dy;
 Surface f; memset(&f,0,sizeof f);f.p=q.p;f.n=q.n;f.paint=q.paint;f.local=q.p-q.eye.xyz;f.part=q.part;
 g_log.n=0;Out o;
 if(only){metal::float3 w=f.local+(g.eye.xyz+g.origin.xyz);float a=fbm(w.xz*0.00073f,n,s),b=sun_visibility(w,g,n,s);o.c=metal::float4{a,b,0,0};return o;}
 o.c=f1_landscape(f,g,n,s,h,tw,sh,s,sv,dd,B,0,0,B,0,rm,B,lf,z);return o;}
'''
DRIVER = HEAD + r'''
#include <random>
#include <cstdlib>
Tally tally;float g_salt;Log g_log;namespace metal{float3 ddx,ddy;}
Out ref(const In&);Out cost(const In&);Out alt(const In&);
using metal::float3;
static bool sentinel(float3 n){return n.x==.6f&&n.y==-.8f&&n.z==0.f;}
static float3 shade(const In&q,bool&flip){                 // district_normal, then the 53.9..60.1 flip
 float3 l=q.p-q.eye.xyz,n;flip=false;
 if(sentinel(q.n)){float3 f=metal::cross(q.dy,q.dx);n=f*(1.f/sqrtf(fmaxf(1e-18f,metal::dot(f,f))));if(!(metal::dot(n,-l)>=0.f))n=-n;}
 else n=metal::normalize(q.n);
 if(q.paint.w>=53.9f&&q.paint.w<60.1f&&metal::dot(n,l)>0.f){n=-n;flip=true;}
 return n;}
static bool same4(const Out&x,const Out&y){for(int j=0;j<4;j++){float a=x.c[j],b=y.c[j];if(memcmp(&a,&b,4)&&!(a!=a&&b!=b))return false;}return true;}
static bool finite4(const Out&x){for(int j=0;j<4;j++)if(!std::isfinite((float)x.c[j]))return false;return true;}
int main(int c,char**argv){int dusk=atoi(argv[1]),N=atoi(argv[2]),ray=atoi(argv[3]),noise=atoi(argv[4]);std::mt19937 r(221222);auto U=[&](float a,float b){return a+(b-a)*(r()>>8)/16777216.f;};
 float tags[]={0,1,2,3,4,5,6,11,14,24,27,29,30,31,31.5f,31.999998f,32,32.4f,32.5f,32.500004f,33,34,35,36.5f,36.500004f,36.6f,37,37.499996f,37.5f,38,40,42,44,45,46,47,47.000004f,48,49,50,51,52,53,53.95f,54,55,57,58,58.5f,58.500004f,58.6f,59,59.499996f,59.5f,60,62.5f,62.500004f,62.6f,63,63.499996f,63.5f,64,65,66,67};int T=sizeof tags/4;
 long all=0,diff=0,bad=0,nonF=0,nonNew=0,idle=0,idleDn=0,idleFlip=0,idleSun=0,degen=0,edgeIdle=0,edgeLive=0,raysF=0,rays=0,sF=0,s=0,cF=0,cc=0;
 for(int k=0;k<T;k++)for(int i=0;i<N;i++){In q;memset(&q,0,sizeof q);int kind=r()%8;
   float3 sun=dusk?float3{-.46f,.162f,-1.f}:float3{.63f,.92f,.42f};sun=metal::normalize(sun);bool other=r()%3==0;
   if(other){float y=U(0,1);y=.01f+.99f*y*y;float a=U(0,6.2831853f),h=sqrtf(fmaxf(0.f,1-y*y));sun=metal::normalize(float3{cosf(a)*h,y,sinf(a)*h});}
   q.sun=metal::float4{sun.x,sun.y,sun.z,dusk?.24f:1.f};
   q.eye=metal::float4{U(-60,60),U(20,900),U(-60,60),U(0,500)};q.origin.w=r()%11==0;{int o=r()%29;q.optics=o<3?0.f:o==3?-1.f:1.f;}
   float d=U(0,1);d=20+4000*d*d;float th=U(0,6.2831853f);q.p=q.eye.xyz+float3{cosf(th)*d,-U(-.25f,.6f)*fminf(d,900.f),sinf(th)*d};
   q.p.x+=2000;q.p.z-=2500;q.eye.x+=2000;q.eye.z-=2500;q.seat=r()%2?0.f:-6.f;
   float a0=U(0,6.2831853f);float3 n={cosf(a0),r()%4?0.f:U(-.9f,.9f),sinf(a0)};
   q.dx=float3{U(0,.4f),U(-.2f,.2f),U(0,.4f)};q.dy=float3{0,U(.01f,.5f),0};
   if(kind==5||kind==6){float e[]={0.f,1e-7f,-1e-7f,1e-6f,-1e-6f,-9e-6f,-9.9e-6f,-1e-5f,-1e-5f,-1e-5f,-1.01e-5f,-1.1e-5f,1e-5f,1e-3f,-1e-3f};
     n=metal::normalize(float3{-sun.z,0,sun.x});if(r()%2)n=metal::normalize(n+metal::cross(n,sun)*U(-2,2));n+=sun*e[r()%15];}
   n=metal::normalize(n);if(r()%2&&metal::dot(n,q.p-q.eye.xyz)>0)n=-n;      // half stay as stored, so 59 must flip on its own
   if(kind==6){int u=(int)(r()%5)-2;for(;u>0;u--)n.x=nextafterf(n.x,2.f);for(;u<0;u++)n.x=nextafterf(n.x,-2.f);}
   if(kind==4)n*=U(.2f,1.f);                                              // interpolated, not unit length
   if(kind==3||kind==7){n=float3{.6f,-.8f,0.f};q.dx=float3{U(-.4f,.4f),U(-.4f,.4f),U(-.4f,.4f)};q.dy=float3{U(-.4f,.4f),U(-.4f,.4f),U(-.4f,.4f)};}
   bool dead=false;if(kind==7&&r()%4==0){dead=true;if(r()%2)q.dx=q.dy=float3{0,0,0};else n=float3{0,0,0};}
   q.n=n;
   q.paint=metal::float4{U(0,.6f),U(0,.6f),U(0,.6f),tags[k]};q.part=3.5f;q.climate=(float)(r()%3);q.fogr=r()%5?0.f:U(1000,16000);q.salt=(float)(r()%97);
   bool flip;float3 m=shade(q,flip);float t=rintf(tags[k]),nl=metal::dot(m,sun);bool glass=t==32||t==37||t==59||t==63,off=glass&&nl<-1.0e-5f;
   tally=Tally{};cost(q);Tally tc=tally;
   tally=Tally{};Out x=ref(q);static Log a;a=g_log;Tally ta=tally;
   tally=Tally{};Out y=alt(q);const Log&b=g_log;Tally tb=tally;
   all++;raysF+=a.n;rays+=b.n;sF+=ta.sample;s+=tb.sample;cF+=ta.compare;cc+=tb.compare;
   diff+=!same4(x,y);bool fx=finite4(x),fy=finite4(y);if(dead)degen++;else nonF+=!fx;nonNew+=fx&&!fy;
   // Only city shadow rays (kinds 1, 2) and only the two explicit noise calls may go, and only when off.
   static Log w;w.n=0;for(int j=0;j<a.n;j++)if(a.r[j].k>2||!(off&&ray))w.r[w.n++]=a.r[j];
   bool ok=w.n==b.n&&!memcmp(w.r,b.r,sizeof(w.r[0])*w.n);
   bool cut=off&&noise;ok&=tb.sum==ta.sum-(cut?tc.sum:0)&&tb.sample==ta.sample-(cut?tc.sample:0)&&tb.compare==ta.compare&&tb.read==ta.read;
   bad+=!ok;idle+=off;idleDn+=off&&sentinel(q.n);idleFlip+=off&&flip;idleSun+=off&&other;
   if(glass&&fabsf(nl+1e-5f)<3e-7f){if(off)edgeIdle++;else edgeLive++;}}
 printf("{\"cases\":%ld,\"pixel_diff\":%ld,\"rule_breaks\":%ld,\"nonfinite_F\":%ld,\"nonfinite_new\":%ld,\"idle\":%ld,\"idle_derivative_normal\":%ld,\"idle_flipped_59\":%ld,\"idle_other_sun\":%ld,\"degenerate\":%ld,\"edge_idle\":%ld,\"edge_live\":%ld,\"rays_F\":%ld,\"rays_skipped\":%ld,\"samples_F\":%ld,\"samples_skipped\":%ld,\"compares_skipped\":%ld}\n",
  all,diff,bad,nonF,nonNew,idle,idleDn,idleFlip,idleSun,degen,edgeIdle,edgeLive,raysF,raysF-rays,sF,sF-s,cF-cc);}
'''
def compile_(src, tag, tail):
    f = TMP / (tag + '.cpp'); o = f.with_suffix('.o')
    f.write_text(HEAD + 'namespace ' + tag + '{using metal::operator*;\n' + re.sub(r'(?<![\w.:>])mk_(\w+)\(', r'metal::mk_\1(', port(src)) + MAIN + '}\n' + tail)
    p = subprocess.run(['clang++', *FLAGS, '-c', str(f), '-o', str(o)], capture_output=True, text=True)
    if p.returncode: raise SystemExit(tag + '\n' + p.stderr[:5000])
    return str(o)
def build_F(lib):
    t = 'F_' + lib; return compile_((G.F / (lib + '.metal')).read_text(), t, f'Out ref(const In&q){{return {t}::run(q,0);}}\nOut cost(const In&q){{return {t}::run(q,1);}}\n')
def job(a):
    lib, name, src, n, (ray, noise), want = a; t = lib + '_' + name
    o = compile_(src, 'X_' + t, f'Out alt(const In&q){{return X_{t}::run(q,0);}}\n'); exe = TMP / ('t_' + t)
    subprocess.run(['clang++', str(TMP / 'driver.o'), str(TMP / f'F_{lib}.o'), o, '-o', str(exe)], check=True)
    p = subprocess.run([str(exe), str(int(lib == 'clear_dusk')), str(n), str(ray), str(noise)], capture_output=True, text=True)
    if p.returncode: raise SystemExit(f'{t} exit {p.returncode}\n{p.stderr[:2000]}')
    return lib, name, want, json.loads(p.stdout)
def verdict(want, arm, r):
    if want == 'bad': return r['rule_breaks'] > 0 and r['pixel_diff'] > 0
    if want == 'bad_rule': return r['rule_breaks'] > 0
    ok = r['pixel_diff'] == r['rule_breaks'] == r['nonfinite_new'] == r['compares_skipped'] == 0
    ok &= all(r[k] > 0 for k in ('idle', 'idle_derivative_normal', 'idle_flipped_59', 'idle_other_sun', 'degenerate', 'edge_idle', 'edge_live'))
    return ok and (r['rays_skipped'] > 0) == bool(arm[0]) and (r['samples_skipped'] > 0) == bool(arm[1])
def rejects(lib, s, g):
    n = 0; other = 'daylight' if lib != 'daylight' else 'clear_dusk'
    for bad, l, arm in ((s + ' ', lib, 'both'), (g, lib, 'both'), (s, 'night', 'both'), (s, other, 'both'), (s.replace('town_sun', 'town_sum'), lib, 'ray'), (s, lib, 'crown')):
        try: G.transform(bad, l, arm)
        except ValueError: n += 1
    return n
def main():
    for n, t in G.outputs().items():
        if n.endswith('.metal'): assert (H.parent / n).read_text() == t, 'stale ' + n
    (TMP / 'driver.cpp').write_text(DRIVER); jobs, rej, arms = [], {}, {}
    for lib in G.BASE:
        s = (G.F / (lib + '.metal')).read_text(); g = G.transform(s, lib, 'both'); rej[lib] = rejects(lib, s, g)
        def sw(o, n): assert g.count(o) == 1, o; return g.replace(o, n)
        dot = 'metal::dot(n_27, g.sun.xyz) < -1.0e-5'; both, none, few = (1, 1), (0, 0), max(400, N // 3)
        jobs.append((lib, 'F_vs_F', s, few, none, 'same'))
        for arm, use in G.ARMS.items():
            jobs += [(lib, arm, G.transform(s, lib, arm), N, use, 'same'), (lib, 'null_' + arm, G.transform(s, lib, arm, G.NEVER), few, none, 'same')]
        for k, v in (('one', '1.0'), ('half', '0.5')):      # any finite value may stand in for what was skipped
            jobs.append((lib, 'value_' + k, sw(G.NOISE2 + G.LIGHT, G.NOISE2 + G.LIGHT + f'    if (q2d_idle) {{ light_5 = {v}; vis_3 = {v}; }}\n'), few, both, 'same'))
        for k, o, n, want in (('all_materials', 'bool q2d_idle = q2d_glass && ', 'bool q2d_idle = ', 'bad'),
                              ('front_lit', dot, 'metal::dot(n_27, g.sun.xyz) < 0.35', 'bad'),
                              ('all_glass', '(' + dot + ')', 'true', 'bad'),
                              ('before_flip', dot, 'metal::dot(_e22, g.sun.xyz) < -1.0e-5', 'bad'),
                              ('kovik_58', '(q2d_tag == 59.0)', '(q2d_tag == 58.0)', 'bad'),
                              ('no_margin', dot, 'metal::dot(n_27, g.sun.xyz) < 1.0e-5', 'bad_rule'),
                              ('no_rint', 'float q2d_tag = metal::rint(s_22.paint.w)', 'float q2d_tag = s_22.paint.w', 'bad_rule')):
            jobs.append((lib, 'BAD_' + k, sw(o, n), few, both, want))
    with ThreadPoolExecutor(8) as p:
        d = p.submit(subprocess.run, ['clang++', *FLAGS, '-c', str(TMP / 'driver.cpp'), '-o', str(TMP / 'driver.o')], check=True)
        list(p.map(build_F, G.BASE)); d.result(); res = list(p.map(job, jobs))
    ok = all(v == 6 for v in rej.values()); out = {}
    for (lib, name, want, r), j in zip(res, jobs):
        r['ok'] = verdict(want, j[4], r); ok &= r['ok']; out[lib + '/' + name] = r; print('ok ' if r['ok'] else 'BAD', lib, name, json.dumps(r))
    print('rejected of 6', rej); print('PASS' if ok else 'FAIL')
    (H / 'check.json').write_text(json.dumps({'cases_per_tag': N, 'results': out, 'rejected_of_6': rej, 'pass': bool(ok)}, indent=1) + '\n'); sys.exit(not ok)
if __name__ == '__main__': main()
