"""LBND host-only patch validation and independent mathematical CPU witnesses."""
from pathlib import Path
from math import sqrt, floor, ceil, copysign, isfinite, inf
from hashlib import sha256
from fractions import Fraction as F
from collections import defaultdict, Counter
from itertools import product
from random import Random
from struct import pack,unpack
from difflib import unified_diff
import re, runpy

here=Path(__file__).resolve().parent
D=here.parents[1]
K=D.parents[1]/'Workspace/SkyArcEngine/bench/render030/LBND/patch.py'
m=runpy.run_path(str(K))
rel=m['REL']
src=D/'proof/M03stable/src'/rel
frozen=D/'frozen'/rel
assert src.read_bytes()==frozen.read_bytes()
original=src.read_bytes()
assert sha256(original).hexdigest()==m['SHA_IN']
out=here/'copy'
file=out/rel
file.parent.mkdir(parents=True,exist_ok=True)
file.write_bytes(original)
(out/'sentinel').write_bytes(b'Sprint217-only')
def rejected(folder,reason):
    try:m['apply'](folder)
    except ValueError as exc:
        assert reason in str(exc),str(exc)
        print('rejection',reason)
    else:raise AssertionError('accepted '+reason)
file.write_bytes(original+b'\n')
rejected(out,'digest')
file.write_bytes(original)
result=m['apply'](out)
patched=file.read_bytes()
assert result=={rel:(m['SHA_IN'],sha256(patched).hexdigest())}
assert patched.replace(m['NEW'].encode(),m['OLD'].encode())==original
assert patched.count(m['MARK'].encode())==1
rejected(out,'already applied')
assert patched==file.read_bytes()
assert (out/'sentinel').read_bytes()==b'Sprint217-only'
assert src.read_bytes()==frozen.read_bytes()==original
print('input/output',result,'patch.py',sha256(K.read_bytes()).hexdigest())
(here/'patch.diff').write_text(''.join(unified_diff(original.decode().splitlines(True),
    patched.decode().splitlines(True),'a/'+rel,'b/'+rel)))
R=m['NEW']
for k in ('const SCALE: i32 = 4096;', 'const LIMIT: i32 = 1152;', 'let hi = center + 65;',
          'let start = (center - 65).max(0) * SCALE / (v + 1);',
          '((hi * SCALE + v - 2) / (v - 1)).min(LIMIT)',
          'let rise_q = ((sun.y * SCALE as f32) as i32 - 1).max(0);',
          'let h = top.ceil() as i32 + 9;', 'let next = base.min(upper[i]);',
          'if enabled {\n                            old[i] = next;',
          'if enabled || audit {','SKYARC_LBND_AUDIT','SKYARC_LBND"'):
    assert R.count(k)==1,k
assert R.count('old[i] =')==1 and 'block[' not in R
print('old projector and packing outside the exact substitution unchanged')
def f(v):return unpack('f',pack('f',v))[0]
def normalized(v):
    x,y,z=map(f,v)
    inv=f(1/f(sqrt(f(f(f(x*x)+f(y*y))+f(z*z)))))
    return tuple(f(c*inv) for c in (x,y,z))
period=(D/'frozen/graphics/src/world/lighting/period.rs').read_text()
def preset(name):return normalized(tuple(map(float,re.search(r'const '+name+r'.*?= \[(.*?)\];',period)[1].split(','))))
suns={'day':preset('DAY_SUN'),'dusk':preset('LOW_SUN'),
      'vertical':(0.,1.,0.),'low':normalized((1.,.00001,0.)),
      'diag':normalized((1.,.1,-1.)),'side':normalized((0.,.01,-1.))}
def slab(d,q):
    center=(-q if d<0 else q)*64
    hi=center+65
    if hi<0:return 1,0
    v=int(abs(d)*4096)
    return max(center-65,0)*4096//(v+1),min((hi*4096+v-2)//(v-1),1152) if v>1 else 1152
def stencil(d):
    if not all(map(isfinite,d)) or d[1]<=0 or max(map(abs,d))>1:return None
    rise_q=max(0,int(d[1]*4096)-1)
    offsets={}
    for x,z in product(range(-20,21),repeat=2):
        x0,x1=slab(d[0],x)
        z0,z1=slab(d[2],z)
        t=max(x0,z0)
        if t<=min(x1,z1):offsets[x,z]=t*rise_q//4096
    return offsets
for d in ((0,0,1),(1,0,0),(0,-1,0),(0,1.01,0),(inf,.1,0),(float('nan'),.9,0)):
    assert stencil(d) is None
def closed_axis(component,q):
    # Independent signed-rational oracle with 1 m beyond the closed cell.
    a,b=F(64*q)-F(65),F(64*q)+F(65)
    if component==0:return (F(0),F(1152)) if a<=0<=b else (F(1),F(0))
    return sorted((a/F(component),b/F(component)))
def audit_stencil(d):
    st=stencil(d)
    covered=0
    ix={q:closed_axis(d[0],q) for q in range(-21,22)}
    iz={q:closed_axis(d[2],q) for q in range(-21,22)}
    for (x,(ax,bx)),(z,(az,bz)) in product(ix.items(),iz.items()):
        start=max(0,ax,az)
        if start<=min(1152,bx,bz):
            assert (x,z) in st,(x,z,d,start)
            assert st[x,z]<=start*F(d[1]),(x,z,d,start,st[x,z])
            covered+=1
    return covered,len(st)
for name,d in suns.items():
    print('rational interval check',name,d,'feasible/retained',audit_stencil(d))
rng=Random(217)
extra=[normalized((rng.uniform(-1,1),rng.uniform(.000001,1),rng.uniform(-1,1))) for _ in range(16)]
extra.extend((f(i/4096),f(.25),-f((i-1)/4096)) for i in (1,2,3,512,2048,4095,4096))
for d in extra:audit_stencil(d)
print('interval checks',len(suns)+len(extra),'directions x 1849 relative offsets, no missing pair or excessive rise')
N=768
def cell(v):return floor(f(f(v)+24576.)/64.)
def interior(q):return all(20<=x<748 for x in q)
def rnd(v):return int(copysign(floor(abs(v)+.5),v))
def project(d,boxes):
    tops=defaultdict(lambda:-inf)
    for x0,x1,y0,y1,z0,z1 in boxes:
        for q in product(range(max(0,cell(f(x0-.125))),min(N-1,cell(f(x1+.125)))+1),
                         range(max(0,cell(f(z0-.125))),min(N-1,cell(f(z1+.125)))+1)):
            tops[q]=max(tops[q],f(y1+.125))
    old=defaultdict(int)
    tight=defaultdict(int)
    st=stencil(d)
    for (x,z),top in tops.items():
        if top<=-8:continue
        for step in range(19):
            h=f(f(top+8.)-f(d[1]*max(0,(step-.5)*64)))
            if h<=0:break
            u=x-rnd(f(d[0]*step))
            v=z-rnd(f(d[2]*step))
            for q in product(range(u-1,u+2),range(v-1,v+2)):
                if interior(q):old[q]=max(old[q],min(4095,ceil(h)))
        for (dx,dz),rise in st.items():
            q=x-dx,z-dz
            if interior(q):tight[q]=max(tight[q],min(4095,ceil(top)+9-rise))
    nxt={q:min(h,tight.get(q,0)) for q,h in old.items()}
    return old,nxt
def height(tab,q):return tab.get(q,0)-8 if interior(q) else 4087
def surface_hit(p,d,box):
    a,b=-inf,inf
    for x,k,lo,hi in zip((p[0],f(p[1]+f(.12)),p[2]),d,box[::2],box[1::2]):
        if k==0:
            if not lo<=x<=hi:return False
            continue
        u,v=sorted(((lo-x)/k,(hi-x)/k))
        a,b=max(a,u),min(b,v)
    return a<=b and (.58<=a<=1150 or .58<=b<=1150)
boxes=[(-10,11,0,31,-24,10),(130,156,0,118,4,15),(-224,-216,4,29,48,90),
       (-340,-305,0,190,-957,-930),(-19,-14,14,38,51,80),(57,58,5,41,-123,-68)]
for name in ('day','dusk','low'):
    d=suns[name]
    old,new=project(d,boxes)
    c=Counter()
    for p in product(range(-384,385,32),(0,4,17,35,60,95,135,199),range(-384,385,32)):
        q=cell(p[0]),cell(p[2])
        b=p[1]<height(old,q)
        a=p[1]<height(new,q)
        hit=any(surface_hit(p,d,box) for box in boxes)
        c.update(forced=1,hit=int(hit),old=int(b),new=int(a),bad=int(hit and not a),wrong_local=int(hit and not any(x0<=p[0]<=x1 and z0<=p[2]<=z1 for x0,x1,_,_,z0,z1 in boxes)))
        assert not a or b
    assert not c['bad'] and c['wrong_local']
    print('synthetic receivers',name,dict(c))
# Reproduce the existing Rust test's reference point and 0.1 m sweep, plus
# receivers derived from additional possible hits at cell and guard edges.
for name in ('day','dusk'):
    d=suns[name]
    x,y,z=map(f,(127.95,183.,-3200.03))
    old,new=project(d,[(x,f(x+1),y,y,z,f(z+1))])
    count=0
    for n in range(11501):
        p=tuple(f(a-f(b*f(n*f(.1)))) for a,b in zip((x,y,z),d))
        q=cell(p[0]),cell(p[2])
        assert height(new,q)<=height(old,q)
        if p[1]>=-8:
            assert p[1]<height(new,q),(name,n,p,q)
            count+=1
    assert height(new,(0,0))==4087 and height(new,(384,384))==-8
    print('Rust test scalar mirror',name,'in-domain',count,'of 11501')
    c=Counter()
    for x,z,y in product((-24575.,-23296.,-64.001,0.,64.,23295.998,24575.),(-23296.,-129.,0.,23296.),(-7.9,0.,60.,209.,4086.)):
        x,y,z=map(f,(x,y,z))
        o,n=project(d,[(x,x,y,y,z,z)])
        for t in (0.,.58,31.999,32.,32.001,63.999,64.,64.001,966.,1149.99,1150.):
            p=tuple(f(a-f(b*f(t))) for a,b in zip((x,y,z),d))
            if max(abs(p[0]),abs(p[2]))>=24576:continue
            q=cell(p[0]),cell(p[2])
            c['samples']+=1
            c['guard']+=not interior(q)
            assert p[1]<height(n,q)<=height(o,q),(name,p,q,n.get(q))
            if not interior(q):assert height(n,q)==4087
    print('boundaries',name,dict(c))
for a,b in product((0,1,8,9,2047,4094,4095),repeat=2):
    packed=int(f(a|(b<<12)))
    assert (packed&4095,packed>>12)==(a,b)
print('packed exact at 49 tested pairs, 20-cell guard unchanged')
# Check the same cell statistics requested in the host diagnostic,
# without treating logical cell counts as shader activity.
for name in ('day','dusk'):
    old,new=project(suns[name],boxes)
    old=dict(old)
    counts=[sum(h>8+y for h in old.values()) for y in (0,25,100,250)]
    tight=[sum(h>8+y for h in new.values()) for y in (0,25,100,250)]
    assert all(a>=b for a,b in zip(counts,tight))
    print('synthetic grids',name,'old vs retained at y=0/25/100/250',counts,tight,
          'lowered',sum(new[q]<old[q] for q in old),
          'to_zero',sum(new[q]==0 and old[q]>0 for q in old))
    assert not any(new[q]>h for q,h in old.items())
# No cached contribution survives a change that adds/removes a caster.
d=suns['dusk']
q=(384,384)
block=(-64.,-1.,0.,220.,-159.,-1.)
phases=[[],[block],[],[block],[]]
values=[height(project(d,phase)[1],q) for phase in phases]
assert values[0]==values[2]==values[4]==-8 and values[1]==values[3]>0
print('rebuild on insert/delete/undo/delete',values,'stale empty table unsafe')
print('PASS isolated source and CPU witnesses only. No Rust, GPU or image validation.')
