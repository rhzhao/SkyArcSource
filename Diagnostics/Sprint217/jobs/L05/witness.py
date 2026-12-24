from struct import pack,unpack
from math import tan,radians
from collections import Counter
def f(x):return unpack('f',pack('f',x))[0]
def smooth(a,b,x):
    t=f(max(0,min(1,f(f(x-a)/f(b-a)))))
    return f(f(t*t)*f(3-f(2*t)))
def town(d,z):
    return f(1-f(f(f(.94)*f(1-smooth(f(f(.84)*1150),1150,d)))*f(1-smooth(2250,3250,z))))
def scene(v,r,kind):
    if kind=='back' or (kind=='arch' and v<=f(.04)):return v
    return f(v*f(1-f(f(.97)*r)))
# All fixtures within town bounds and below packed threshold. No other RT suppressor.
samples=[
('street',1,1,90,800,'arch'),('roof',0,1,90,800,'arch'),
('half',.5,1,1050,2700,'arch'),('cross',1,.5,90,800,'arch'),
('back',1,1,90,800,'back'),('ground',1,1,90,800,'ground'),
('far',1,1,90,3250,'arch'),('removed',1,1,1150,800,'arch'),
('unknown',0,1,1050,800,'arch'),('quantized',f(254/255),1,90,800,'arch')]
# Synthetic extra lights always recomputed, including after sunset.
extra={'headlight':[.25,.9,0,.1],'flash':[0,1,0,0],'blast':[1,.6,.2,0]}
counts={k:Counter() for k in ['full','keep','fullMask','forceZero','streetShared','allLights']}
for frame,period in enumerate(['day','dusk','sunset','night']):
 for name,r,u,d,z,kind in samples:
    direct=frame<2
    ref=scene(f(u*town(d,z)),r,kind) if direct else 0
    lights=[f(v[frame]*(.4 if name=='half' else 1)) for v in extra.values()]
    if period=='dusk': print(name,'town',town(d,z),'vis',ref,'omit',scene(u,r,kind))
    for mode,c in counts.items():
        skip=direct and ((mode in ['fullMask','forceZero'] and r==1) or mode in ['streetShared','allLights'])
        calc=0
        if direct and not skip:
            c['any']+=1
            c['closest']+= int(966<d<1150)
            calc=scene(f(u*town(d,z)),r,kind)
        elif skip:
            c['skip']+=1
            calc=0 if mode=='forceZero' else scene(u,r,kind)
        c['wrong_sun']+=int(calc!=ref)
        c['other_eval']+=0 if skip and mode=='allLights' else len(lights)
        c['wrong_other']+=sum(x!=0 for x in lights) if skip and mode=='allLights' else 0
for mode,c in counts.items(): print(mode,dict(c))
assert counts['keep']==counts['full']
assert all(counts[k]['wrong_sun'] for k in list(counts)[2:])
# Separate geometric sufficient condition. Solid transverse wall, flat receiver patch.
# H is guaranteed lower bound across whole footprint including lateral expansion.
def certificate(h,y,angle,known=True):
    return known and angle>.27 and h>y+1.55+1001*tan(radians(angle+.27))+.1
for name,h,y,a,known in [('street',100,0,5,True),('roof',100,40,5,True),('edge',90,0,5,True),('seam',100,0,5,False),('horizon',100,0,.1,True),('higherSun',100,0,6,True)]:
    print(name,'center',h>y+1.55+1000*tan(radians(a)),'proof',certificate(h,y,a,known))
assert not certificate(90,0,5) and certificate(100,0,5)
# One cell, version tuple includes monotone generation (undo is fresh).
cache={};stats=Counter()
for gen,(action,h,y,a,d) in enumerate([('initial',100,0,5,90),('move',100,0,5,1050),('demolish',100,0,5,1150),('terrainCut',0,0,5,1150),('rebuild',0,0,5,90),('undo',100,0,5,90),('raise',100,40,5,90),('sun',100,40,6,90)]):
    key=(gen,h,y,a,d)
    def full():return scene(town(d,800),float(certificate(h,y,a)),'arch')
    expected=full()
    if gen:
        if oldkey!=key:stats['late_rejected']+=1
        stats['stale_would_differ']+=int(oldvalue!=expected)
    for phase in ('dynamic','switch','stable'):
        stats['lookup']+=1
        if key not in cache:
            stats['rebuild']+=1
            value=full()
            cache[key]=value
        else:
            value=cache[key];stats['reuse']+=1
        assert value==expected
    print(gen,action,expected)
    oldkey,oldvalue=key,value
print('version_model',dict(stats))
