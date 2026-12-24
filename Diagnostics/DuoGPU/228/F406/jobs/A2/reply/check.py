"""Real F / rev-2 source on the CPU: output bits plus the ordered trace of every hardware query."""
import re,sys,subprocess,json,hashlib,difflib
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import candidate as C
HERE=Path(__file__).resolve().parent; TMP=HERE/'tmp'
R2=Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/227/OldTown/R2')
FN=re.compile(r'(?m)^(?:__attribute__\(\(noinline\)\) |inline )?[\w:]+\s+(\w+)\s*\([^{};]*\)\s*\{')
RTFN=['nativeAny','nativeHit','reflectedHit','reliefHit','reliefAny','airHit']
SCEN=['f1 main','landscape main','landscape mirror w=1','landscape optics=0','landscape optics=-1','facade_glass direct','facade_glass NaN normal','facade_glass non-finite uniforms']
def functions(s):
    return {m.group(1):(m.start(),s.find('\n}\n',m.start())+3) for m in FN.finditer(s)}
def closure(s,roots):
    sp=functions(s); seen=set(); work=list(roots)
    while work:
        k=work.pop()
        if k in seen: continue
        seen.add(k); a,b=sp[k]; work+=[f for f in re.findall(r'(?<![:.\w])(\w+)\s*\(',s[a:b]) if f in sp]
    return seen,sp
def port(s):
    s=re.sub(r'//[^\n]*','',s)
    for x in ('#include <metal_raytracing>','#include <metal_stdlib>','#include <simd/simd.h>','using metal::uint;'): s=s.replace(x,'')
    s=s[:re.search(r'(?m)^struct \w+(?:Input|Output) \{|^(?:vertex|fragment|kernel) ',s).start()]
    seen,sp=closure(s,['f1_landscape','landscape'])
    for k,(a,b) in sorted(sp.items(),key=lambda x:-x[1][0]):
        if k not in seen: s=s[:a]+s[b:]
    for m in reversed(list(FN.finditer(s))):
        e=s.find('\n}\n',m.start()); body=s[m.end():e]
        if 'intersector<' in body or 'intersection_query<' in body:
            assert m.group(1) in RTFN,m.group(1)
            o,d,far,near=re.findall(r'(\w+)\s*(?:,|\n\))',s[m.start():m.end()])[:4]
            s=s[:m.end()]+f'\n tally.shadow_ray++;float v[8]={{{o}.x,{o}.y,{o}.z,{d}.x,{d}.y,{d}.z,{far},{near}}};chain(tally.rt,{RTFN.index(m.group(1))},v,8);v[7]=g_salt;float h=hashf(v,8,77u);if(h<.45f)return metal::mk_float2({far},-1.f);float t=hashf(v,8,78u);return metal::mk_float2(metal::mix({near},{far},t*t),floorf(h*900.f));'+s[e:]
    s=s.replace('metal::raytracing::primitive_acceleration_structure','int')
    m=re.search(r'metal::float3 window_sky\([^{}]*\{',s); s=s[:m.end()]+' tally.sky++;'+s[m.end():]
    s=re.sub(r'(?<![\w.])(\d+\.\d*(?:[eE][-+]?\d+)?|\.\d+)(?![\w.])',r'\1f',s)
    s=re.sub(r'static_cast<metal::(\w+)>\(',r'metal::mk_\1(',s)
    return re.sub(r'metal::((?:float|int|uint)[234])\(',r'metal::mk_\1(',s)
HEAD='#include "shim.h"\nstruct In{metal::float4 sun,origin,eye,paint,optics;metal::float3 p,n,dx,dy;float part,climate,fogr,seat,salt,fp;int scen;};struct Out{metal::float4 c;Tally t;};\n'
MAIN=r'''
Out run(const In&q){
 const int M=768*768+20480;static metal::float4 buf[M];static bool init=false;if(!init){init=true;for(int i=0;i<M;i++){float v[1]={(float)i};float h=hashf(v,1,5);buf[i]=metal::float4{h,0,(float)(400|(500<<12)),0};if(i>=589824)buf[i].x=buf[i].y=h<.5f?-99.f:900.f;if(i<4096)buf[i].w=(float)((int)(h*65535.f)|((3+(i%6))<<16));}}
 const type_15&B=*(const type_15*)buf;_mslBufferSizes z={1u<<24,1u<<24,1u<<24};
 metal::texture2d<float> n{1},h{2},tw{3},sv{4},rm{5};metal::depth2d<float> sh{6},dd{7},lf{8};metal::sampler s;
 Globals g;memset(&g,0,sizeof g);
 g.sun=q.sun;g.origin=q.origin;g.eye=q.eye;g.optics=q.optics;g.climate.x=q.climate;g.atmosphere.x=q.fogr;g.flap.w=1;g.seat.z=q.seat;
 for(int i=0;i<4;i++){g.body[i]=metal::float4{0,0,0,0};g.body[i][i]=1;g.light[i]=g.body[i]*.02f;g.vp[i]=g.inv[i]=g.district[i]=g.body[i];}
 g.canopy_origin.x=16384.f+589824.f;g_salt=q.salt;metal::ddx=q.dx;metal::ddy=q.dy;
 Surface f;memset(&f,0,sizeof f);f.p=q.p;f.n=q.n;f.paint=q.paint;f.part=q.part;f.local=q.part==3.5f?metal::float3(q.p-q.eye.xyz):q.p;
 tally=Tally{};Out o;
 if(q.scen>=5){metal::float3 c=facade_glass(q.p,q.n,q.paint.xyz,q.paint.w,q.fp,q.seat<0,g,n,s,h,tw,B,0,0,B,0,rm,z);o.c=metal::float4{c.x,c.y,c.z,1};}
 else if(q.scen==0)o.c=f1_landscape(f,g,n,s,h,tw,sh,s,sv,dd,B,0,0,B,0,rm,B,lf,z);
 else o.c=landscape(f,g,n,s,h,tw,sh,s,sv,dd,B,0,0,B,0,rm,B,lf,z);
 o.t=tally;return o;}
'''
DRIVER=HEAD+r'''
#include <random>
#include <cstdlib>
Tally tally;float g_salt;namespace metal{float3 ddx,ddy;}
Out ref(const In&);Out alt(const In&);
int main(int argc,char**argv){int dusk=atoi(argv[1]),N=atoi(argv[2]);std::mt19937 r(228406);auto U=[&](float a,float b){return a+(b-a)*(r()>>8)/16777216.f;};
 {float a[2]={1,2};unsigned long long x=0,y=0;chain(x,0,a,1);chain(x,0,a+1,1);chain(y,0,a+1,1);chain(y,0,a,1);if(x==y){puts("order-blind trace");return 2;}}
 const float tags[]={0,1,2,3,4,5,6,11,14,24,27,29,30,31,32,33,34,35,37,38,40,42,44,45,46,47,48,49,51,52,54,55,57,58,59,60,63,64,66,67};const int T=sizeof tags/4;
 const float parts[]={3.5f,8,1,3,9,85,86,0};
 metal::float3 sun=metal::normalize(dusk?metal::float3{-.86f,.27f,.43f}:metal::float3{.45f,.72f,-.52f});
 printf("[");
 for(int sc=0;sc<8;sc++){long diff=0,rt=0,cmp=0,nan=0,rays=0,edge=0,sky[2]={0,0};
  for(int i=0;i<N;i++){In q;memset(&q,0,sizeof q);q.scen=sc;q.sun=metal::float4{sun.x,sun.y,sun.z,dusk?.24f:1.f};
   q.eye=metal::float4{U(1940,2060),U(20,900),U(-2560,-2440),U(0,500)};
   q.optics=metal::float4{sc==3?0.f:sc==4?-1.f:1.f,1,0,0};q.origin=metal::float4{0,0,0,sc==2?1.f:0.f};
   float d=U(0,1);d=20+4000*d*d;float th=U(0,6.2831853f);q.p=q.eye.xyz+metal::float3{cosf(th)*d,-U(-.25f,.6f)*fminf(d,900.f),sinf(th)*d};
   float a0=U(0,6.2831853f);metal::float3 n=metal::normalize(metal::float3{cosf(a0),i%4?0.f:U(-.9f,.9f),sinf(a0)});if(metal::dot(n,q.p-q.eye.xyz)>0)n=-n;
   q.part=sc==0?3.5f:parts[i%8];q.paint=metal::float4{U(0,.6f),U(0,.6f),U(0,.6f),tags[(i/8)%T]};if(q.part==0||q.part==86)q.paint.w=U(0,1);
   if(sc>=5){float y=i%2?U(-.09f,.09f):-.04f+U(-1e-5f,1e-5f);if(i%3==0)y=U(-1,1);n=metal::float3{cosf(a0),0,sinf(a0)};q.p=q.eye.xyz+d*metal::normalize(metal::float3{cosf(th),y,sinf(th)});
     const float ox[]={1,1,0,-1,.5f};q.optics.x=ox[i%5];q.origin.w=(i/5)%3==0;q.paint.w=U(0,1);if(sc==6)n.x=NAN;edge+=fabsf(y+.04f)<2e-5f;}
   q.n=n;q.fp=U(.01f,3);q.seat=i%2?0.f:-6.f;q.climate=dusk?0.f:(float)(i%3);q.fogr=dusk||i%5?0.f:U(1000,16000);q.salt=(float)(i%97);
   if(sc==7){if(i%4==0)q.climate=NAN;if(i%4==1)q.climate=INFINITY;if(i%4==2)q.sun.w=NAN;if(i%4==3)q.sun.x=NAN;}
   q.dx=metal::float3{U(0,.4f),U(-.2f,.2f),U(0,.4f)};q.dy=metal::float3{0,U(.01f,.5f),0};
   Out x=ref(q),y=alt(q);bool eq=true,nn=false;for(int j=0;j<4;j++){bool a=x.c[j]!=x.c[j],b=y.c[j]!=y.c[j];nn|=a;eq&=a||b?a==b:!memcmp((float*)&x.c+j,(float*)&y.c+j,4);}
   diff+=!eq;nan+=nn;rt+=x.t.rt!=y.t.rt||x.t.shadow_ray!=y.t.shadow_ray;cmp+=x.t.cmp!=y.t.cmp||x.t.compare!=y.t.compare;rays+=x.t.shadow_ray;sky[0]+=x.t.sky;sky[1]+=y.t.sky;}
  printf("%s{\"n\":%d,\"diff\":%ld,\"rt_trace\":%ld,\"compare_trace\":%ld,\"nan\":%ld,\"rays\":%ld,\"edge\":%ld,\"window_sky\":[%ld,%ld]}",sc?",":"",N,diff,rt,cmp,nan,rays,edge,sky[0],sky[1]);}
 puts("]");}
'''
CC=['clang++','-std=c++17','-O1','-ffp-contract=off','-w','-I',str(HERE)]
def sh(cmd):
    p=subprocess.run(cmd,capture_output=True,text=True)
    if p.returncode: raise SystemExit(' '.join(cmd)[-300:]+'\n'+p.stdout[-300:]+p.stderr[:3000])
    return p.stdout
def obj(src,name,role):
    f=TMP/(name+'.cpp'); f.write_text(HEAD+'namespace '+name+'{using metal::operator*;\n'+port(src)+MAIN+'}\nOut '+role+'(const In&q){return '+name+'::run(q);}\n')
    sh(CC+['-c',str(f),'-o',str(f)+'.o']); return str(f)+'.o'
def mutants(s,g):
    def sw(o,n):
        assert g.count(o)==1,o; return g.replace(o,n)
    old='(_e173 < 0.5) {\n                float _e176 = town_sun('
    f1=g.index('inline metal::float4 f1_landscape('); at=g.index(old,f1)
    # the rejected rev-1 behaviour: same pixels, missing shadow queries
    drop=g[:at]+'((_e173 < 0.5) && !(((metal::rint(s_22.paint.w) == 32.0) || (metal::rint(s_22.paint.w) == 37.0)) && (metal::dot(n_27, g.sun.xyz) <= 0.0))) {\n                float _e176 = town_sun('+g[at+len(old):]
    return {'rev1_drops_town_sun':drop,
     'ray_bias':sw('reflectedHit(p_17, ray_3, limit_2, 0.11, nativeScene)','reflectedHit(p_17, ray_3, limit_2, 0.12, nativeScene)'),
     'no_ridge_guard':sw('if (a2_ridge || ','if ('),
     'sky_wide':sw('(blend_1 != 0.0)','(blend_1 > 0.2)'),
     'sky_always_skipped':sw('if (a2_ridge || !(ray_9.y < 0.0) || (blend_1 != 0.0)) {','if (false) {')}
IMPL=re.compile(r'\b(?:dfdx|dfdy|fwidth|gather\w*|calculate_\w*lod\w*|quad_\w+|sample_compare)\s*\(|\.\s*sample\s*\((?!.*metal::level\()')
def static(s,g):
    A,B=functions(s)['facade_glass']; A2,B2=functions(g)['facade_glass']
    r={'outside_facade_glass_identical':s[:A]==g[:A2] and s[B:]==g[B2:]}
    seq=lambda t:re.findall(r'\b(?:'+'|'.join(RTFN+['town_sun','detail_sun','city_query','city_ray','scene_ray','city_reflection','building_eclipse'])+r')\s*\([^;]*;',t)
    r['rt_call_text_same_order']=seq(s)==seq(g); r['rt_calls']=len(seq(s))
    sky,sp=closure(g,['window_sky']); bodies=''.join(g[a:b] for k,(a,b) in sp.items() if k in sky)
    r['window_sky_functions']=len(sky); r['window_sky_implicit']=len(IMPL.findall(bodies)); r['window_sky_rt']=sorted(sky&set(RTFN))
    def sites(t):
        seen,sp=closure(t,['f1_landscape','landscape']); return [(k,x.strip()) for k in sorted(seen) for x in t[slice(*sp[k])].splitlines() if IMPL.search(x)]
    a,b=sites(s),sites(g); r['implicit_sites_full_landscape']=len(a); r['implicit_sites_same']=a==b
    return r
def rejected(s,g,lib):
    n=0; other='clear_dusk' if lib=='daylight' else 'daylight'
    for x,l in ((s+' ',lib),(g,lib),(s,other),(s.replace('window_sky','window_skx'),lib),(b'',lib),(None,'hardware'),(s,None)):
        try: C.transform(x,l)
        except ValueError: n+=1
    return [n,7]
if __name__=='__main__':
    N=int(sys.argv[1]) if len(sys.argv)>1 else 16000; TMP.mkdir(exist_ok=True); rep={}
    for lib in ('hardware','night','nocturnal'):
        t=(R2/(lib+'.metal')).read_text(); rep['passthrough_'+lib]=C.transform(t,lib)==t
    with ThreadPoolExecutor(4) as ex:
        dr=TMP/'driver.cpp'; dr.write_text(DRIVER); fut={('driver',''):ex.submit(sh,CC+['-c',str(dr),'-o',str(dr)+'.o'])}; src={}
        for lib in C.BASE:
            s=(R2/(lib+'.metal')).read_text(); g=C.transform(s,lib); src[lib]=(s,g)
            (HERE/(lib+'.metal')).write_text(g); (HERE/(lib+'.diff')).write_text(''.join(difflib.unified_diff(s.splitlines(1),g.splitlines(1),'F/'+lib,'A2r2/'+lib)))
            fut[lib,'F']=ex.submit(obj,s,'F_'+lib,'ref')
            for k,v in {'same':g,**mutants(s,g)}.items(): fut[lib,k]=ex.submit(obj,v,'X_'+lib+'_'+k,'alt')
        done={k:f.result() for k,f in fut.items()}
        def go(key):
            lib,k=key; out=TMP/('t_'+lib+'_'+k); sh(CC[:1]+[str(dr)+'.o',done[lib,'F'],done[key],'-o',str(out)])
            return json.loads(sh([str(out),str(int(lib=='clear_dusk')),str(N if k=='same' else 3000)]))
        keys=[k for k in done if k[1] not in ('','F')]; res=dict(zip(keys,ex.map(go,keys)))
    ok=all(rep.values())
    for lib in C.BASE:
        s,g=src[lib]; t=res[lib,'same']; st=static(s,g); rj=rejected(s,g,lib)
        mu={k:{f:sum(x[f] for x in res[lib,k]) for f in ('diff','rt_trace')} for l,k in keys if l==lib and k!='same'}
        rep[lib]=dict(sha=hashlib.sha256(g.encode()).hexdigest(),static=st,rejected=rj,scenarios=dict(zip(SCEN,t)),mutants=mu)
        ok&=all(x['diff']==x['rt_trace']==x['compare_trace']==0 for x in t[:7]) and t[7]['rt_trace']==0 and all(x['nan']==0 for x in t[:6]) and t[6]['window_sky'][0]==t[6]['window_sky'][1]==N and t[5]['edge']>0
        ok&=all(t[i]['window_sky'][1]<t[i]['window_sky'][0] for i in (0,1,4,5)) and all(t[i]['window_sky'][0]==t[i]['window_sky'][1]>0 for i in (2,3))
        ok&=mu['rev1_drops_town_sun']['diff']==0<mu['rev1_drops_town_sun']['rt_trace'] and mu['ray_bias']['rt_trace']>0 and all(mu[k]['diff']>0==mu[k]['rt_trace'] for k in ('no_ridge_guard','sky_wide','sky_always_skipped'))
        ok&=rj==[7,7] and st['outside_facade_glass_identical'] and st['rt_call_text_same_order'] and st['window_sky_implicit']==0 and not st['window_sky_rt'] and st['implicit_sites_same'] and st['implicit_sites_full_landscape']>0
    (HERE/'check.json').write_text(json.dumps(rep,indent=1)); print(json.dumps(rep,indent=1)); print('PASS' if ok else 'FAIL'); sys.exit(not ok)
