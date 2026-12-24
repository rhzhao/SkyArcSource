"""Differential run of the actual water text (F vs A5) on the CPU, plus negative controls."""
import re,subprocess,sys,json
from pathlib import Path
P=Path(__file__).resolve().parent; sys.path.insert(0,str(P)); import candidate as c
F=Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/227/OldTown/R2')
KEEP='sat sq noise noise3_ fbm bed rotate gradient packet swell surface_swell swell_fade swell_depth ocean no_direct_sun period_has sunset at_night afterglow moon_strength water_light shore_wash wash_phase tonemap sunColor horizon twilight water_reflection_visibility moon_water skyBase scene_ray'.split()
def fn(s,n):
    m=re.search(r'^(?:fragment )?[A-Za-z_:0-9]+ '+n+r'\($',s,re.M)
    return s[m.start():s.index('\n}\n',m.start())+3] if m else ''
def lake(s):
    b=fn(s,'landscape'); a=b.index('    if (s_22.part == 7.0) {'); e=b.index('return _e1022;',a)
    return ('metal::float4 lake(Surface s_22, metal::float3 p_72, float dist_16, float footprint_1, float light_5, float vis_3, constant Globals& g, metal::texture2d<float, metal::access::sample> noise_tex, metal::sampler repeat_samp, metal::texture2d<float, metal::access::sample> height_tex, metal::texture2d<float, metal::access::sample> twilight_map, metal::texture2d<float, metal::access::sample> sky_volume, device type_15 const& vehicleColors, int nativeVehicle, int nativeScene, device type_15 const& surfaceColors, int nativeRelief, metal::texture2d<float, metal::access::sample> ridge_mask, constant _mslBufferSizes& _buffer_sizes) {\n'
     'bool _e90 = false; float foam_1 = 0.0; metal::float3 froth_color = metal::float3(0.62, 0.75, 0.76); metal::float3 surface = metal::float3(0.0);\n'+b[a:e]+'return _e1022; }\n return metal::float4(0.0); }\n')
def cpp(s,ns):
    head=s[s.index('struct _mslBufferSizes'):s.index('constant float PI')]
    head=re.sub(r'struct (type_2[023]|Facade|type_17|type_18|LeafDepth|Particle|Flame|Crest|Eddy|TrailIn|Survey|MistPixel) \{.*?\n\};\n','',head,flags=re.S)
    const='\n'.join(l for l in s.splitlines() if re.match(r'constant (float|uint|metal::float3) ',l))
    body=[]
    for k in KEEP:
        body.append(fn(s,k))
    protos=[re.sub(r'\) \{.*',');',t[:t.index(') {')+3],flags=re.S) for t in body if t]
    io=s[s.index('struct sea_fsInput'):s.index('fragment sea_fsOutput sea_fs(')]
    t=head+const+'\n@STUBS@\n'+'\n'.join(protos)+'\n'+'\n'.join(body)+io+fn(s,'sea_fs')+lake(s)
    t=re.sub(r'\[\[.*?\]\]','',t).replace('fragment ','').replace('constant _msl','const _msl').replace('constant Globals&','const Globals&')
    t=re.sub(r'^constant ','static const ',t,flags=re.M).replace('device type_15 const&','const type_15&')
    t=re.sub(r'(?<![\w.])(\d+\.\d*(?:e[-+]?\d+)?)(?![\w.])',r'\1f',t)
    t=re.sub(r'metal::float([234])\(',r'metal::mk\1(',t).replace('metal::int2(','mki2(').replace('metal::uint2(','mku2(')
    t=t.replace('static_cast<metal::int2>(uv_5)','mki2((int)uv_5.x,(int)uv_5.y)')
    t=re.sub(r'(\w+)\.inner\[0\]',r'\1.inner[0]',t)
    return f'namespace {ns} {{ using namespace S;\n'+t.replace('@STUBS@','#include "stubs.h"')+'}\n'
STUBS='''
#define TAIL const Globals&, metal::texture2d<float,0>, metal::sampler
inline metal::float3 sky_from(metal::float3 w,metal::float3 r,TAIL,metal::texture2d<float,0>){return metal::mk3(.3f+.2f*r.x,.4f+.3f*r.y,.5f+.1f*r.z);}
inline metal::float3 fog(metal::float3 c,metal::float3 p,TAIL,metal::texture2d<float,0>,metal::texture2d<float,0>){return c;}
inline metal::float3 water_radiance(metal::float3 p,metal::float3 r,float d,TAIL,metal::texture2d<float,0>,metal::texture2d<float,0>,const type_15&,int,int,const type_15&,int,metal::texture2d<float,0>,const _mslBufferSizes&){return metal::mk3(.3f+.2f*r.x,.4f+.3f*r.y,.5f+.1f*r.z);}
inline metal::float3 twilight_distance(metal::float3,metal::float3,TAIL,metal::texture2d<float,0>){return metal::mk3(.1f);}
inline metal::float3 marine_scatter(metal::float3,const Globals&){return metal::mk3(.1f);}
inline float flight_sun(metal::float3,const Globals&,metal::depth2d<float,0>,metal::sampler){log_('f',0,0);return ch.sun[0];}
inline float town_sun(metal::float3,float d,const Globals&,int,const type_15&,const type_15&,const _mslBufferSizes&){log_('t',d,0);return ch.sun[1];}
inline float detail_sun(metal::float3 p,float d,const Globals&,int){log_('d',p.y,d);return ch.sun[2];}
inline float crown_sun(metal::float3,float d,const Globals&,metal::sampler,metal::depth2d<float,0>){log_('c',d,0);return ch.sun[3];}
inline float district_shadow(metal::float3,const Globals&,metal::sampler,metal::depth2d<float,0>){return ch.sun[1];}
inline Bounce reefHit(metal::float3,metal::float3,float l,const Globals&,int,const type_15&,const _mslBufferSizes&){log_('r',l,0);return Bounce{l,{},metal::mk3(.2f),ch.sun[2]};}
inline Bounce flying(metal::float3,metal::float3 r,Bounce b,const Globals&,const type_15&,int,const _mslBufferSizes&){log_('a',r.x,b.d);return ch.air<b.d?Bounce{ch.air,{},metal::mk3(.7f,.1f,.2f),1.0f}:b;}
inline CityHit city_ray(metal::float3 p,metal::float3 r,float l,const Globals&,int,const type_15&,const _mslBufferSizes&){log_('C',l,r.y);return CityHit{ch.city<l?ch.city:l,{},metal::mk3(0.f,0.f,1.f),metal::mk4(.4f)};}
inline metal::float2 reliefHit(metal::float3 p,metal::float3 r,float l,float b,int){log_('R',l,b);return ch.land<l?metal::mk2(ch.land,3.f):metal::mk2(l,-1.f);}
inline metal::float3 building_light(metal::float3 o,metal::float3 r,CityHit h,float f,float d,TAIL,metal::texture2d<float,0>){shades++;return metal::mk3(h.d*1e-3f,f,d*1e-4f)+.1f*(o+r);}
inline Bounce terrainReturn(metal::float3 p,metal::float3 r,float h,bool,TAIL,metal::texture2d<float,0>,metal::texture2d<float,0>){return Bounce{h,{},metal::mk3(.2f,.3f,h*1e-4f),1.f-metal::smoothstep(8200.f,12600.f,h)};}
'''
MAIN=r'''
template<class T> static T cp(){T t;memset(&t,0,sizeof t);return t;}
static float R(float a,float b){return a+(b-a)*float(rand())/float(RAND_MAX);}
template<class V> static V pick(std::initializer_list<V> l){return l.begin()[rand()%l.size()];}
int main(int c,char**v){ long N=atol(v[1]); srand(228);
 const char*bn[]={"<=150","150-206","206-760","760-3900","3900-8400",">=8400"};
 long n[6]={},ta[6]={},tb[6]={},ra[6]={},rb[6]={},bad=0,logbad=0,cover=0,sa=0,sb=0,foamy=0; double worst=0;
 for(long i=0;i<N;i++){ A::Globals g=cp<A::Globals>(); g.optics.x=pick({1.f,1.f,1.f,0.f}); g.atmosphere.w=pick({1.f,.6f,0.f}); g.size={2000,1400,0,0}; g.eye={0,R(5,900),0,R(0,500)}; g.origin={R(-9000,9000),0,R(-9000,9000),0};
  float e=R(.05,.9),az=R(0,6.283); g.sun={cosf(e)*cosf(az),sinf(e),cosf(e)*sinf(az),pick({0.24f,1.f})}; g.vp[0]={.7f,.1f,0,0};g.vp[2]={.2f,.8f,0,0}; g.canopy_origin.z=pick({0.f,1.f});
  float d=pick({R(6,150),R(150,206),R(206,760),R(760,3900),R(3900,8400),R(8400,40000),150.f,160.f,206.f,8400.f}); g.eye.y=std::min(g.eye.y,d*.8f); float a=R(0,6.283),h=sqrtf(d*d-g.eye.y*g.eye.y);
  A::sea_fsInput q=cp<A::sea_fsInput>(); q.p={h*cosf(a),R(-1,1),h*sinf(a)}; q.n={R(-.3,.3),1,R(-.3,.3)}; q.paint.x=pick({R(-1,5),R(0,17),R(17,300),0.88f,4.33f,17.f}); q.local={q.p.x+g.origin.x,q.p.z+g.origin.z,R(-2,3)}; q.occlusion={pick({0.f,R(0,1)}),R(.4,1)};
  for(float&x:ch.sun)x=pick({0.f,1.f,R(0,1)}); ch.air=pick({2e4f,R(1,600)}); ch.city=pick({2e4f,2e4f,R(.2,1100)}); ch.land=pick({2e4f,2e4f,R(6,9000)});
  metal::texture2d<float,0> t,m; m.kind=1; metal::depth2d<float,0> z; metal::sampler s; metal::type_dummy; A::type_15 ta15={},tb15={}; A::_mslBufferSizes bs={};
  metal::float4 clip={R(0,2000),R(0,1400),.5f,1};
  auto run=[&](auto f,auto gg,auto in,auto bz,long&T,long&Q,char*L,int&LN,long&S){metal::taps=metal::refl=shades=0;ln=0;auto o=f(in,clip,gg,t,s,t,t,z,s,t,z,ta15,0,0,ta15,0,t,ta15,z,m,bz);T=metal::taps;Q=metal::refl;S=shades;LN=ln;memcpy(L,lg,ln);return o.member_25;};
  B::Globals gb; memcpy(&gb,&g,sizeof g); B::sea_fsInput qb; memcpy(&qb,&q,sizeof q); B::_mslBufferSizes bb={};
  long T1,T2,Q1,Q2,S1,S2; static char L1[4096],L2[4096]; int l1,l2;
  auto x=run(A::sea_fs,g,q,bs,T1,Q1,L1,l1,S1); auto y=run(B::sea_fs,gb,qb,bb,T2,Q2,L2,l2,S2);
  if(!(x.x==x.x)) continue; int k=d<=150?0:d<206?1:d<760?2:d<3900?3:d<8400?4:5; n[k]++;ta[k]+=T1;tb[k]+=T2;ra[k]+=Q1;rb[k]+=Q2;sa+=S1;sb+=S2; cover+=S1>0;
  if(memcmp(&x,&y,16)){bad++; for(int j=0;j<3;j++)worst=std::max(worst,(double)fabsf(x[j]-y[j]));} if(l1!=l2||memcmp(L1,L2,l1))logbad++;
 }
 long lb=0,ln_=0,lt[2][2]={},lc[2]={}; double lw=0;
 for(long i=0;i<N;i++){ A::Globals g=cp<A::Globals>(); g.eye={0,R(5,900),0,R(0,500)}; g.sun={.5f,.5f,.7071f,pick({.24f,1.f})}; A::Surface s=cp<A::Surface>(); float d=pick({R(5,95),R(95,675),R(675,5000),675.f,95.f}); float a=R(0,6.283); s.p={d*.8f*cosf(a),g.eye.y-.6f*d,d*.8f*sinf(a)}; s.n={0,1,0}; s.part=7;
  bool still=rand()&1; s.paint={still?0.f:R(0,1.1),pick({0.f,R(0,3)}),R(-3,3),pick({0.f,R(0,2)})}; metal::float3 p={s.p.x+R(-9000,9000),s.p.y,s.p.z+R(-9000,9000)}; float fp=R(.01,6),li=R(.4,1),vi=pick({0.f,1.f,R(0,1)});
  metal::texture2d<float,0> t; metal::sampler sm; A::type_15 b15={}; A::_mslBufferSizes bs={}; B::Globals gb;memcpy(&gb,&g,sizeof g);B::Surface sb_;memcpy(&sb_,&s,sizeof s);B::_mslBufferSizes bb={};
  metal::taps=0; auto x=A::lake(s,p,d,fp,li,vi,g,t,sm,t,t,t,b15,0,0,b15,0,t,bs); long T1=metal::taps; metal::taps=0; auto y=B::lake(sb_,p,d,fp,li,vi,gb,t,sm,t,t,t,b15,0,0,b15,0,t,bb); long T2=metal::taps;
  if(!(x.x==x.x)) continue; ln_++; if(memcmp(&x,&y,16)){lb++;for(int j=0;j<3;j++)lw=std::max(lw,(double)fabsf(x[j]-y[j]));} if(s.paint.w<=.5f){int k=d>=675;lc[k]++;lt[k][0]+=T1;lt[k][1]+=T2;} }
 printf("{\"sea\":{\"mismatch\":%ld,\"max_abs\":%.3g,\"query_log_mismatch\":%ld,\"building_shades\":[%ld,%ld],\"bands\":{",bad,worst,logbad,sa,sb);
 for(int k=0;k<6;k++)printf("%s\"%s\":{\"n\":%ld,\"noise_taps\":[%.2f,%.2f],\"mirror_taps\":[%.2f,%.2f]}",k?",":"",bn[k],n[k],ta[k]/(double)n[k],tb[k]/(double)n[k],ra[k]/(double)n[k],rb[k]/(double)n[k]);
 printf("}},\"lake\":{\"n\":%ld,\"mismatch\":%ld,\"max_abs\":%.3g,\"near_taps\":[%.2f,%.2f],\"far_taps\":[%.2f,%.2f]}}\n",ln_,lb,lw,lt[0][0]/(double)lc[0],lt[0][1]/(double)lc[0],lt[1][0]/(double)lc[1],lt[1][1]/(double)lc[1]);}
'''.replace('metal::type_dummy; ','')
def run(a,b,n,tag):
    d=P/'tmp'/tag; d.mkdir(parents=True,exist_ok=True); (d/'stubs.h').write_text(STUBS)
    (d/'t.cpp').write_text('#include "../../shim.h"\nlong metal::taps,metal::refl;\nnamespace S { inline metal::int2 mki2(int a){return {a,a};} inline metal::int2 mki2(int a,int b){return {a,b};} inline metal::uint2 mku2(unsigned a,unsigned b){return {a,b};} inline metal::uint2 mku2(metal::int2 a){return {(unsigned)a.x,(unsigned)a.y};}\n'
     'static struct {float sun[4],air,city,land;} ch; static long shades; static char lg[4096]; static int ln; static void log_(char k,float a,float b){lg[ln++]=k;memcpy(lg+ln,&a,4);memcpy(lg+ln+4,&b,4);ln+=8;} }\nusing namespace S;\n'+cpp(a,'A')+cpp(b,'B')+MAIN)
    r=subprocess.run(['clang++','-std=c++20','-O1','-ffp-contract=off','-w','-ferror-limit=12','t.cpp','-o','t'],cwd=d,capture_output=True,text=True)
    if r.returncode: print(r.stderr[:5000]); raise SystemExit(tag+' build')
    return json.loads(subprocess.run(['./t',str(n)],cwd=d,capture_output=True,text=True,check=True).stdout)
def swap(t,a,b):
    assert t.count(a)>=1,a; return t.replace(a,b)
if __name__=='__main__':
    out={}
    for l in c.PINS:
        s=(F/(l+'.metal')).read_text(); t=c.transform(s,l)
        out[l]=run(s,t,400000,l); print(l,json.dumps(out[l]),flush=True)
        assert out[l]['sea']['mismatch']==out[l]['sea']['query_log_mismatch']==out[l]['lake']['mismatch']==0
    s=(F/'daylight.metal').read_text(); t=c.transform(s,'daylight')
    neg={
     'grain_without_breaking':(swap(t,'smoothstep(0.88, 1.55, s_9.local[2] + (0.136 * _e62)) > 0.0','smoothstep(0.88, 1.55, s_9.local[2] + (0.136 * _e62)) > 2.0'),'sea'),
     'grain_without_swash':(swap(t,'(shallows * metal::smoothstep(0.54, 0.92, sand)) > 0.0','(shallows * metal::smoothstep(0.54, 0.92, sand)) > 2.0'),'sea'),
     'grain_without_surf':(swap(t,'(1.0 - metal::smoothstep(0.88, 4.33, depth)) > 0.0','(1.0 - metal::smoothstep(0.88, 4.33, depth)) > 2.0'),'sea'),
     'blur_cut_early':(swap(t,'        if (glint_3 > 0.0) {\n            metal::float2 smudge','        if (glint_3 > 0.2) {\n            metal::float2 smudge'),'sea'),
     'broad_cut_early':(swap(t,'if (metal::smoothstep(150.0, 1200.0, dist_17) > 0.0)','if (metal::smoothstep(150.0, 1200.0, dist_17) > 0.1)'),'sea'),
     'sun_lobe_dropped':(swap(t,'if (shine > 0.0)','if (shine > 0.99)'),'sea'),
     'coverage_cut':(swap(t,'if (coverage > 0.0)','if (coverage > 0.3)'),'sea'),
     'basin_skipped_at_full_shallows':(swap(t,'metal::mix(basin, _e526 * metal::float3(0.87, 0.77, 0.63), shallows)','((shallows >= 1.0) ? (_e526 * metal::float3(0.87, 0.77, 0.63)) : metal::mix(basin, _e526 * metal::float3(0.87, 0.77, 0.63), shallows))'),'sea'),
     'ray_range_cut':(swap(t,'(_e1043 > 0.5) && (dist_17 < 3900.0)','(_e1043 > 0.5) && (dist_17 < 3000.0)'),'log'),
     'lake_current_ignored':(swap(t,'if (_e266 > 0.0) {','if (_e266 > 0.9) {'),'lake'),
     'lake_ripple_cut':(swap(t,'smoothstep(95.0, 675.0, dist_16)) > 0.0','smoothstep(95.0, 675.0, dist_16)) > 0.3'),'lake'),
     'lake_riffles_cut':(swap(t,'if (rapid > 0.0) {','if (rapid > 0.6) {'),'lake'),
    }
    out['negatives']={}
    for k,(x,w) in neg.items():
        assert x!=t,k
        r=run(s,x,60000,'neg'); m=r['sea']['query_log_mismatch'] if w=='log' else r[w]['mismatch']
        out['negatives'][k]={'caught':m,'max_abs':r['lake' if w=='lake' else 'sea']['max_abs']}; print(k,out['negatives'][k],flush=True)
        assert m>0,k
    (P/'verify.json').write_text(json.dumps(out,indent=1))
