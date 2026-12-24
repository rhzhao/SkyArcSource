"""Both negative controls read the interface out of the emitted MSL, then run it on float32 triangles.
A CPU model of the interface only: no GPU, no pixels."""
import difflib,hashlib,json,random,re,struct,subprocess
from pathlib import Path
import candidate as c
J=Path(__file__).resolve().parent
R=Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/227/OldTown/R2')
CHECK='/Volumes/SkyArcStorage/Temp/DuoGPU/223/Solar01/mslcheck'
f=lambda x:struct.unpack('f',struct.pack('f',x))[0]
bits=lambda v:struct.pack('%df'%len(v),*v)
W={'float':1,'metal::float2':2,'metal::float3':3,'metal::float4':4}
def refused(fn):
    try:fn()
    except ValueError:return 1
    raise AssertionError('accepted bad input')
def fields(s,name):
    b=re.search(r'struct '+name+r' \{\n(.*?)\n\};',s,re.S).group(1)
    return [(n,W[t],loc,q) for t,n,loc,q in re.findall(r'(\S+) (\w+) \[\[user\((loc\d)\), (\w+)\]\];',b)]
def interp(v,b,q):
    n=d=0.
    for a,l,w in zip(v,b,q):m=f(l*w);d=f(d+m);n=f(n+f(a*m))
    return f(n/d)
def pick(s,expr):
    m=re.fullmatch(r'_tmp\.(\w+)(?:\.(\w+))?',expr.strip());v=s[m.group(1)]
    return [v['xyzw'.index(k)] for k in m.group(2)] if m.group(2) else v
def deliver(src,entry,tri,b,q):
    """Surface channels one fragment receives, following the actual structs and initialisers."""
    ret=re.search(r'return facade_vsOutput \{ _tmp\.clip, (.*?) \};',src).group(1).split(', ')
    vs=fields(src,'facade_vsOutput');fs=fields(src,entry+'Input')
    assert [(w,l) for _,w,l,_ in vs]==[(w,l) for _,w,l,_ in fs] and len(ret)==len(vs)
    got={}
    for (_,w,loc,_),(name,_,_,mode),e in zip(vs,fs,ret):
        vals=[pick(v,e) for v in tri];assert len(vals[0])==w
        got[name]=[vals[0][k] if mode=='flat' else interp([v[k] for v in vals],b,q) for k in range(w)]
    v=dict(facade_fs='varyings_50',facade_clip_fs='varyings_51')[entry]
    init=re.search(r'const Surface \w+ = \{ clip_\d+, (.*'+v+r'.*) \};',src).group(1)
    init=init.replace(f'metal::float4({v}.paint_xy, {v}.paint_zw)','PAINT')
    out={}
    for name,e in zip(('p','n','paint','local','part','occlusion'),init.split(', ')):
        out[name]=(got['paint_xy']+got['paint_zw'] if e=='PAINT' else [3.5] if e=='3.5'
                   else [0.,0.] if e=='metal::float2(0.0)' else got[e.split('.')[1]])
    return out
CH=('p','n','paint','local','part','occlusion')
same=lambda a,b:all(bits(a[k])==bits(b[k]) for k in CH)
rnd=random.Random(2284)
def vertex(k,n,rgb,part=3.5,occ=0.):
    p=[f(rnd.uniform(-4000,4000)) for _ in range(3)]
    return dict(p=p,local=[f(x-137.25) for x in p],n=[f(x/127) for x in n],paint=[f(x) for x in rgb]+[float(k)],part=[part],occlusion=[occ,0.])
colour=lambda:[rnd.random() for _ in range(3)]
normal=lambda:[rnd.randint(-127,127) for _ in range(3)]
def face(kind):
    k=rnd.choice((33,37,46,48,49,51,54,59));n,col=normal(),colour()
    if kind=='current':return [vertex(k,n,col) for _ in range(3)]
    if kind=='smooth_normal':return [vertex(k,normal(),col) for _ in range(3)]
    if kind=='gradient':return [vertex(k,n,colour()) for _ in range(3)]
    if kind=='shared_material':return [vertex(m,n,col) for m in (33,48,54)]
    if kind=='tag86':return [vertex(k,n,col,86.,0.5) for _ in range(3)]
def rate(a,b,kind,entry='facade_fs',N=2000):
    bad=0
    for _ in range(N):
        x,y=sorted((rnd.random(),rnd.random()));w=([f(x),f(y-x),f(1-y)],[f(1/rnd.uniform(5,9000)) for _ in range(3)])
        t=face(kind);bad+=not same(deliver(a,entry,t,*w),deliver(b,entry,t,*w))
    return bad/N
result={}
for lib in c.PINS:
    F=(R/(lib+'.metal')).read_text();out=c.transform(F,lib)
    neg=sum(refused(lambda s=s:c.transform(s,lib)) for s in (F+' ',out,F.replace('loc5','loc6',1)))
    neg+=refused(lambda:c.transform(F,'clear_dusk' if lib=='daylight' else 'daylight'))
    for s in ('facade_vsOutput','facade_fsInput','facade_clip_fsInput'):
        x=fields(out,s);assert len(x)==5 and sum(w for _,w,_,_ in x)==13 and {q for *_,q in x}=={'center_perspective'}
    # Control 1, interpolation. In-memory mutant only; never written out.
    a=out.index('struct facade_fsInput {');b=out.index('};',a)
    mutant=out[:a]+out[a:b].replace('user(loc1), center_perspective','user(loc1), flat').replace('user(loc4), center_perspective','user(loc4), flat')+out[b:]
    assert mutant!=out
    kinds=('current','smooth_normal','gradient','shared_material')
    control1={k:dict(candidate=max(rate(F,out,k,e) for e in ('facade_fs','facade_clip_fs')),flat_mutant=rate(F,mutant,k)) for k in kinds}
    assert all(v['candidate']==0 and v['flat_mutant']>0 for v in control1.values()),control1
    # Control 2, dynamic premise. Constants must be refused when a facade vertex could leave part 3.5.
    c.premises(F)
    edits={'tag_86':('metal::int4(a_2.normal_material.xyz, 127)','metal::int4(a_2.normal_material.xyz, 86)'),
           'tag_from_vertex':('metal::int4(a_2.normal_material.xyz, 127)','a_2.normal_material'),
           'unpack_changed':('(tag_1 == 127) ? 3.5 :','(tag_1 == 126) ? 3.5 :'),
           'occlusion_for_3.5':('(v_16.part == 86.0) || (v_16.part == 89.0)','(v_16.part == 3.5) || (v_16.part == 89.0)'),
           'new_occlusion_y':('metal::float2(_e433, 0.0)}','metal::float2(_e433, _e433)}'),
           'new_default':('float ridge_1 = 0.0;','float ridge_1 = 0.25;')}
    for old,new in edits.values():
        assert F.count(old)>=1;refused(lambda:c.premises(F.replace(old,new)))
    stale=rate(F,out,'tag86');assert stale==1
    p=J/'out';p.mkdir(exist_ok=True);(p/(lib+'.metal')).write_text(out)
    d=list(difflib.unified_diff(F.splitlines(True),out.splitlines(True),'F','C2-R',n=0));(p/(lib+'.diff')).write_text(''.join(d))
    r=subprocess.run([CHECK,str(p/(lib+'.metal'))],capture_output=True,text=True);assert r.returncode==0,r.stderr
    old=(J.parent/'out_exact'/(lib+'.metal')).read_text()
    delta=[l for l in difflib.ndiff(old.splitlines(),out.splitlines()) if l[0] in '+-']
    result[lib]=dict(sha256=hashlib.sha256(out.encode()).hexdigest(),changed_lines=sum(l[0] in '+-' and l[:3] not in('+++','---') for l in d),
        lines_changed_vs_submitted_exact=len(delta),bad_inputs_refused=neg,mslcheck=r.stdout.strip().split('/')[-1],
        control1_mismatch_rate=control1,control2=dict(edits_refused=list(edits),mismatch_if_guard_absent=stale))
for lib in ('hardware','nocturnal','night'):
    s=(R/(lib+'.metal')).read_text();assert c.transform(s,lib) is s
assert c.transform('x','other')=='x'
(J/'selftest.json').write_text(json.dumps(result,indent=1));print(json.dumps(result,indent=1))
