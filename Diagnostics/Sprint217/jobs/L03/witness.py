# Planar test geometry. y up, z lateral, x sunward, all dimensions metres.
from math import sqrt,dist
from itertools import product
from collections import Counter
def quad(x,a,b,c,d,tag='stone'):
    A,B,C,D=(a,c),(b,c),(b,d),(a,d)
    return [(x,tag,t) for t in [(A,B,C),(C,D,A)]]
def edge(a,b,p):
    return (b[0]-a[0])*(p[1]-a[1])-(b[1]-a[1])*(p[0]-a[0])
def test(tr,o,v,proof):
    x,tag,T=tr
    if proof and tag!='stone': return None
    t=(x-o[0])/v[0]
    if not (.58<t<1150) or (proof and not (.60<t<965.98)):return None
    p=(o[2]+v[2]*t,o[1]+.12+v[1]*t)
    if all(edge(a,b,p)>dist(a,b)*.02 if proof else edge(a,b,p)>=0
           for a,b in zip(T,T[1:]+T[:1])):return t

def smooth(a,b,v):
    f=max(0,min(1,(v-a)/(b-a)))
    return f*f*(3-2*f)
def vis(d,r):
    return 1-.94*(1-smooth(.84*1150,1150,d))*(1-smooth(2250,3250,r))
def direction(s,z=0):
    l=sqrt(1+s*s+z*z)
    return (1/l,s/l,z/l)
lights={'sun':direction(.03),'oblique':direction(.12,.7),'grazing':direction(.001)}
wall=quad(20,-10,10,0,20)
door=quad(20,-10,-.4,0,20)+quad(20,.4,10,0,20)+quad(20,-.4,.4,3,20)
window=quad(20,-10,-.4,0,20)+quad(20,.4,10,0,20)+quad(20,-.4,.4,0,6)+quad(20,-.4,.4,8,20)
bridge=quad(20,-10,10,8,12)
far=quad(1000,-30,30,0,180)
cases=[('street',wall,0,1),('roof',wall,0,23),('door',door,0,1),('window',window,0,6.5),
       ('underpass',bridge,0,1),('deck',bridge,-6,8.5),('door_edge',door,.43,1),
       ('glass',quad(20,-10,10,0,20,'glass'),0,1),('fade',far,0,1),
       ('removed',[],0,1),('near',quad(.3,-10,10,0,20),0,1),
       ('diagonal',wall,0,9.28),('leaf',[],0,1)]
counts=Counter()
def evaluate(name,mesh,z,y,light,v,allow=True,stale=False,cached=None):
    def pts(w):
        return list(product(w,[y+u for u in w],[z+u for u in w]))
    corners=pts([-.14,.14])
    samples=pts([-.14,0,.14])
    cert=False
    if allow:
        counts['lookups']+=1
        if cached is not None:cert=cached
        for tr in mesh if cached is None else ():
            counts['triangle_candidates']+=1
            if all(test(tr,o,v,True) is not None for o in corners):
                cert=True
                break
    miss=bad=zero=0
    for i,o in enumerate(samples):
        r=[100,2600,3200][i%3]
        d=min((t for tr in mesh if (t:=test(tr,o,v,False)) is not None),default=1150)
        expected=vis(d,r)
        result=vis(1 if cert else d,r)
        miss+=result!=expected
        # negative control: extrude enclosing building through openings, all floors and lamps
        bad+=vis(1,r)!=expected
        zero+=cert and expected!=0
        counts['forced']+=1
        counts['retained']+=not cert
        counts['stale_wrong']+=stale and vis(1,r)!=expected
    counts['wrong']+=miss
    counts['wrong_box_all']+=bad
    counts['wrong_black']+=zero
    print(name,light,int(cert),miss,bad,zero)
    return cert
print('case light cert wrong wrong_box_floor_light wrong_black')
for case in cases:
    for light,v in lights.items():
        evaluate(*case,light,v,allow=light=='sun' and case[0]!='leaf')
# extended source spanning an opening: leave all directions on reference
for dz in [-.02,0,.02]:
    evaluate('penumbra',door,.55,1,'soft'+str(dz),direction(.03,dz),False)
# Full version tuple compared before a pending result can publish.
cache={}
pending=None
for rev,mesh,sunver,v in [(1,wall,1,lights['sun']),(1,wall,1,lights['sun']),
                         (2,[],1,lights['sun']),(3,wall,1,lights['sun']),
                         (3,wall,2,lights['oblique'])]:
    key=(rev,sunver,v,'street')
    if pending and pending[0]!=key:
        counts['discarded']+=1
        pending=None
    if key in cache:counts['reuse']+=1
    else:counts['build']+=1
    old=cache.get(key)
    cert=evaluate('epoch'+str(rev),mesh,0,1,'sun',v,stale=rev==2,cached=old)
    if old is not None: assert cert==any(all(test(tr,o,v,True) is not None for o in product([-.14,.14],[.86,1.14],[-.14,.14])) for tr in mesh)
    cache[key]=cert
    if rev==1: pending=(key,cert)
print(dict(counts))
assert counts['wrong']==0 and counts['wrong_black'] and counts['wrong_box_all'] and counts['stale_wrong']

slit=quad(20,-10,-.03,0,20)+quad(20,.03,10,0,20)
def hit(o):
    return any(test(tr,o,lights['sun'],False) is not None for tr in slit)
assert all(map(hit,product([-.14,.14],[.86,1.14],[-.14,.14])))
assert not hit((0,1,0))
assert not any(all(test(tr,o,lights['sun'],True) is not None for o in product([-.14,.14],[.86,1.14],[-.14,.14])) for tr in slit)
print('Separate slit control: 8/8 corners hit different faces, center miss, certificate refused.')
