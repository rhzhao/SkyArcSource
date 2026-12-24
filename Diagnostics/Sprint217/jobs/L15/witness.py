"""Synthetic 2D witness, no engine assets. Counts logical visibility samples."""
from math import tan,radians,hypot
from collections import Counter
def smooth(a,b,x):
    t=max(0,min(1,(x-a)/(b-a)))
    return t*t*(3-2*t)
def city(d,dist):
    return 1-.94*(1-smooth(.84*1150,1150,d))*(1-smooth(2250,3250,dist))
# world x,height; receiver tile width 2m. horizon-facing off-camera blocker.
receivers={'sea':(0,0),'wet':(5,2),'lake':(-5,40),'river':(-2,1),'glass':(8,12),'roof':(8,124)}
# changeID, slab x, height, material, sun elevation, headlight x, transient lightning, mirrored background, eye height
frames=[
('base',900,90,'opaque',5,40,0,1,20),
('moveLamp',900,90,'opaque',5,30,0,1,20),
('flash',900,90,'opaque',5,30,1,1,20),
('eyeWave',900,90,'opaque',5,30,0,2,60),
('edge',900,79,'opaque',5,30,0,2,60),
('fade',1050,120,'opaque',5,30,0,2,60),
('glass',900,120,'glass',5,30,0,2,60),
('leaf',900,120,'leaf',5,30,0,2,60),
('delete',900,0,'none',5,30,0,3,60),
('rebuild',900,120,'opaque',5,30,0,1,60),
('sunMoved',900,120,'opaque',9,30,0,1,60),
('twilight',900,120,'opaque',0,30,0,1,60),
('night',900,120,'opaque',0,30,0,4,60),
('undo',900,90,'opaque',5,40,0,1,20)]
# Iris samples are synthetic stress for thin occluders; production town_sun is one direction.
disc=(-.22,0,.22)
def paths(rx,y,sun):
    for offset in disc:
        slope=tan(radians(sun+offset))
        yield y+.12+(X-rx)*slope,hypot(X-rx,(X-rx)*slope)
def reference(rx,y,sun,dist):
    trans={'opaque':0,'glass':.7,'leaf':.45,'none':1}[material]
    return tuple(1-(1-city(d,dist))*(1-trans) if 0<=h<=H and d>=.58 else 1. for h,d in paths(rx,y,sun))
def cert(rx,y,sun):
    # Only certify full opaque hits in inner plateau with padding; all other cases query.
    if material!='opaque' or sun<=.22:return False
    bounds=[v for x in (rx-1,rx+1) for v in paths(x,y,sun)]
    return all(1<h<H-1 and 1.58<d<965 for h,d in bounds)
def effects(v,eye,mirror,background,other):
    # Sentinel channels, not B RGB. Preserve fill and reflections even without a beam.
    exposure=.18+.82*smooth(.045,.83,v)
    sheen=.045+.215*(1-max(0,eye/hypot(eye,100)))**4
    return (v,1-.26*(1-v),exposure*background,background*(1 if mirror else .4),sheen,other,.12)
def point(k,xx,yy,e,x,y):
    # lamp translates across a thin fence x=35. Unknown/partial uses full sample.
    f=(35-x)/(xx-x) if xx!=x else -1
    blocked=0<f<1 and y+f*(yy-y)<5
    return k,e*(.2 if blocked else 1)/(1+(xx-x)**2+(yy-y)**2)
C=Counter()
cache={}
world=0
last=None
for i,(name,X,H,material,sun,lamp,flash,bg,eye) in enumerate(frames):
    signature=X,H,material
    if signature!=last:
        world+=1;last=signature
    now=Counter()
    for rid,(x,y) in receivers.items():
        # Synthetic lights, all in range except inactive flash. Never reuse solar masks.
        other=tuple(point(k,xx,yy,e,x,y) for k,xx,yy,e in
                    [('head',lamp,3,20),('fire',9,8,8),('blast',6,9,max(0,4-i)),('flash',10,200,flash*10000)] if e)
        now['other_ref']+=len(other)
        actual=tuple(point(k,xx,yy,e,x,y) for k,xx,yy,e in
                    [('head',lamp,3,20),('fire',9,8,8),('blast',6,9,max(0,4-i)),('flash',10,200,flash*10000)] if e)
        now['other_test']+=len(actual)
        d=hypot(100-x,eye-y)
        key=(world,'sun',sun,rid,x,y,disc,'q2',1)
        if sun:
            ref=reference(x,y,sun,d)
            now['sun_ref']+=3
            now['lookup']+=1
            if rid in cache and cache[rid][0]==key:
                now['reuse']+=1
                proof=cache[rid][1]
            else:
                now['invalidate']+=int(rid in cache)
                now['build']+=1
                proof=cert(x,y,sun)
                cache[rid]=key,proof
            if proof:
                test=(city(0,d),)*3
                now['sample_skip']+=3
                now['wrong_skip']+=sum(a!=b for a,b in zip(test,ref))
                now['bad_kill_other']+=int(bool(other))
            else:
                now['sun_test']+=3
                test=reference(x,y,sun,d)
            now['bad_frustum']+=int(ref!=(1.,)*3) # x > 200 culled
            now['bad_share_main_in_mirror']+=int(rid!='sea' and ref!=(1.,)*3)
            if material!='none':
                now['bad_solid_bbox']+=int(ref!=(city(0,d),)*3)
            now['edge']+=int(len(set(ref))>1)
        else:
            test=ref=(0.,)*3
        # Main and mirror are distinct observers. No mirror town_sun in RT landscape.
        for mirror in ([False] if rid=='sea' else [False,True]):
            v=1. if mirror and sun else sum(ref)/3
            w=1. if mirror and sun else sum(test)/3
            a=effects(v,-eye if mirror else eye,mirror,bg,other)
            b=effects(w,-eye if mirror else eye,mirror,bg,actual)
            now['observer_checks']+=1
            now['mismatch']+=int(a!=b)
            if rid=='wet' and mirror and name!='night':
                now['bad_sheen']+=int(a[4]!=effects(v,eye,mirror,bg,other)[4])
        if name=='delete' and rid=='sea':pending=(i,key,ref)
        if name=='rebuild' and rid=='sea':
            assert pending[2]!=ref
            if (pending[0],pending[1])!=(i,key): now['stale_rejected']+=1
            else: raise AssertionError
        print('row',i,name,world,rid,'obs',d,'sun',ref,'candidate',test,'other',other,'cert',proof if sun else 'off')
    print(name,dict(now))
    C.update(now)
assert C['edge'] and C['stale_rejected'] and C['reuse'] and C['wrong_skip']==C['mismatch']==0
assert C['sun_ref']==C['sun_test']+C['sample_skip'] and C['other_ref']==C['other_test']
print('total',dict(C))
print('town(d=900,1050,1150)',[city(d,100) for d in (900,1050,1150)])
print('town(dist=2250,2750,3250)',[city(900,d) for d in (2250,2750,3250)])
# Scalar finite stress for an independent pre-query vis == 0 gate, no threshold.
from itertools import product
c=Counter()
for landing,plane,crown,detail,ridge,town in product((False,True),(0.,1e-8,.3,1.),(.18,1.),(.03,1.),(.03,1.),(.06,.53,1.)):
    jet=plane if landing else 1.
    pre=(1. if landing else plane)*crown*detail
    ref=(pre*town*ridge,jet)
    test=(pre*(1 if pre==0 else town)*ridge,jet)
    wrong=(pre*(1 if plane<1e-6 else town)*ridge,jet)
    c['ref']+=1
    c['candidate']+=int(pre!=0)
    c['miss']+=int(ref!=test)
    c['bad_plane_epsilon']+=int(ref!=wrong)
assert c['miss']==0 and c['bad_plane_epsilon']
print('scalar_gate',dict(c))
