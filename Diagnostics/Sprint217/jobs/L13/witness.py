"""Deterministic synthetic reverse-index witness. No engine or GPU access."""
from collections import Counter, defaultdict
from math import radians, tan, sqrt, ceil, floor
import csv
# Vertical panels (x, z_center, z_half_width, top, opacity), base -30.
F=(1010,0,12,100,1)
G=(1010,384,12,100,1)
M=(1010,192,12,100,1)
B=(1080,0,12,60,1)
LEAF=(510,192,8,82,.35)
R={f'{tag}{z}':(x,y,z) for tag,x,y in [('road',0,0),('roof',0,87),('valley',-86,-20),('near',750,0),('edge',200,0)] for z in (0,15,65,192,384,640)}
def scene(f=None,l=1050,s=5,b=B):
    return dict({k:v for k,v in [('front',f),('back',b),('leaf',LEAF)] if v}),dict(sun=s,car=l,flash=880,glass=1100,water=1100)
# Each ray = (x,y,z,dy/dx,dz/dx,x_span). Two mirror consumers independent of sun.
def rays(k,L):
    light,r=k
    x,y,z=R[r]
    if light=='sun':
        a=tan(radians(L[light]))
        for b in (-.006,0,.006):
            yield x,y+.12,z,a,b,1150/sqrt(1+a*a+b*b)
    elif light in ('glass','water'):
        yield x,y+1,z,.018 if light=='water' else .005,0,L[light]
    else:
        dx=L[light]-x
        if dx>0:
            yield x,y,z,(45-y)/dx,0,dx
# Direct all-panel test, no cell or index dependence.
def trace(q,k,O):
    x,y,z,a,b,reach=q
    hits=[]
    for obj,(px,pz,w,h,opacity) in O.items():
        t=px-x
        if .58<t<=reach and abs(z+b*t-pz)<=w and -30<=y+a*t<=h:
            hits.append((t,obj,opacity))
    hits.sort()
    if k[0] in ('glass','water'):
        return tuple(hits[:1])
    v=1.
    for t,obj,opacity in hits:
        if k[0]=='sun':
            u=max(0.,min(1.,(t/reach-.84)/.16))
            opacity*=.94*(1-u*u*(3-2*u))
        v*=1-opacity
        if opacity==1: break
    return v
def value(k,L,O):
    return tuple(trace(q,k,O) for q in rays(k,L))
def rect(x,X,z,Z):
    for i in range(floor(x/64),floor(X/64)+1):
        for j in range(floor(z/64),floor(Z/64)+1):
            yield i,j
def footprint(q):
    x,y,z,a,b,d=q
    Z=z+b*d
    return set(rect(x,x+d,min(z,Z),max(z,Z)))
def swept(A,B):
    panels=[p for p in [A,B] if p]
    return set(rect(min(p[0] for p in panels),max(p[0] for p in panels),min(p[1]-p[2] for p in panels),max(p[1]+p[2] for p in panels)))
modes=['safe','hitsOnly','endpoints','newOnly','sameCell','sunOnly','ignoreLightVersion','centerOnly']
totals={m:Counter() for m in modes}
bylight=defaultdict(Counter)
f=open('ledger.csv','w',newline='')
log=csv.writer(f)
log.writerow(['epoch','op','old_to_planned','effect','receiver','forced','old','dirty','changed','rays','bad_reuse'])
state=scene()
idx=defaultdict(set)
cache={}
def index(k,L,sign):
    cells=set().union(*(footprint(q) for q in rays(k,L)))
    for c in cells:
        (idx[c].add if sign==1 else idx[c].remove)(k)
    return len(cells)
def keys(L):return [(l,r) for l in L for r in R]
for k in keys(state[1]):
    cache[k]=value(k,state[1],state[0])
    index(k,state[1],1)
print('cold',len(cache),'rays',sum(len(list(rays(k,state[1]))) for k in cache),'edges',sum(map(len,idx.values())))
events=[('insert',scene(F)),('deleteReveal',scene()),('undo',scene(F)),('redo',scene()),('undo2',scene(F)),
        ('sweepMid',scene(M)),('sweepEnd',scene(G)),('undoMove',scene(F)),('carMove',scene(F,960)),
        ('rotateSun',scene(F,960,11)),('replaceBack',scene(F,960,11,(1080,0,12,120,1))),
        ('clearFront',scene(None,960,11,(1080,0,12,120,1))),('restore',scene(None,960,11)),('lowSun',scene(None,960,5)),('penumbra',scene((1010,59,2,100,1),960,5)),('stable',scene((1010,59,2,100,1),960,5))]
for epoch,(op,(O,L)) in enumerate(events,1):
    old,prev=state
    edits={obj for obj in set(old)|set(O) if old.get(obj)!=O.get(obj)}
    A=old.get(next(iter(edits))) if edits else None
    C=O.get(next(iter(edits))) if edits else None
    if op=='sweepMid': C=G # request covers entire motion, sampled at midpoint
    bound=swept(A,C) if edits else set()
    ends=set().union(*(swept(p,p) for p in (A,C) if p))
    new=swept(C,C) if C else set()
    changedLight={k for k in cache if L[k[0]]!=prev[k[0]]}
    def lookup(cells):return set().union(*(idx[c] for c in cells))
    dirty=lookup(bound)|changedLight
    # Intentionally broken reverse link only to pre-existing intersected panels.
    hit={k for k in cache if any(value(k,prev,{obj:old[obj]})!=value(k,prev,{}) for obj in edits if obj in old)}
    bad={'hitsOnly':hit|changedLight,'endpoints':lookup(ends)|changedLight,
         'newOnly':lookup(new)|changedLight,'sameCell':{k for k in cache if (R[k[1]][0]//64,R[k[1]][2]//64) in bound}|changedLight,
         'sunOnly':{k for k in dirty if k[0]=='sun'}|changedLight,'ignoreLightVersion':lookup(bound),'safe':dirty}
    bad['centerOnly']={k for k in dirty if k in changedLight or k[0]!='sun' or footprint(list(rays(k,L))[1])&bound}
    ref={k:value(k,L,O) for k in cache}
    changed={k for k in cache if cache[k]!=ref[k]}
    assert changed<=dirty,(op,changed-dirty)
    for m,d in bad.items():
        totals[m].update(queries=len(cache),dirty=len(d),changed=len(changed),miss=len(changed-d),reuse=len(cache)-len(d),forced=sum(map(len,ref.values())),run=sum(len(ref[k]) for k in d))
    for k in cache:
        l,r=k
        bylight[l].update(queries=1,dirty=int(k in dirty),changed=int(k in changed),forced=len(ref[k]),run=len(ref[k]) if k in dirty else 0)
        log.writerow([epoch,op,(A,C),l,r,ref[k],cache[k],int(k in dirty),int(k in changed),len(ref[k]),' '.join(m for m,d in bad.items() if k in changed-d)])
    if op=='deleteReveal':
        for l in ('glass','water'):
            k=(l,'road0')
            assert cache[k][0][0][1]=='front' and ref[k][0][0][1]=='back'
    if op=='insert':
        assert ('sun','valley0') in changed and ('sun','roof0') not in changed
        assert len(set(ref['sun','road15']))>1 and ref['flash','road0']==(1.,)
    if op=='penumbra':assert ('sun','road65') in changed-bad['centerOnly']
    if op=='sweepMid':assert ('sun','road192') in changed-bad['endpoints']
    writes=sum(index(k,prev,-1)+index(k,L,1) for k in changedLight)
    print(op,'cells/edges/rewrites',len(bound),sum(len(idx[c]) for c in bound),writes,'dirty/changed',len(dirty),len(changed))
    for k in dirty: cache[k]=value(k,L,O)
    assert cache==ref
    if op=='stable': assert not dirty
    state=O,L
f.close()
for m,n in totals.items():
    print(m,dict(n))
    assert (n['miss']==0)==(m=='safe')
for l,n in bylight.items():print(l,dict(n))
# ABA release and mixed scene rejection. Separate generation from reusable contents.
live=(3,3,3,3)
def accept(batch):return batch==live
attempts=[(1,1,1,1),(3,3,1,3),(3,2,3,3),(3,3,3,2),live]
assert [accept(t) for t in attempts]==[False]*4+[True]
assert events[0][1]==events[2][1]
print('ABA old content-only match',events[0][1]==events[2][1],'generation gate rejects',sum(not accept(t) for t in attempts))
with open('ledger.csv') as stream:
    masks=Counter()
    for row in csv.DictReader(stream):
        if row['effect'] in ('sun','car','flash'):
            masks.update(row['bad_reuse'].split())
    print('direct-only misses',dict(masks))
# Granularity side-effects. Capacity in abstract units. Same public panel set
# outside edited cells, but full rebuild loses (then restores) distant detail.
def budget(front):
    mandatory=8+int(front)
    detail=2
    return {'distant':(910,640,12,100,1)} if mandatory+detail<=10 else {}
key=('sun','road640')
L=scene()[1]
before=value(key,L,budget(False))
after=value(key,L,dict(budget(True),front=F))
assert before!=after and not (swept(None,F)&set().union(*(footprint(q) for q in rays(key,L))))
print('tier switch, edit-only misses',key,before,after)
# Top removal in a shared cell must reveal remaining contributor.
other=(1018,0,6,94,1)
assert 1018//64==F[0]//64
key=('sun','road0')
prior=value(key,L,dict(front=F,other=other))
remaining=value(key,L,dict(other=other))
assert prior!=remaining and remaining!=value(key,L,{})
print('same-cell second maximum after delete',key,prior,remaining)
def validate_extra(name,old,new):
    # Diff all selected panels here. Production must also account for table remap.
    changedObjects=[obj for obj in old.keys()|new.keys() if old.get(obj)!=new.get(obj)]
    dirty=set().union(*(idx[c] for obj in changedObjects for c in swept(old.get(obj),new.get(obj))))
    original={k:value(k,L,old) for k in keys(L)}
    ref={k:value(k,L,new) for k in keys(L)}
    changed={k for k in ref if original[k]!=ref[k]}
    assert changed<=dirty
    print(name,'dirty/changed/missed',len(dirty),len(changed),len(changed-dirty))
# Reset reverse map to the synthetic cold lighting (car returns to x=1050).
idx.clear()
for k in keys(L):index(k,L,1)
validate_extra('tier removal',budget(False),dict(budget(True),front=F))
validate_extra('tier restoration',dict(budget(True),front=F),budget(False))
validate_extra('second maximum',dict(front=F,other=other),dict(other=other))
