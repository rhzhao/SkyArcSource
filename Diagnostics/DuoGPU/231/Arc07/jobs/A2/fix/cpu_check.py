"""CPU run of real F / private-chain f1_landscape source with mocked ray hits. Harness adapted from 228 jobs/A2/cpu_check.py."""
import re,sys,subprocess,json,hashlib
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
import ablate
sys.path.insert(0,str(Path(__file__).resolve().parent))
import hlp
HERE=Path(__file__).resolve().parent; TMP=HERE/'tmp'; TMP.mkdir(exist_ok=True)
F=Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/work/f230/graphics/src/apple/bench219/F')
NAMES=list(ablate.LEAVES)
FN=re.compile(r'(?m)^(?:__attribute__\(\(noinline\)\) |inline )?[\w:]+\s+(\w+)\s*\([^{};]*\)\s*\{')
def port(s,root):
    if hlp.BANNER in s:                                     # appended copies go before the entry structs
        s,t=s.split(hlp.BANNER); k=re.search(r'(?m)^struct \w+(?:Input|Output) \{|^(?:vertex|fragment|kernel) ',s).start()
        s=s[:k]+t[:t.index('fragment ')]+s[k:]
    s=re.sub(r'//[^\n]*','',s).replace('#include <metal_raytracing>','').replace('#include <metal_stdlib>','').replace('#include <simd/simd.h>','')
    s=s.replace('using metal::uint;','')
    cut=re.search(r'(?m)^struct \w+(?:Input|Output) \{|^(?:vertex|fragment|kernel) ',s).start()
    s=s[:cut]
    spans={}
    for m in FN.finditer(s): spans[m.group(1)]=(m.start(),s.find('\n}\n',m.start())+3)
    seen=set(); work=[root]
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
            early=re.match(r'\s*if \(FRQ_FACADE_NO_RT\)[^\n]*\n',body); early=early[0] if early else ''
            s=s[:m.end()]+early+f'\n leafc[{NAMES.index(m.group(1))}]++;if(g_miss)return mk_float2({far},-1.f);tally.{kind}++; float v[8]={{{o}.x,{o}.y,{o}.z,{d}.x,{d}.y,{d}.z,{far},g_salt}};float h=hashf(v,8,77u);if(h<.45f)return mk_float2({far},-1.f);float t=hashf(v,8,78u);return mk_float2(metal::mix({near},{far},t*t),floorf(h*900.f));'+s[e:]
    s=s.replace('metal::raytracing::primitive_acceleration_structure','int')
    m=re.search(r'metal::float3 window_sky\([^{}]*\{',s); s=s[:m.end()]+' tally.sky++;'+s[m.end():]
    s=re.sub(r'(?<![\w.])(\d+\.\d*(?:[eE][-+]?\d+)?|\.\d+)(?![\w.])',r'\1f',s)
    s=re.sub(r'static_cast<metal::(\w+)>\(',r'metal::mk_\1(',s)
    s=re.sub(r'metal::((?:float|int|uint)[234])\(',r'metal::mk_\1(',s)
    s=re.sub(r'metal::mk_(\w+)',r'mk_\1',s)
    return s
MAIN=r'''
Out OUTNAME(const In&q){
 static metal::float4 buf[768*768+20480]; static bool init=false; if(!init){init=true;for(int i=0;i<768*768+20480;i++){float v[1]={(float)i};float h=hashf(v,1,5);buf[i]=metal::float4{0,0,(float)((400|(500<<12))),0};buf[i].x=h;buf[i].y=0; if(i>=589824){buf[i].x=buf[i].y=h<.5f?-99.f:900.f;} if(i<18)buf[i]=metal::float4{i%2?20.f:-20.f,i%2?20.f:-20.f,i%2?20.f:-20.f,1.f};else if(i<4096)buf[i].w=(float)((int)(h*65535.f)|((3+(i%6))<<16));}}
 const type_15&B=*(const type_15*)buf; _mslBufferSizes z={1u<<24,1u<<24,1u<<24};
 metal::texture2d<float> n{1},h{2},tw{3},sv{4},rm{5};metal::depth2d<float> sh{6},dd{7},lf{8};metal::sampler s;
 Globals g; memset(&g,0,sizeof g);
 g.sun=q.sun;g.origin=q.origin;g.eye=q.eye;g.optics=metal::float4{1,1,0,0};g.climate.x=q.climate;g.atmosphere.x=q.fogr;g.flap.w=q.flap;g.canopy_origin.z=q.canopy;g.seat.z=q.seat;
 for(int i=0;i<4;i++){g.body[i]=metal::float4{0,0,0,0};g.body[i][i]=1;g.light[i]=g.body[i]*.02f;g.vp[i]=g.body[i];g.inv[i]=g.body[i];g.district[i]=g.body[i];}
 g.leaf_center=metal::float4{0,0,0,0};g.canopy_origin.x=16384.f+589824.f;g_salt=q.salt;metal::ddx=q.dx;metal::ddy=q.dy;
 Surface f; memset(&f,0,sizeof f);f.p=q.p-q.origin.xyz;f.n=q.n;f.paint=q.paint;f.local=q.p-q.eye.xyz-q.origin.xyz;f.part=q.part;
 tally=Tally{};memset(leafc,0,sizeof leafc);
 Out o;o.c=f1_landscape(f,g,n,s,h,tw,sh,s,sv,dd,B,0,0,B,0,rm,B,lf,z);o.t=tally;memcpy(o.l,leafc,sizeof leafc);return o;}
'''
HEAD='#include "shim.h"\nstruct In{metal::float4 sun,origin,eye,paint;metal::float3 p,n,dx,dy;float part,climate,fogr,seat,salt,optics_x,flap,canopy;};struct Out{metal::float4 c;Tally t;long l[6];};extern long leafc[6];extern bool g_miss,g_helper;namespace metal{inline bool simd_is_helper_thread(){return g_helper;}}\n'
DRIVER=HEAD+r'''
#include <random>
#include <vector>
#include <cstdlib>
Tally tally;float g_salt;long leafc[6];bool g_miss,g_helper;namespace metal{float3 ddx,ddy;}
Out ref(const In&);Out alt(const In&);
int main(int argc,char**argv){int dusk=atoi(argv[1]),N=atoi(argv[2]);int refmiss=atoi(argv[3]);long L[2][6]={};std::mt19937 r(228406);auto U=[&](float a,float b){return a+(b-a)*(r()>>8)/16777216.f;};
 float tags[]={TAGLIST};int T=sizeof tags/4;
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
   q.optics_x=1;q.flap=i%2?0.f:1.f;q.canopy=i%3?1.f:0.f;if(i%7==0){q.origin.xyz=q.p+q.n*U(3,9)+metal::float3{U(-3,3),U(-3,3),U(-3,3)};q.eye.xyz-=q.origin.xyz;q.canopy=0;}g_miss=false;g_helper=false;Out x=ref(q);g_helper=refmiss;Out y=alt(q);g_helper=false;all++;for(int j=0;j<6;j++){L[0][j]+=x.l[j];L[1][j]+=y.l[j];}
   bool fin=true;for(int j=0;j<4;j++)fin&=std::isfinite(x.c[j]);nonfinite+=!fin;
   bool eq=true;for(int j=0;j<4;j++)eq&=!memcmp((float*)&x.c+j,(float*)&y.c+j,4);
   diff+=!eq;metal::float3 nn=q.n;bool bk=metal::dot(nn,sun)<=0;back+=bk;
   #define ADD(D,S) D.shadow_ray+=S.shadow_ray;D.reflect_ray+=S.reflect_ray;D.sample+=S.sample;D.compare+=S.compare;D.read+=S.read;D.sky+=S.sky;
   ADD(a,x.t)ADD(b,y.t)if(bk){ADD(ab,x.t)ADD(bb,y.t)}
  }
  bad+=diff;printf("%s\"%g\":{\"n\":%d,\"back\":%ld,\"diff\":%ld,\"shadow_rays\":[%ld,%ld],\"reflect_rays\":[%ld,%ld],\"samples\":[%ld,%ld],\"compares\":[%ld,%ld],\"window_sky\":[%ld,%ld]}",k?",":"",tags[k],N,back,diff,a.shadow_ray,b.shadow_ray,a.reflect_ray,b.reflect_ray,a.sample,b.sample,a.compare,b.compare,a.sky,b.sky);}
 printf("},\"leaf\":[[%ld,%ld,%ld,%ld,%ld,%ld],[%ld,%ld,%ld,%ld,%ld,%ld]]",L[0][0],L[0][1],L[0][2],L[0][3],L[0][4],L[0][5],L[1][0],L[1][1],L[1][2],L[1][3],L[1][4],L[1][5]);printf(",\"cases\":%ld,\"nonfinite\":%ld,\"diff\":%ld}\n",all,nonfinite,bad);}
'''
CC=['clang++','-std=c++17','-O1','-ffp-contract=off','-w','-I',str(HERE)]
def obj(src,name,root):
    f=TMP/(name+'.cpp'); body=port(src,root)
    f.write_text(HEAD+'namespace '+name+'{using metal::operator*;\n'+re.sub(r'(?<![\w.:>])mk_(\w+)\(',r'metal::mk_\1(',body)+MAIN.replace('OUTNAME','run').replace('f1_landscape(',root+'(').replace('mk_','metal::mk_')+'}\nOut ROLE(const In&q){return '+name+'::run(q);}\n')
    return f



GLASS='32,37,59,63'; WINDOW='1,2,4,5'; OTHER='0,3,31,33,40,43,46,48,49,54,58,60,65,66'
REFL=('airHit','reflectedHit','reliefHit'); SUN=('nativeAny','nativeHit','reliefAny'); PRIV='hlp_f1_landscape'
GATE='if (!metal::simd_is_helper_thread()) _e166'
def run(tag,a,ra,b,rb,n,helper,tags,flat=False):
    drv=DRIVER.replace('TAGLIST',tags)
    if flat: drv=drv.replace('Out y=alt(q);','In w=q;w.dx=w.dy=metal::float3{0,0,0};Out y=alt(w);{static int once=0;bool df=false;for(int j=0;j<3;j++)df|=fabsf(x.c[j]-y.c[j])>1.f/255;if(df&&!once++)fprintf(stderr,"tag %g fwidth %.3f rgb %.4f %.4f %.4f -> %.4f %.4f %.4f\\n",tags[k],(double)metal::length(metal::abs(q.dx)+metal::abs(q.dy)),x.c[0],x.c[1],x.c[2],y.c[0],y.c[1],y.c[2]);}')
    objs=[]
    for role,src,nm,root in (('ref',a,'F_'+tag,ra),('alt',b,'X_'+tag,rb)):
        f=obj(src,nm,root); o=f.with_suffix('.o')
        p=subprocess.run(CC+['-DROLE='+role,'-c',str(f),'-o',str(o)],capture_output=True,text=True)
        if p.returncode: print(p.stderr[:3000]); sys.exit(1)
        objs.append(str(o))
    d=TMP/('driver_'+tag+'.cpp'); d.write_text(drv); out=TMP/('t_'+tag)
    subprocess.run(CC+[str(d)]+objs+['-o',str(out)],check=True)
    pr=subprocess.run([str(out),'0',str(n),str(int(helper))],capture_output=True,text=True,check=True); r=json.loads(pr.stdout)
    return dict(note=pr.stderr.strip(),cases=r['cases'],diff=r['diff'],nonfinite=r['nonfinite'],F=dict(zip(NAMES,r['leaf'][0])),X=dict(zip(NAMES,r['leaf'][1])))
def job(a):
    k,n=a; s=(F/'daylight.metal').read_text(); C=hlp.transform(s,'daylight','COPY'); P=hlp.transform(s,'daylight','HLP'); O='f1_landscape'
    assert P.count(GATE)==1
    m=lambda new:P.replace(GATE,new)
    old=s.replace(hlp.OLD,hlp.NEW); assert old!=s        # the returned draft: shared facade_glass edited in place
    T={'copy_covered_glass':(C,PRIV,0,GLASS),'copy_covered_window':(C,PRIV,0,WINDOW),'copy_covered_other':(C,PRIV,0,OTHER),'copy_helper_glass':(C,PRIV,1,GLASS),
       'hlp_covered_glass':(P,PRIV,0,GLASS),'hlp_covered_window':(P,PRIV,0,WINDOW),'hlp_covered_other':(P,PRIV,0,OTHER),
       'hlp_helper_glass':(P,PRIV,1,GLASS),'hlp_helper_other':(P,PRIV,1,OTHER),
       'shared_path_in_new_lib':(P,O,1,GLASS),'shared_path_in_old_draft':(old,O,1,GLASS),
       'mut_inverted':(m(GATE.replace('!','')),PRIV,0,GLASS),'mut_skip_all':(m('if (false) _e166'),PRIV,0,GLASS),'mut_ungated':(m('_e166'),PRIV,1,GLASS)}
    if k=='mut_gate_before_gradient': return k,run(k,s,O,P,PRIV,n,0,GLASS,True)
    x,root,h,t=T[k]; return k,run(k,s,O,x,root,n,h,t)
KINDS=['copy_covered_glass','copy_covered_window','copy_covered_other','copy_helper_glass','hlp_covered_glass','hlp_covered_window','hlp_covered_other','hlp_helper_glass','hlp_helper_other',
       'shared_path_in_new_lib','shared_path_in_old_draft','mut_inverted','mut_skip_all','mut_ungated','mut_gate_before_gradient']
if __name__=='__main__':
    from concurrent.futures import ThreadPoolExecutor
    n=int(sys.argv[1]) if len(sys.argv)>1 else 6000; R={}; ok=True
    with ThreadPoolExecutor(6) as p:
        for k,r in p.map(job,[(k,n) for k in KINDS]):
            R[k]=r; same=r['F']==r['X']; zero=not any(r['X'][q] for q in REFL)
            if k in('hlp_helper_glass','shared_path_in_old_draft'): good=zero and all(r['F'][q]>0 for q in REFL) and all(r['F'][q]==r['X'][q] for q in SUN)
            elif k=='mut_ungated': good=not zero
            elif k.startswith('mut'): good=r['diff']>0
            else: good=r['diff']==0 and same and sum(r['F'].values())>0
            ok&=good; print('PASS' if good else 'FAIL',k,'cases',r['cases'],'diff',r['diff'],'nonfinite',r['nonfinite'],'F',list(r['F'].values()),'X',list(r['X'].values()),r['note'],flush=True)
    h=R['hlp_helper_glass']; pre=sum(h['X'][q] for q in SUN); cut=sum(h['F'][q] for q in REFL)
    print(f"helper lanes {h['cases']}: before the gate {pre} sun rays, behind the gate {cut} reflection rays")
    print(f"  if helpers run to the end in F:        HLP removes {cut}, adds 0")
    print(f"  if F already stops them after the last gradient consumer and the test keeps them alive: HLP removes 0, adds {pre}")
    (HERE/'cpu.json').write_text(json.dumps(R,indent=1)); print('order',NAMES); print('ALL PASS' if ok else 'FAILED'); sys.exit(not ok)
