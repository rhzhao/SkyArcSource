"""Integer grid diagnostic. Coordinates in m. Every frame has three independent comparisons."""
import csv
from collections import Counter
from itertools import product
from pathlib import Path
C=Counter()
roots=Path(__file__).resolve().parent
# one block at each center with half-span (2,1,2), two emitter endpoints
blocks=[(x,1,z) for x in range(-40,41,8) for z in (-6,4,10,16,22)]
samples=list(product((-2,0,2),(-1,0,1),(-2,0,2)))
states=[(-32,1,1),(-16,1,1),(0,1,1),(0,1,0),(0,1,1),(0,-1,1),(32,1,1)]
def prove(b,x,d):
    u=max(0,abs(b[0]-x)-3)
    v=max(0,abs(b[1]-1)-1)
    w=max(0,abs(b[2])-2)
    axial=d*b[2]+2
    if u*u+v*v+w*w>256: return 'range'
    if axial<0 or 4*(u*u+v*v)>axial*axial: return 'cone'
    return 'test'
def point(p,x,d,wall):
    px,py,pz=p
    sun=int(not (wall and abs(px)<=6 and py<3)) # independent synthetic full shade
    other=1+int(py==2)
    head=[]
    for ex in (x-1,x+1):
        r2=(px-ex)**2+(py-1)**2
        # Partial cover at opaque slat z=5, x in [0,1], ray parameter 5/pz
        hit=wall and pz>5 and 0<=ex*(pz-5)+px*5<=pz
        head.append(int(d*pz>0 and r2+pz*pz<256 and r2*4<pz*pz and not hit))
    return (sun,other,*head)
def sweep(b,a,x):
    u=max(0,min(a,x)-b[0]-3,b[0]-max(a,x)-3)
    return u*u+max(0,abs(b[2])-2)**2<=256
def compare(b,x,d,wall,mode):
    vals=[]
    for dx,dy,dz in samples:
        p=(b[0]+dx,b[1]+dy,b[2]+dz)
        if mode=='test':
            vals.append(point(p,x,d,wall))
        else:
            px,py,pz=p
            vals.append((int(not (wall and abs(px)<=6 and py<3)),1+int(py==2),0,0))
    return vals
cache={}
old={}
out=csv.writer((roots/'blocks.csv').open('w',newline=''))
out.writerow(('version','old_x','x','direction','wall','block','tileX64_center','swept','gate','sun','other','head','phases_equal'))
for i,(x,d,wall) in enumerate(states):
    a=states[max(0,i-1)][0]
    for b in blocks:
        C['blocks']+=1
        swept=sweep(b,a,x)
        C['swept']+=swept
        C['interior_only']+=swept and not (sweep(b,a,a) or sweep(b,x,x))
        ref=compare(b,x,d,wall,'test')
        gate=prove(b,x,d)
        C[gate]+=1
        C['full_head']+=2*len(samples)
        C['kept_head']+=2*len(samples)*(gate=='test')
        C['other_and_sun']+=2*len(samples)
        center=point(b,x,d,False)
        for sun,other,l,r in ref:
            C['false_skip']+=(gate!='test')*(l+r)
            C['bad_sun']+=(not sun)*(l+r)
            C['bad_center']+=(not any(center[2:]))*(l+r)
            C['one_lobe']+=l!=r

        dynamic=compare(b,x,d,wall,gate)
        key=('H',b,x,d,16,1,'v1',i)
        if i:
            C['stale_rejected']+=cache[b][0]!=key
            C['old_wrong']+=old[b]!=ref
        cache[b]=(key,gate)
        phases=[dynamic]
        for phase in ('switch','stable'):
            assert cache[b][0]==key
            C['hits']+=1
            phases.append(compare(b,x,d,wall,cache[b][1]))
        assert all(v==ref for v in phases)
        # keep old result solely for poisoned-cache test
        old[b]=ref
        su,ot,l,r=map(sum,zip(*ref))
        out.writerow((i,a,x,d,wall,b,b[0]//64,swept,gate,su,ot,l+r,True))
# Explicit middle pose of long step, crossing through x=16 between x=0 and 32
for b in blocks:
    for x in range(1,32):
        if not (sweep(b,0,0) or sweep(b,32,32)):
            C['bad_endpoints']+=sum(l+r for _,_,l,r in compare(b,x,1,1,'test'))
        assert sweep(b,0,32) or prove(b,x,1)=='range'
        if not sweep(b,0,32): assert not any(l+r for _,_,l,r in compare(b,x,1,1,'test'))
assert C['false_skip']==0 and min(C[k] for k in ('bad_sun','bad_center','bad_endpoints','one_lobe','old_wrong'))>0
print(dict(C))
