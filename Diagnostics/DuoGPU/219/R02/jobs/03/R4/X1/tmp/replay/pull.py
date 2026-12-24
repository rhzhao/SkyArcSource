"""R4 CPU-only pull model. The token stands for all four result words, not rendering."""
from typing import NamedTuple
from math import isfinite
from random import Random

class Fault(ValueError):
    pass

def need(cond, reason):
    if not cond:
        raise Fault(reason)

class Fragment(NamedTuple):
    p: int
    z: float
    owner: int
    site: int
    discard: bool = False
    octant: int = 0

U32=(1<<32)-1

def owner64(base,count,local,primitive):
    # base = sum of previous draw instance counts, excluding baseInstance.
    need(0<=base and 0<count and base+count<=U32 and 0<=local<count
         and 0<=primitive<=U32,'owner range')
    return ((base+local+1)<<32) | primitive

def water(site):
    return site in (1,4,8)

def token(f):
    return (f.owner >> 32, f.owner & 0xffffffff, f.p, (f.site << 8) | f.octant)

def reference(draws):
    # Independent reference: reverse original order breaks Equal ties.
    ref = {}
    for f in reversed(draws):
        if not f.discard and (f.p not in ref or f.z > ref[f.p].z):
            ref[f.p] = f
    return {p:token(f) for p,f in ref.items()}

def run(w,h,draws,lake=False,fault='',log=None):
    log = [] if log is None else log
    def enter(stage):
        need(fault != 'stale_'+stage, 'lease')
        log.append(stage)
    enter('emit')
    need(0<w<=65535 and 0<h<=65535,'dimensions')
    nx,ny=(w+15)//16,(h+15)//16
    targets={2,3,5,6,7}
    if lake:
        targets.add(4)
    winners,flags,payload={},{},{}
    seen=set()
    for f in draws:
        need(0<=f.p<w*h and 0<f.z<=1 and isfinite(f.z),'raster')
        need(2**32<=f.owner<2**64 and (f.p,f.owner) not in seen,'owner')
        seen.add((f.p,f.owner))
        if f.discard or (f.p in winners and f.z<winners[f.p].z):
            continue
        winners[f.p]=f
        flags[f.p]=0
        if f.site in targets:
            need(1<=f.site<=8 and 0<=f.octant<8,'encoding')
            flags[f.p]=1 | ((water(f.site))<<1) | ((f.site-1)<<2) | (f.octant<<5)
            a=(float(f.p),0.,0.,1.)
            b=tuple(-1. if f.octant>>k&1 else 1. for k in range(3))+(100.,)
            need(all(map(isfinite,a+b)),'ray emit')
            payload[f.p]=(f,a,b)
    enter('scan')
    def rows(tile):
        tx,ty=tile%nx,tile//nx
        for y in range(ty*16,min(ty*16+16,h)):
            for x in range(tx*16,min(tx*16+16,w)):
                yield y*w+x
    active=[t for t in range(nx*ny) if any(flags.get(p,0) for p in rows(t))]
    if fault=='dup_tile': active.append(active[0])
    if fault=='lost_tile': active.pop()
    if fault=='bad_args': active.append(nx*ny)
    need(len(active)<=nx*ny and len(set(active))==len(active)
         and all(0<=t<nx*ny for t in active),'indirect')
    args=(len(active),1,1)
    enter('pull')
    if not args[0]:
        log.append('skip_empty')  # no indirect dispatch in scalar model
    bounce={}
    for t in reversed(active):   # no assumption about tile publication order
        groups=[[] for _ in range(8)]
        for p in rows(t):
            if flags.get(p,0):
                lane=((p//w)%16)*16+(p%w)%16
                groups[lane//32].append(p)
        compact=[p for part in groups for p in part]
        need(0<len(compact)<=256,'compact')
        for base in range(0,len(compact),32):
            for p in compact[base:base+32]:
                f,a,b=payload[p]
                if fault=='nonfinite_A': a=a[:3]+(float('inf'),)
                if fault=='nonfinite_B': b=(float('nan'),)+b[1:]
                need(all(map(isfinite,a+b)),'ray pull')
                need(sum((x<0)<<k for k,x in enumerate(b[:3]))==f.octant,'octant')
                flag=flags[p]
                need(flag&1 and 1+((flag>>2)&7)==f.site and flag>>5==f.octant
                     and bool(flag&2)==(water(f.site)) and f==winners[p],'payload')
                need(p not in bounce,'duplicate')
                bounce[p]=token(f)
    if fault=='swap':
        a,b=list(bounce)[:2]
        bounce[a],bounce[b]=bounce[b],bounce[a]
    if fault=='lost': bounce.pop(next(iter(bounce)))
    if fault=='old': bounce[w*h]=(-1,)*4
    enter('shade')
    used=set()
    result={}
    for f in draws:
        if f.discard or winners[f.p].z!=f.z or winners[f.p].owner!=f.owner:
            continue
        p=f.p
        need(p not in result,'double shade')
        if f.site in targets:
            need(p in bounce and bounce[p]==token(f),'writeback')
            used.add(p)
            result[p]=bounce[p]
        else:
            need(not flags[p],'stale flag')
            result[p]=token(f)
    need(used==set(bounce),'unconsumed')
    enter('publish')
    need(result==reference(draws),'color token')
    return result,used,len(active)

def cases():
    # Equal glass vs glass, later tree, cutout, and an equal-depth non-ray winner.
    draws=[Fragment(0,.2,1,2),Fragment(0,.2,2,5),Fragment(1,.1,3,2),
           Fragment(1,.5,4,0),Fragment(2,.1,5,6),Fragment(2,.9,6,0,True),
           Fragment(3,.3,7,5),Fragment(3,.3,8,0),Fragment(322,1.,9,4,False,7)]
    assert owner64(0,1,0,0)==1<<32 and owner64(U32-1,1,0,U32)==(1<<64)-1
    assert len({owner64(base,n,i,j) for base,n in ((0,2),(2,3))
                for i in range(n) for j in range(4)})==20
    for bad in ((U32,1,0,0),(0,1,1,0),(0,1,0,1<<32)):
        try:
            owner64(*bad)
        except Fault:
            continue
        raise AssertionError(bad)
    draws=[f._replace(owner=owner64(f.owner-1,1,0,0)) for f in draws]
    assert run(17,19,draws)[1]=={0,2}
    assert run(17,19,draws,True)[1:]==({0,2,322},2)
    log=[]
    assert run(1,1,[],log=log)[1:]==(set(),0) and 'skip_empty' in log
    for bad in (Fragment(0,.1,0,2),Fragment(0,.1,1,2),Fragment(0,0.,1<<32,2)):
        try:
            run(1,1,[bad])
        except Fault:
            continue
        raise AssertionError(bad)
    assert [i for i in range(1,9) if water(i)]==[1,4,8]
    print('PASS 1-based owner64, maximum and overflow, sentinel, zero depth, water, empty dispatch skipped')
    full=[Fragment(i,.5,2**32+i,2,False,i%8) for i in range(256)]
    assert len(run(16,16,full)[1])==256
    rng=Random(218)
    for _ in range(64):
        w,h=rng.randint(1,35),rng.randint(1,31)
        layers=[Fragment(rng.randrange(w*h),rng.choice([.1,.4,.4,.7,1.]),owner64(i,1,0,0),
                         rng.randrange(12),rng.random()<.18,rng.randrange(8))
                for i in range(3*w*h)]
        for lake in (False,True):
            run(w,h,layers,lake)
    for bad in ('stale_emit','stale_scan','stale_pull','stale_shade','stale_publish',
                'dup_tile','lost_tile','bad_args','lost','swap','old','nonfinite_A','nonfinite_B'):
        log=[]
        try:
            run(17,19,draws,True,bad,log)
        except Fault as e:
            if bad.startswith('stale_'):
                assert str(e)=='lease' and bad[6:] not in log
            print('rejected',bad,str(e))
        else:
            raise AssertionError(bad)
    print('PASS pull: 128 layered fixtures plus equal, cutout, empty, 256, partial tiles; 13 faults')
    print('Tokens validate ownership, not RT or pixel colors.')

if __name__=='__main__':
    cases()
