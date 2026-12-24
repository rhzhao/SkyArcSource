"""Integer synthetic world, independent of GPU and renderer. Radius is compact support."""
from collections import Counter
from struct import pack, unpack
from dataclasses import dataclass

def f32(x): return unpack('f',pack('f',x))[0]
for boxes,n in [(10,255),(10,256),(65536,1),(65536,255)]:
    h=f32(boxes+n/256)
    print('pack',boxes,n,'->',int(h), round((h-int(h))*256))
print('offset',16777217,'->',int(f32(16777217)))
print('edge tile',int(f32(f32(24576-1/512)+24576)/64))

@dataclass(frozen=True)
class Lamp:
    id:int
    x:int
    z:int
    radius:int
    strength:int=1

# Offscreen mirror, street and roof share horizontal positions. Include signed boundaries.
points=[(x,z,m) for x in [-100,-65,-64,-1,0,1,33,63,64,65,96,128,192,256] for z in [-1,1,64] for m in ['street','leaf','glass','roof']]
def tile(p):return (p[0]//64,p[1]//64)
def cover(l,t):
    return max(abs(64*t[0]+32-l.x),abs(64*t[1]+32-l.z))<=32+l.radius
def value(l,p,wall):
    x,z,m=p
    if l.id==0: # low sun, residual visibility matters
        return 6 if wall and x<=65 and m=='street' else 100
    d=(x-l.x)**2+(z-l.z)**2
    if d>=l.radius**2:return 0
    transfer={'glass':3,'leaf':2,'street':1,'roof':4}[m]
    return (l.radius**2-d)*transfer*l.strength
def scene(i,n):
    lights=[Lamp(0,0,0,0),Lamp(100,-127,-2,300),Lamp(101,(-65,-1,64,128,128,64)[i],0,34)]
    if i==2:lights.append(Lamp(102,0,0,256,10))
    if i in [2,3]:lights.append(Lamp(103,65,0,81,4-i))
    lights.extend(Lamp(200+j,1+j%4,j%3,34) for j in range(n))
    return sorted(lights,key=lambda l:l.id)

def test(n,mode):
    c=Counter()
    first=None
    for i in range(6):
        lights=scene(i,n)
        wall=i not in [3,4]
        lists={}
        for t in sorted(set(map(tile,points))):
            raw=[]
            for l in lights:
                c['build_checks']+=1
                if l.id==0 or (l.radius>=128 and mode!='center'):
                    raw.append(l)
                if l.id and cover(l,t) and (mode!='center' or tile((l.x,l.z))==t):
                    raw.append(l) # overlap of global and local producers
            c['writes']+=len(raw)
            unique=list(dict.fromkeys(raw))
            c['duplicate_refs']+=len(raw)-len(unique)
            if len(unique)>32:c['over32']+=1
            if len(unique)>40:c['over40']+=1
            if mode=='clip':items=unique[:40]
            elif mode=='mask':items=unique[:32]
            elif mode=='double':items=raw
            elif len(unique)>32:
                items=lights
                c['fallback']+=1
            else:
                # dense local slot, never use id % 32
                mask=0
                for slot in range(len(unique)):mask |= 1<<slot
                assert mask<2**32
                items=[l for slot,l in enumerate(unique) if mask&(1<<slot)]
                c['stored_indices']+=len(items)
            lists[t]=items
            c['headers']+=1
        if i==3:
            assert old_epoch==2
            if mode=='late':lists=old
            else:c['reject']+=int(old_epoch!=i)
        old,old_epoch=lists,i
        for p in points:
            ref={l.id:value(l,p,wall) for l in lights}
            c['full']+=len(ref)
            out=Counter()
            c['lookup']+=1
            for l in lists[tile(p)]:
                c['queries']+=1
                out[l.id]+=value(l,p,wall)
            for k in sorted(set(ref)|set(out)):
                a,b=ref.get(k,0),out[k]
                if a!=b:
                    if not first:first=(i,p,k,a,b)
                    c['miss' if not b else 'wrong']+=1
    print(n,mode,dict(c),first)
    assert (first is None)==(mode=='safe')
for n in [0,29,30,38,260]:test(n,'safe')
for mode in ['clip','mask','center','double','late']:test(41,mode)
test(41,'safe')
