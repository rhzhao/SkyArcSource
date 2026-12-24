"""Run the real F / A2 f1_landscape source on the CPU, compare output bits, and run mutants."""
import re,sys,subprocess,json,hashlib
from pathlib import Path
import candidate as C
HERE=Path(__file__).resolve().parent; TMP=HERE/'tmp'; TMP.mkdir(exist_ok=True)
R2=Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/227/OldTown/R2')
FN=re.compile(r'(?m)^(?:__attribute__\(\(noinline\)\) |inline )?[\w:]+\s+(\w+)\s*\([^{};]*\)\s*\{')
def port(s):
    s=re.sub(r'//[^\n]*','',s).replace('#include <metal_raytracing>','').replace('#include <metal_stdlib>','').replace('#include <simd/simd.h>','')
    s=s.replace('using metal::uint;','')
    cut=re.search(r'(?m)^struct \w+(?:Input|Output) \{|^(?:vertex|fragment|kernel) ',s).start()
    s=s[:cut]
    spans={}
    for m in FN.finditer(s): spans[m.group(1)]=(m.start(),s.find('\n}\n',m.start())+3)
    seen=set(); work=['f1_landscape']
    while work:
        k=work.pop()
        if k in seen: continue
        seen.add(k); a,b=spans[k]
        work+=[f for f in re.findall(r'(?<![:.\w])(\w+)\s*\(',s[a:b]) if f in spans]
    for k,(a,b) in sorted(spans.items(),key=lambda x:-x[1][0]):
        if k not in seen: s=s[:a]+s[b:]
    for m in reversed(list(FN.finditer(s))):              # hardware traversal -> deterministic hit
        e=s.find('\n}\n',m.start())
        body=s[m.end():e]
        if 'intersector<' in body or 'intersection_query<' in body:
            args=re.findall(r'(\w+)\s*(?:,|\n\))',s[m.start():m.end()])
            o,d,far,near=args[:4]; kind='shadow_ray' if 'Any' in m.group(1) or m.group(1)=='nativeHit' else 'reflect_ray'
            s=s[:m.end()]+f'\n tally.{kind}++; float v[8]={{{o}.x,{o}.y,{o}.z,{d}.x,{d}.y,{d}.z,{far},g_salt}};float h=hashf(v,8,77u);if(h<.45f)return mk_float2({far},-1.f);float t=hashf(v,8,78u);return mk_float2(metal::mix({near},{far},t*t),floorf(h*900.f));'+s[e:]
    s=s.replace('metal::raytracing::primitive_acceleration_structure','int')
    m=re.search(r'metal::float3 window_sky\([^{}]*\{',s); s=s[:m.end()]+' tally.sky++;'+s[m.end():]
    s=re.sub(r'(?<![\w.])(\d+\.\d*(?:[eE][-+]?\d+)?|\.\d+)(?![\w.])',r'\1f',s)
    s=re.sub(r'static_cast<metal::(\w+)>\(',r'metal::mk_\1(',s)
    s=re.sub(r'metal::((?:float|int|uint)[234])\(',r'metal::mk_\1(',s)
    s=re.sub(r'metal::mk_(\w+)',r'mk_\1',s)
    return s
MAIN=r'''
Out OUTNAME(const In&q){
 static metal::float4 buf[768*768+20480]; static bool init=false; if(!init){init=true;for(int i=0;i<768*768+20480;i++){float v[1]={(float)i};float h=hashf(v,1,5);buf[i]=metal::float4{0,0,(float)((400|(500<<12))),0};buf[i].x=h;buf[i].y=0; if(i>=589824){buf[i].x=buf[i].y=h<.5f?-99.f:900.f;} if(i<4096)buf[i].w=(float)((int)(h*65535.f)|((3+(i%6))<<16));}}
 const type_15&B=*(const type_15*)buf; _mslBufferSizes z={1u<<24,1u<<24,1u<<24};
 metal::texture2d<float> n{1},h{2},tw{3},sv{4},rm{5};metal::depth2d<float> sh{6},dd{7},lf{8};metal::sampler s;
 Globals g; memset(&g,0,sizeof g);
 g.sun=q.sun;g.origin=q.origin;g.eye=q.eye;g.optics=metal::float4{1,1,0,0};g.climate.x=q.climate;g.atmosphere.x=q.fogr;g.flap.w=1;g.seat.z=q.seat;
 for(int i=0;i<4;i++){g.body[i]=metal::float4{0,0,0,0};g.body[i][i]=1;g.light[i]=g.body[i]*.02f;g.vp[i]=g.body[i];g.inv[i]=g.body[i];g.district[i]=g.body[i];}
 g.leaf_center=metal::float4{0,0,0,0};g.canopy_origin.x=16384.f+589824.f;g_salt=q.salt;metal::ddx=q.dx;metal::ddy=q.dy;
 Surface f; memset(&f,0,sizeof f);f.p=q.p;f.n=q.n;f.paint=q.paint;f.local=q.p-q.eye.xyz;f.part=q.part;
 tally=Tally{};
 Out o;o.c=f1_landscape(f,g,n,s,h,tw,sh,s,sv,dd,B,0,0,B,0,rm,B,lf,z);o.t=tally;return o;}
'''
HEAD='#include "shim.h"\nstruct In{metal::float4 sun,origin,eye,paint;metal::float3 p,n,dx,dy;float part,climate,fogr,seat,salt;};struct Out{metal::float4 c;Tally t;};\n'
DRIVER=HEAD+r'''
#include <random>
#include <vector>
#include <cstdlib>
Tally tally;float g_salt;namespace metal{float3 ddx,ddy;}
Out ref(const In&);Out alt(const In&);
int main(int argc,char**argv){int dusk=atoi(argv[1]),N=atoi(argv[2]);std::mt19937 r(228406);auto U=[&](float a,float b){return a+(b-a)*(r()>>8)/16777216.f;};
 float tags[]={0,1,2,3,4,5,6,11,14,24,27,29,30,31,32,33,34,35,37,38,40,42,44,45,46,47,48,49,51,52,54,55,57,58,59,60,63,64,66,67};int T=sizeof tags/4;
 long bad=0,nonfinite=0,all=0;printf("{\"tags\":{");
 for(int k=0;k<T;k++){long diff=0,back=0,down=0,saveS=0;Tally a={},b={};long glassBack=0;Tally ab={},bb={};
  for(int i=0;i<N;i++){In q;memset(&q,0,sizeof q);
   metal::float3 sun=dusk?metal::float3{-.86f,.27f,.43f}:metal::float3{.45f,.72f,-.52f};sun=metal::normalize(sun);q.sun=metal::float4{sun.x,sun.y,sun.z,dusk?.24f:1.f};
   q.eye=metal::float4{U(-60,60),U(20,900),U(-60,60),U(0,500)};q.origin=metal::float4{0,0,0,0};
   float d=U(0,1);d=20+4000*d*d;float th=U(0,6.2831853f);q.p=q.eye.xyz+metal::float3{cosf(th)*d,-U(-.25f,.6f)*fminf(d,900.f),sinf(th)*d};
   float a0=U(0,6.2831853f);metal::float3 n={cosf(a0),i%4?0.f:U(-.9f,.9f),sinf(a0)};if(i%17==0)n=metal::normalize(metal::float3{-sun.z,0,sun.x});q.n=metal::normalize(n);
   if(metal::dot(q.n,q.p-q.eye.xyz)>0)q.n=-q.n;
   q.p.x+=2000;q.p.z-=2500;q.eye.x+=2000;q.eye.z-=2500;q.seat=i%2?0.f:-6.f;
   q.paint=metal::float4{U(0,.6f),U(0,.6f),U(0,.6f),tags[k]};q.part=3.5f;q.climate=dusk?0.f:(float)(i%3);q.fogr=dusk||i%5?0.f:U(1000,16000);q.salt=(float)(i%97);
   q.dx=metal::float3{U(0,.4f),U(-.2f,.2f),U(0,.4f)};q.dy=metal::float3{0,U(.01f,.5f),0};
   Out x=ref(q),y=alt(q);all++;
   bool fin=true;for(int j=0;j<4;j++)fin&=std::isfinite(x.c[j]);nonfinite+=!fin;
   bool eq=true;for(int j=0;j<4;j++)eq&=!memcmp((float*)&x.c+j,(float*)&y.c+j,4);
   diff+=!eq;metal::float3 nn=q.n;bool bk=metal::dot(nn,sun)<=0;back+=bk;
   #define ADD(D,S) D.shadow_ray+=S.shadow_ray;D.reflect_ray+=S.reflect_ray;D.sample+=S.sample;D.compare+=S.compare;D.read+=S.read;D.sky+=S.sky;
   ADD(a,x.t)ADD(b,y.t)if(bk){ADD(ab,x.t)ADD(bb,y.t)}
  }
  bad+=diff;printf("%s\"%g\":{\"n\":%d,\"back\":%ld,\"diff\":%ld,\"shadow_rays\":[%ld,%ld],\"reflect_rays\":[%ld,%ld],\"samples\":[%ld,%ld],\"compares\":[%ld,%ld],\"window_sky\":[%ld,%ld]}",k?",":"",tags[k],N,back,diff,a.shadow_ray,b.shadow_ray,a.reflect_ray,b.reflect_ray,a.sample,b.sample,a.compare,b.compare,a.sky,b.sky);}
 printf("},\"cases\":%ld,\"nonfinite\":%ld,\"diff\":%ld}\n",all,nonfinite,bad);}
'''
CC=['clang++','-std=c++17','-O1','-ffp-contract=off','-w','-I',str(HERE)]
def obj(src,name):
    f=TMP/(name+'.cpp'); body=port(src)
    f.write_text(HEAD+'namespace '+name+'{using metal::operator*;\n'+re.sub(r'(?<![\w.:>])mk_(\w+)\(',r'metal::mk_\1(',body)+MAIN.replace('OUTNAME','run').replace('mk_','metal::mk_')+'}\nOut ROLE(const In&q){return '+name+'::run(q);}\n')
    return f
def run(lib,a,b,tag,n):
    out=TMP/('t_'+tag); objs=[]
    for role,s,nm in (('ref',a,'F_'+lib),('alt',b,'X_'+tag)):
        f=obj(s,nm); o=f.with_suffix('.'+role+'.o')
        p=subprocess.run(CC+['-DROLE='+role,'-c',str(f),'-o',str(o)],capture_output=True,text=True)
        if p.returncode: print(p.stderr[:6000]); sys.exit(1)
        objs.append(str(o))
    d=TMP/('driver_'+tag+'.cpp'); d.write_text(DRIVER)
    subprocess.run(CC+[str(d)]+objs+['-o',str(out)],check=True)
    return json.loads(subprocess.run([str(out),str(int(lib=='clear_dusk')),str(n)],capture_output=True,text=True,check=True).stdout)
def mutants(g):
    def sw(o,n):
        assert g.count(o)==1,o; return g.replace(o,n)
    gate='((a2_tag == 32.0) || (a2_tag == 37.0) || (a2_tag == 59.0) || (a2_tag == 63.0))'
    return {
     'all_materials':sw(gate,'true'),                                   # brick uses visibility in ambient
     'front_facing':sw('g.sun.xyz) <= 0.0);','g.sun.xyz) <= 0.35);'),
     'kovik_opaque':sw('(a2_tag == 59.0)','(a2_tag == 58.0)'),
     'sky_wide':sw('!(ray_9.y < 0.0) || (blend_1 != 0.0)','!(ray_9.y < 0.0) || (blend_1 > 0.2)'),
     'sky_always':sw('if (a2_ridge || !(ray_9.y < 0.0) || (blend_1 != 0.0)) {','if (false) {')}
def check(lib,n):
    s=(R2/(lib+'.metal')).read_text(); g=C.transform(s,lib)
    assert g==C.transform(s,lib) and g==(HERE/(lib+'.metal')).read_text()
    r=dict(sha=hashlib.sha256(g.encode()).hexdigest(),same=run(lib,s,g,lib+'_A2',n))
    r['F_vs_F']=run(lib,s,s,lib+'_FF',300)['diff']
    r['sun_only']=run(lib,s,C.cut_sun(s),lib+'_sun',n)['diff']; r['sky_only']=run(lib,s,C.cut_sky(s),lib+'_sky',n)['diff']
    r['mutants']={k:run(lib,s,v,lib+'_'+k,600)['diff'] for k,v in mutants(g).items()}
    rej=0
    for bad,l in ((s+' ',lib),(g,lib),(s,'night'),(s,'daylight' if lib!='daylight' else 'clear_dusk'),(s.replace('town_sun','town_sum'),lib)):
        try:C.transform(bad,l)
        except ValueError:rej+=1
    r['rejected_inputs']=[rej,5]
    t=r['same']; print(lib,'cases',t['cases'],'nonfinite',t['nonfinite'],'diff',t['diff'],'FF',r['F_vs_F'],'sun',r['sun_only'],'sky',r['sky_only'],'mutants',r['mutants'],'rejected',rej)
    for k in ('1','32','37','59','63','58','38'):print('  ',k,t['tags'][k])
    return r
if __name__=='__main__':
    from concurrent.futures import ThreadPoolExecutor
    n=int(sys.argv[1]) if len(sys.argv)>1 else 3000; rep={}
    with ThreadPoolExecutor(2) as pool: rep=dict(zip(C.BASE,pool.map(lambda l:check(l,n),C.BASE)))
    (HERE/'cpu_check.json').write_text(json.dumps(rep,indent=1))
    ok=all(r['same']['diff']==r['F_vs_F']==r['sun_only']==r['sky_only']==r['same']['nonfinite']==0 and min(r['mutants'].values())>0 and r['rejected_inputs']==[5,5] for r in rep.values())
    print('PASS' if ok else 'FAIL'); sys.exit(not ok)
