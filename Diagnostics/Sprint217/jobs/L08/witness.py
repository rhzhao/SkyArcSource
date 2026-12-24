"""Discrete analytical fixtures. No rasterizer, units m. Fractions avoid tolerance shortcuts."""
from fractions import Fraction as F
from collections import Counter
import math
def sat(x): return min(1,max(0,x))
def fade(d):
    t=sat(F(d-360,260))
    return t*t*(3-2*t)
# A synthetic projected four-sample footprint, equal weights, depth lead towards light.
# owner height delta 4m. Non-tree sentinel.
def canopy(samples,tree,d):
    bias=F(256,100) if tree else F(35,100)
    if d>=620:return F(1)
    covered=sum(a>=415 and z>bias for a,z in samples)
    return 1-F(53 if tree else 82,100)*F(covered,4)*(1-fade(d))
def leaf(i,mask,back,dusk=F(1,2)):
    # unit pigment, sun red, fill scale, height and dapple. lateral=0.
    key=sat((i+F(28,100))*F(100,128))**2*F(52,100)+F(69,100)*sat(i)
    light=key*(1+F(46,100)*F(1,2)+F(42,100)*dusk)+sat(-i)*F(95,1000)*(1-F(82,100)*dusk)
    rim=F(24,100)*back**2
    return mask*(light+F(49,100)*rim),1-dusk*(F(55,100)-F(34,100)*sat(i*mask))
gap=((414,5),)*4
full=((415,5),)*4
mixed=full[:2]+gap[2:]
short=((415,1),)*4
worlds=[('gap',gap),('edge',mixed),('solid',full),('bias',short),('move',gap),('remove',()),('replant',full),('undo',())]
receivers=[('thin',-1,1,120),('wrap',F(-1,10),0,120),('side',0,0,120),('front',1,0,120),('glass',1,0,120),('water',1,0,490),('traffic',-1,0,120),('far',1,0,620)]
trees={'thin','wrap','side','front'}
def evaluate(r,i,b,v):
    if r in trees:return leaf(i,v,b)
    return sat(i)*v,v # independent specular/visibility consumer
modes=['force','guard','backface','leaf_direct','box','zero_full','ownerless','screen','sun_shared','stale']
out={}
for mode in modes:
    stat=Counter(); seen={}; failures=Counter()
    for epoch,(event,samples) in enumerate(worlds):
        # Sun on through move, reappears on replant. One-frame flash, moving light, decaying fire.
        lights=[('sun',int(epoch not in (5,7)),samples,F(6,100) if epoch==2 else 1),
                ('car',1,gap if epoch%2 else mixed,1),('flash',int(epoch==2),gap,1),
                ('fire',F(max(0,4-epoch),4),short,1)]
        for phase in ['dynamic','cutover','stable']:
            for r,i,b,d in receivers:
                for lid,power,pattern,city in lights:
                    tree=r in trees
                    key=(epoch,lid,r)
                    if mode=='stale':key=(lid,r)
                    if mode in ('guard','stale') and phase!='dynamic':
                        stat['lookup']+=1
                    if mode in ('guard','stale') and phase!='dynamic' and key in seen:
                        value=seen[key];stat['hit']+=1
                    else:
                        empty=mode!='force' and power==0
                        if mode=='backface' and i<=0: empty=True
                        if mode=='box' and pattern and d<620: empty=True
                        if mode=='zero_full' and pattern==full and d<620: empty=True
                        if mode=='sun_shared' and lid!='sun' and (samples==full or epoch in (5,7)):empty=True
                        if empty: value=(0,0)
                        else:
                            stat['light']+=1
                            ignore=mode=='screen' and lid=='sun'
                            if d<620 and not ignore:stat['depth']+=1
                            v=1 if ignore else canopy(pattern,tree and mode!='ownerless',d)
                            value=tuple(power*x for x in evaluate(r,i,b,v*city))
                        if mode=='leaf_direct' and tree and i<=0:value=(0,value[1])
                        if mode in ('guard','stale') and phase=='cutover':
                            seen[key]=value;stat['write']+=1
                    tag=(epoch,phase,r,lid)
                    if mode=='force':out[tag]=value
                    if value!=out[tag]:
                        stat['wrong']+=1;failures[r]+=1
                        if value==(0,0):stat['false_zero']+=1
                        if stat['wrong']==1:print(mode,'first',tag,'expected',tuple(map(float,out[tag])),'got',tuple(map(float,value)))
    print(mode,dict(stat),dict(failures))
    assert (stat['wrong']==0)==(mode in ('force','guard'))
# delayed completion: never publish partially matching versions
published=(4,)*4;target=7
for result in [(6,)*4,(7,7,7,6),(7,)*4,(4,)*4]:
    ok=result==(target,)*4
    if ok:published=result
    print('depth/main/mirror/RT',result,ok,published)
assert published==(7,)*4
print('low sun 20m at 2deg',20/math.tan(math.radians(2)))
for name,pattern in worlds[:4]:
    print(name,[float(canopy(pattern,t,d)) for t in (True,False) for d in (120,490,620)])
for i,b in [(-1,1),(F(-1,10),0),(0,0),(1,0)]:
    print('leaf',i,b,tuple(map(float,leaf(i,F(47,100),b))))
