"""Per-arm CPU comparison of the real F and arm text. Reuses ../verify.py read-only; writes only under reply/."""
import importlib.util,json,re,subprocess,sys
from pathlib import Path
Q=Path(__file__).resolve().parent
sp=importlib.util.spec_from_file_location('v1',Q.parent/'verify.py'); v=importlib.util.module_from_spec(sp); sp.loader.exec_module(v); v.P=Q
F=v.F
def once(s,a,b):
    assert s.count(a)==1,(s.count(a),a); return s.replace(a,b)
# Stubs: every argument enters the log hash, and sun results depend on the arguments.
S='''
inline void mixh(uint32_t&h,float x){uint32_t u;memcpy(&u,&x,4);h=(h^u)*16777619u;h^=h>>15;}
inline void mixh(uint32_t&h,metal::float2 x){mixh(h,x.x);mixh(h,x.y);} inline void mixh(uint32_t&h,metal::float3 x){mixh(h,x.x);mixh(h,x.y);mixh(h,x.z);}
template<class...T> uint32_t note(char k,T...t){uint32_t h=2166136261u;(mixh(h,t),...);log_(k,float(h>>16),float(h&65535u));return h;}
inline float lit(uint32_t h,int i){return (h&3)==0?0.f:(h&3)==1?1.f:ch.sun[i];}
'''
st=v.STUBS
def stub(name,args,call):
    global st
    m=re.search(r'inline [\w:]+ '+name+r'\(.*\n',st); st=st.replace(m[0],args+'{'+call+'}\n')
G='const Globals&'
stub('flight_sun',f'inline float flight_sun(metal::float3 p,{G},metal::depth2d<float,0>,metal::sampler)',"return lit(note('f',p),0);")
stub('town_sun',f'inline float town_sun(metal::float3 p,float d,{G},int,const type_15&,const type_15&,const _mslBufferSizes&)',"return lit(note('t',p,d),1);")
stub('detail_sun',f'inline float detail_sun(metal::float3 p,float d,{G},int)',"return lit(note('d',p,d),2);")
stub('crown_sun',f'inline float crown_sun(metal::float3 p,float d,{G},metal::sampler,metal::depth2d<float,0>)',"return lit(note('c',p,d),3);")
stub('reefHit',f'inline Bounce reefHit(metal::float3 p,metal::float3 r,float l,{G},int,const type_15&,const _mslBufferSizes&)',"uint32_t h=note('r',p,r,l);return Bounce{l,{},metal::mk3(.2f),lit(h,2)};")
stub('flying',f'inline Bounce flying(metal::float3 p,metal::float3 r,Bounce b,{G},const type_15&,int,const _mslBufferSizes&)',"note('a',p,r,b.d);return ch.air<b.d?Bounce{ch.air,{},metal::mk3(.7f,.1f,.2f),1.0f}:b;")
stub('city_ray',f'inline CityHit city_ray(metal::float3 p,metal::float3 r,float l,{G},int,const type_15&,const _mslBufferSizes&)',"note('C',p,r,l);return CityHit{ch.city<l?ch.city:l,{},metal::mk3(0.f,0.f,1.f),metal::mk4(.4f)};")
stub('reliefHit','inline metal::float2 reliefHit(metal::float3 p,metal::float3 r,float l,float b,int)',"note('R',p,r,l,b);return ch.land<l?metal::mk2(ch.land,3.f):metal::mk2(l,-1.f);")
v.STUBS=S+st
M=v.MAIN
M=once(M,'srand(228);','srand(228); int mode=atoi(v[2]);')
M=once(M,'float a=R(0,6.283),h=sqrtf(','if(mode==1||mode==2){d=R(280,3900);g.eye.y=std::min(R(248,312),d*.95f);g.optics.x=1;g.atmosphere.w=1;} float a=R(0,6.283),h=sqrtf(')
M=once(M,'q.local={q.p.x+','if(mode==1)q.paint.x=R(17,80); if(mode==2)q.paint.x=R(0,17); q.local={q.p.x+')
M=once(M,'m.kind=1;','m.kind=mode==3?2:mode==4?3:1;')
M=once(M,'float fp=R(.01,6)','if(mode==3){if(rand()&1)p.x=-0.0f;if(rand()&1)p.z=-0.0f;} float fp=R(.01,6)')
M=once(M,'if(!(x.x==x.x)) continue; int k','if(!(x.x==x.x)){if(mode==4&&y.x==y.x)bad++;continue;} int k')   # F spreads Inf*0, the arm does not
v.MAIN=M
_run=subprocess.run
def run(a,b,n,tag,mode=0):
    def r(cmd,**k):
        if cmd[0]!='./t': return _run(cmd,**k)
        x=_run(cmd+[str(mode)],**k); x.stdout=re.sub(r'\bnan\b','0',x.stdout); return x   # empty distance bands
    v.subprocess=type('X',(),{'run':staticmethod(r)}); return v.run(a,b,n,tag)
def total(o):
    b=[x for x in o['sea']['bands'].values() if x['n']]; n=sum(x['n'] for x in b)
    return {k:[round(sum(x[k][i]*x['n'] for x in b)/n,2) for i in (0,1)] for k in ('noise_taps','mirror_taps')}
def short(o): return {'sea_mismatch':o['sea']['mismatch'],'query_log_mismatch':o['sea']['query_log_mismatch'],'lake_mismatch':o['lake']['mismatch']}
SRC={l:(F/(l+'.metal')).read_text() for l in ('daylight','clear_dusk')}
CLEAN={'sea_mismatch':0,'query_log_mismatch':0,'lake_mismatch':0}
def job(j):
    key,lib,text,n,mode=j; return key,run(SRC[lib],text,n,'_'.join(key),mode)
if __name__=='__main__':
    from concurrent.futures import ProcessPoolExecutor
    arms={'S3':Q}|{p.name:p for p in sorted((Q/'arms').iterdir()) if p.is_dir()}
    for l in SRC:   # the lake harness hardcodes _e90 = false, which is what both libraries return
        f=v.fn(SRC[l],'no_direct_sun'); assert 'return false;' in f and f.count('return')==1
    MODES={'bay_depth_17_to_80':1,'bay_depth_0_to_17':2,'negative_zero_inputs':3,'infinite_mirror_neighbour':4}
    jobs=[]
    for a,p in arms.items():
        for l in SRC: jobs.append(((a,l),l,(p/(l+'.metal')).read_text(),200000,0))
        jobs+=[((a,k),'daylight',(p/'daylight.metal').read_text(),60000,m) for k,m in MODES.items()]
    t=(Q/'daylight.metal').read_text()
    town='            float _e592 = town_sun(_e588.xyz + s_9.p, dist_17, g, nativeScene, surfaceColors, blocks, _buffer_sizes);\n'
    neg={'surf_ignored':(once(t,'(surf > 0.0)','(surf > 9.0)'),'sea_mismatch'),
     'swash_ignored':(once(t,'metal::smoothstep(0.54, 0.92, sand)) > 0.0','metal::smoothstep(0.54, 0.92, sand)) > 9.0'),'sea_mismatch'),
     'breaking_ignored':(once(t,'(0.136 * _e62)) > 0.0','(0.136 * _e62)) > 9.0'),'sea_mismatch'),
     'warp_missing':(once(t,'_e274 = fbm(((xz_9 + drift_2) + (metal::float2(0.31, 0.51) * _e62)) * 0.52','_e274 = fbm((xz_9 + drift_2) * 0.52'),'sea_mismatch'),
     'town_query_moved':(once(once(t,town,'            float _e592 = 1.0;\n'),'    float _e962 = sand;\n','    float a5late = town_sun(g.origin.xyz + s_9.p, dist_17, g, nativeScene, surfaceColors, blocks, _buffer_sizes);\n    float _e962 = sand;\n'),'query_log_mismatch'),
     'ray_skipped':(once(t,'(_e1043 > 0.5) && (dist_17 < 3900.0)','(_e1043 > 0.5) && (dist_17 < 3000.0)'),'query_log_mismatch')}
    jobs+=[(('neg',k),'daylight',x,60000,0) for k,(x,_) in neg.items()]
    with ProcessPoolExecutor(4) as pool: res=dict(pool.map(job,jobs))
    out={}
    for (a,k),r in res.items():
        if a=='neg':
            w=neg[k][1]; assert short(r)[w]>0,k; out.setdefault('negatives',{})[k]={w:short(r)[w]}; continue
        x=short(r)
        if k=='infinite_mirror_neighbour': assert (x['sea_mismatch']>0)==(a in('S124','ALLsubmitted')),(a,x)
        else: assert x==CLEAN,(a,k,x)
        out.setdefault(a,{})[k]=x|(total(r) if k.startswith('bay') else {})
    (Q/'verify.json').write_text(json.dumps(out,indent=1))
    for a in out: print(a,json.dumps(out[a]))
