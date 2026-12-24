from math import sqrt, floor, ceil
from collections import Counter, defaultdict
from itertools import product
from struct import pack,unpack
def f(x): return unpack('f',pack('f',x))[0]
def unit(v):return tuple(f(x/sqrt(sum(y*y for y in v))) for x in v)
def point(o,d,t):return tuple(f(a+f(b*t)) for a,b in zip(o,d))
# Closed rectangles of two triangles, plane x=c, y0..y1,z0..z1. Exact plane oracle.
base=[(12.,0,4,-20,-.35),(12.,0,4,.35,20),(12.,3,4,-.35,.35),
      (1000.,0,180,61.,65.),(28.,0,8,80.,80.005),(480.,-3,50,-110,-97)]
def exact(bs,o,d,l,h):
    ts=[]
    for x,a,b,c,e in bs:
        t=(x-o[0])/d[0]
        if l<=t<=h and a<=o[1]+d[1]*t<=b and c<=o[2]+d[2]*t<=e:ts.append(t)
    return min(ts,default=None)
# 64 m coarse mathematical analogue, on unbounded interior, no assets loaded
def coarse(bs,d):
    tops=defaultdict(lambda:-1e6)
    for x,a,b,c,e in bs:
        for i in range(floor((x-.125)/64),floor((x+.125)/64)+1):
            for k in range(floor((c-.125)/64),floor((e+.125)/64)+1):
                tops[i,k]=max(tops[i,k],b+.125)
    tab=defaultdict(lambda:-8)
    for (i,k),y in tops.items():
        for n in range(19):
            h=ceil(y+8-d[1]*max((n-.5)*64,0))-8
            if h<=-8:break
            for a,b in product(range(-1,2),repeat=2):
                key=i-round(n*d[0])+a,k-round(n*d[2])+b
                tab[key]=max(tab[key],h)
    return tab
N=Counter()
def uv(p,d):return tuple(p[i]-p[0]*(d[i]/d[0]) for i in (1,2))
def build(bs,d):
    assert abs(d[0])>=max(abs(d[1]),abs(d[2]))
    tab={}
    for x,a,b,c,e in bs:
        lo=uv((x,a,c),d); hi=uv((x,b,e),d)
        for key in product(*(range(floor((l-.125)/4),floor((h+.125)/4)+1) for l,h in zip(lo,hi))):
            N['cellWrites']+=1
            low,high=tab.get(key,(1e9,-1e9))
            tab[key]=min(x-.125,low),max(x+.125,high)
    N['builds']+=1
    N['cells']+=len(tab)
    return tab
def empty(tab,o,d,l,h):
    key=tuple(floor(f(x)/4) for x in uv(o,d))
    if key not in tab:return True
    lo,hi=tab[key]
    a,b=sorted([o[0]+d[0]*l,o[0]+d[0]*h])
    return b<lo or a>hi
counters=defaultdict(Counter)
def check(bs,p,d,kind,tab,co):
    l,h,off={'town':(.58,1150.,.12),'field':(.58,495.,.017),'shore':(.07,190.,.017),'lamp':(.01,65.,0.)}[kind]
    o=point(p,(0,1,0) if kind=='town' else d,off)
    hit=exact(bs,o,d,l,h)
    keep=kind!='town' or p[1]<co[floor(p[0]/64),floor(p[2]/64)]
    skip=empty(tab,o,d,l,h)
    C=counters[kind]
    C['forced']+=1
    C['hits']+=hit!=None
    C['surviveCoarse']+=keep
    C['lookup']+=keep
    C['remain']+=keep and not skip
    C['falseSkip']+=hit!=None and (skip or not keep)
    C['outerHit']+=kind=='town' and hit!=None and hit>.84*h
    C['wrongOrigin']+=hit!=None and exact(bs,p,d,l,h)==None
    C['wrongOnscreen']+=hit!=None and exact([b for b in bs if b[0]<500],o,d,l,h)==None
    C['wrongOpaqueBox']+=not skip and hit==None
    assert (None if skip or not keep else exact(bs,o,d,l,h))==hit
for name,v in [('low',(1,.01,0)),('edge',(1,.01,.08)),('moving',(-1,.07,.01)),('flash',(1,-.1,0))]:
    d=unit(v)
    tab=build(base,d)
    co=coarse(base,d)
    for kind in (['town','field','shore'] if name in ('low','edge') else ['lamp']):
        for p in product((-80.,0.,11.4,27.9,40.,120.),(-1.,0.,1.,2.9,3.8,5.,20.,150.),(-110.,-20.,-.35,0.,.35,4.,63.,80.,100.,150.)):
            check(base,tuple(map(f,p)),d,kind,tab,co)
        # near the first edge, no y offset misses; detail range ends at x=12
        if name=='low':
            if kind=='town': check(base,(0.,f(-.2),4.),d,kind,tab,co)
            else:
                h=495 if kind=='field' else 190
                check(base,(f(12-d[0]*(h+.009)),f(1-d[1]*h),4.),d,kind,tab,co)
for k,C in counters.items():print(k,dict(C))
print('static',dict(N))
assert all(C['wrongOrigin'] for k,C in counters.items() if k!='lamp')
# Synthetic transactional invalidation and stale jobs. One light moves, another remains lit.
D=unit((1,.01,0)); o=(0.,.12,0.)
jobs={}; bad=0; wrongShared=0; prev=None
for version,(label,x,z) in enumerate([('absent',None,0),('insert',10.,0),('move',12.,9),('sweep',11.,0),('remove',None,0),('undo',10.,0)]):
    bs=[] if x is None else [(x,0,4,z-1,z+1)]
    jobs[version]=build(bs,D)
    hit=exact(bs,o,D,.58,1150.)
    if prev is not None: bad+=hit!=None and empty(prev,o,D,.58,1150.)
    print(version,label,'forced',hit,'skip',empty(jobs[version],o,D,.58,1150.))
    for phase in ('dynamic','switch','stable'):
        skip=phase!='dynamic' and empty(jobs[version],o,D,.58,1150.)
        assert (None if skip else exact(bs,o,D,.58,1150.))==hit
    lamp=unit((1,.01,.35))
    wrongShared+=(exact(bs,o,lamp,.01,65.)!=None)!=(hit!=None)
    prev=jobs[version]
print('wrongOld',bad,'wrongShared',wrongShared,'dynamic totals',dict(N))
assert bad and wrongShared
# A boundary-aligned height near 4 m, and reach clipped without +.017.
for kind,l,h,bias in [('town',.58,1150,.12),('field',.58,495,.017),('shore',.07,190,.017)]:
    d=unit((1.,.004,0.))
    p=(0.,f(3.99),0.)
    o=point(p,(0,1,0) if kind=='town' else d,bias)
    bs=[(12.,4.14,4.18,-1,1)] if kind=='town' else [(h+.009,3.,7.,-1,1)]
    tab=build(bs,d)
    # For detail +.017 < pad, a gate with padded x intervals will not fail here.
    print('offset control',kind,'unshifted gate skip',empty(tab,p,d,l,h),
          'unshifted oracle',exact(bs,p,d,l,h),'hit',exact(bs,o,d,l,h))
    assert exact(bs,o,d,l,h)!=None and not empty(tab,o,d,l,h)
# test late completion and real compare/publish gate with monotonic generation
published=None
def deliver(wanted,got):
    global published
    if wanted!=got:return False
    published=(got,jobs[got])
    return True
rejected=0
for v in range(6):
    assert deliver(v,v)
    if v:rejected+=not deliver(v,v-1)
    assert published[0]==v
print('late rejected',rejected)
