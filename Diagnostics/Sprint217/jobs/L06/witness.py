from collections import Counter
from itertools import product
from math import radians,tan
# Orthogonal projection in a blocker plane. All distances in metres.
edges=[(0,0),(1,0),(-1,0),(0,1),(0,-1)]
corners=list(product((-1,1),repeat=2))
def test(name,half,kind='sun',d=1000,shift=0,f=.5,r=.5,material='solid',offset=0,dist=100,rev=1,lightrev=1,consumer='direct',power=1):
    assert kind=='sun' or d<1200
    t=0 if kind=='sun' else d/1200
    spread=d*tan(radians(.27)) if not t else 6*t
    w=(1-t)*(r+f)+spread
    def blocked(x,y):
        if max(abs(x-offset),abs(y))>half: return 0
        return dict(solid=1,glass=.2,leaf=.5,gap=int(abs(x-2)>.4))[material]
    def smooth(a,b,x):
        u=max(0,min(1,(x-a)/(b-a)))
        return u*u*(3-2*u)
    # distinct model of B single-ray city residual, independently sampled below
    attenuation=.94*(1-smooth(966,1150,d))*(1-smooth(2250,3250,dist)) if consumer=='city' else 1
    ref=[]
    for (a,b),(i,j),(u,v) in product(corners,corners,edges):
        x=shift+(1-t)*(a*r+i*f)+spread*u
        y=(1-t)*(b*r+j*f)+spread*v
        ref.append(power*(1-attenuation*blocked(x,y)))
    truth=sum(ref)/len(ref)
    key=(kind,d,shift,f,r,material,offset,half,dist,rev,lightrev,consumer,power)
    bounds=abs(shift-offset)
    valid=material=='solid' and consumer=='direct'
    lookup=key in cache
    if not lookup:
        cache[key]=valid and bounds+w<half-1e-6
    modes=dict(center=blocked(shift,0)==1,
               omit_filter=valid and bounds+w-(1-t)*f<half-1e-6,
               omit_radius=valid and bounds+w-spread<half-1e-6,
               safe=cache[key])
    totals['reuse' if lookup else 'build']+=1
    totals['full']+=len(ref)
    for mode,skip in modes.items():
        totals[mode+'_queries']+=len(ref)*int(not skip)
        totals[mode+'_errors']+=int(skip and truth>0)
        totals[mode+'_skip']+=int(skip)
    assert not modes['safe'] or max(ref)==0
    means[name]=truth
    print(name,kind,'extent',round(w,5),'mean',round(truth,7),'skip',','.join(k for k,v in modes.items() if v) or '-', 'reuse' if lookup else 'build')
    return key
means={}
cache={}
totals=Counter()
old=test('street',7)
test('stable',7)
test('rim',2)
test('filter_only',5.4)
test('receiver_edge',5.4,r=1,f=0)
test('area_rim',3,'lamp')
test('area_filter',5.12,'lamp')
test('car',7,'lamp')
test('car_moves',7,'lamp',shift=4,lightrev=2)
test('flash',0,'lightning',shift=8,power=10)
test('blast',0,'blast',shift=9,power=.25)
test('glass',7,material='glass')
test('leaf',7,material='leaf')
test('opening',8,material='gap',f=1.5)
test('reflected',7,consumer='reflection')
test('offscreen_low',5,d=1143)
test('city_inner',7,d=900,consumer='city')
test('city_fade',7,dist=2750,consumer='city')
test('moved',7,offset=4,rev=2)
removed=test('removed',-1,rev=3)
undo=test('rebuilt',7,rev=4)
assert means['stable']==0 and means['car_moves']>0 and means['flash']==10 and means['blast']==.25
def publish(job,live):
    return job==live
assert cache[old] and not cache[removed] and cache[undo]
assert not publish(old,removed) and not publish(old,undo) and publish(undo,undo)
print('staleRejected 2, currentAccepted 1',dict(totals))
assert all(totals[m+'_errors'] for m in ('center','omit_filter','omit_radius'))
for a in (5,1):
    print(a,'length',*[round(100/tan(radians(a+i)),3) for i in (-.27,0,.27)])
# A city hit in the inner band plus another returned hit outside it.
for d,dist in ((900,100),(1058,100),(900,2750),(1058,2750)):
    print('city',d,dist,1-.94*(1 if d==900 else .5)*(1 if dist==100 else .5))
print('ridge_2x2',1-.97*((255+255+255+0)/4/255))
