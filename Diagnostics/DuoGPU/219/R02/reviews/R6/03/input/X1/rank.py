"""X1 R6, isolated CPU protocol. No Metal, timing, or cross-frame image reuse."""
from dataclasses import dataclass,replace
from pathlib import Path
from random import Random
from runpy import run_path
from struct import pack,unpack,calcsize

base=run_path(str(Path(__file__).with_name('pull.py')))
F,run,token=base['Fragment'],base['run'],base['token']
MAX=(1<<64)-1
FMT='<8I8BQ'
assert calcsize(FMT)==48

class Reject(Exception):
    pass

def need(ok,reason):
    if not ok:
        raise Reject(reason)

def bits(v):
    return bin(v).count('1')

@dataclass(frozen=True)
class Lease:
    space:int
    frame:int
    scene:int=218
    resource:int=3
    pool:int=4
    view:int=1

def index(w,p):
    x,y=p%w,p//w
    return (y//16*((w+15)//16)+x//16, (y%16)*16+x%16)

def encode(lanes,frame):
    masks=[0]*8
    for i in lanes:
        need(0<=i<256,'lane')
        masks[i//32]|=1<<(i%32)
    offsets=[]
    count=0
    for m in masks:
        offsets.append(count)
        count+=bits(m)
    need(max(offsets)<=224 and count==len(lanes)<=256,'count')
    return pack(FMT,*masks,*offsets,frame)

def rank(header,i,frame):
    fields=unpack(FMT,header)
    masks,offsets,epoch=fields[:8],fields[8:16],fields[16]
    need(epoch==frame,'stale header')
    s,b=divmod(i,32)
    need(masks[s]>>b&1,'missing bit')
    result=offsets[s]+bits(masks[s]&((1<<b)-1))
    total=sum(map(bits,masks))
    need(result<total<=256,'rank overflow')
    return result

class Slot:
    """Storage persists only to simulate stale bytes. No per-record epoch in the layout."""
    def __init__(self,w,h,space=1):
        self.w,self.h=w,h
        self.n=((w+15)//16)*((h+15)//16)
        self.space=space
        self.last=0
        self.headers={}
        self.data={}
        self.readers=set()
        self.live=None
        self.sealed=False

    def begin(self,key):
        need(not self.readers and self.live is None,'busy')
        need(key.space==self.space and self.last<key.frame<=MAX,'frame reuse')
        self.last=key.frame  # consumed even on abort
        self.live=key
        self.failed=False
        self.sealed=False

    def invalidate(self,key):
        need(self.live==key,'batch')
        self.sealed=False
        self.failed=True

    def cancel(self):
        need(not self.readers,'busy')
        self.live=None
        self.sealed=False

    def produce(self,key,mode,flags,results,fault=''):
        need(key==self.live and not self.failed and not self.sealed and mode in ('L','G'),'batch')
        tiles={}
        for p in flags:
            need(0<=p<self.w*self.h,'edge')
            t,i=index(self.w,p)
            tiles.setdefault(t,{})[i]=p
        for t in (sorted(tiles,reverse=True) if mode=='L' else range(self.n)):
            lanes=tiles.get(t,{})
            if not lanes:
                need(mode=='G','empty list')
                self.headers[t]=encode([],key.frame)
                continue
            if fault=='omit_tile':
                continue
            ordered=sorted(lanes)
            written=0  # transient completion reduction; no persistent validity map
            for j,i in enumerate(ordered):
                p=lanes[i]
                need(p in results,'missing result')
                if fault=='missing_record' and not j:
                    continue
                self.data[t*256+j]=results[p]
                written+=1
            need(written==len(ordered),'partial block')
            if fault!='missing_header':
                self.headers[t]=encode(ordered,key.frame)
        self.sealed=True

    def acquire(self,key,reader):
        need(key==self.live and self.sealed and reader not in self.readers,'batch')
        self.readers.add(reader)

    def read(self,key,reader,p,valid):
        need(key==self.live and self.sealed and reader in self.readers,'batch')
        need(valid and 0<=p<self.w*self.h,'predicate')
        t,i=index(self.w,p)
        need(t in self.headers,'no header')
        j=rank(self.headers[t],i,key.frame)
        need(t*256+j in self.data,'unwritten')
        return self.data[t*256+j],(t,j)

    def consume(self,key,reader,p,expected):
        # CPU diagnostic oracle only. A header is not a per-record commit bit.
        v,addr=self.read(key,reader,p,True)
        need(v==expected,'oracle mismatch')
        return addr

    def release(self,reader):
        need(reader in self.readers,'reader')
        self.readers.remove(reader)

def compare(w,h,draws):
    # Independent reverse-order visibility and exact four-word ownership oracle.
    win={}
    for f in reversed(draws):
        if not f.discard and (f.p not in win or f.z>win[f.p].z):
            win[f.p]=f
    ids={p for p,f in win.items() if f.site in (2,3,5,6,7)}
    for mode in 'LG':
        stats={}
        out,used,_=run(w,h,draws,mode=mode,stats=stats)
        need(used==ids,'membership')
        k=Lease(1,1)
        slot=Slot(w,h)
        slot.begin(k)
        slot.produce(k,mode,ids,out)
        if mode=='G':
            assert len(slot.headers)==slot.n
        slot.acquire(k,'P3')
        slot.acquire(k,'audit')
        seen={}
        for p in sorted(ids,reverse=True):
            addr=slot.consume(k,'P3',p,token(win[p]))
            need(addr not in seen,'writeback')
            seen[addr]=p
            assert slot.consume(k,'audit',p,token(win[p]))==addr
        need(seen==stats['route'] and len(seen)==len(ids),'bijection')
        slot.release('P3')
        slot.release('audit')
        slot.cancel()

def negative_cases():
    def reject(reason,op):
        try:
            op()
        except Reject as err:
            assert str(err)==reason,(str(err),reason)
            return
        raise AssertionError(reason)
    k=Lease(1,1)
    q=Lease(1,2)
    ids={0,2,255}
    old={p:(1,p,3,4) for p in ids}
    new={p:(2,p,3,4) for p in ids}
    for mode in 'LG':
        for fault in ('omit_tile','missing_header','missing_record','stale_record'):
            s=Slot(16,16)
            s.begin(k)
            s.produce(k,mode,ids,old)
            s.cancel()
            s.begin(q)
            if fault=='missing_record':
                reject('partial block',lambda:s.produce(q,mode,ids,new,fault))
                reject('batch',lambda:s.acquire(q,'P3'))
            else:
                s.produce(q,mode,ids,new,fault)
                s.acquire(q,'P3')
                if fault=='stale_record':
                    # Adversarial corruption AFTER publication. Epoch alone cannot tell.
                    s.data[0]=old[0]
                    value,_=s.read(q,'P3',0,True)
                    assert value==old[0]
                    reject('oracle mismatch',lambda:s.consume(q,'P3',0,new[0]))
                else:
                    reject('stale header',lambda:s.read(q,'P3',0,True))
                s.release('P3')
            s.cancel()
            reject('frame reuse',lambda:s.begin(q))
    print('PASS L/G missing block, record without header, incomplete publish, retry reuse rejected')
    print('LIMIT fresh header + stale record after publication: header alone accepts; independent oracle rejects')
    s=Slot(16,16)
    s.begin(k)
    s.produce(k,'L',ids,old)
    s.acquire(k,'P3')
    s.acquire(k,'audit')
    reject('missing bit',lambda:s.read(k,'P3',1,True))
    reject('predicate',lambda:s.read(k,'P3',0,False))
    reject('rank overflow',lambda:rank(encode([255],1)[:39]+bytes([255])+encode([255],1)[40:],255,1))
    for name in ('space','scene','resource','pool','frame','view'):
        reject('batch',lambda:s.read(replace(k,**{name:99}),'P3',0,True))
    actual={s.consume(k,'P3',p,old[p]) for p in ids if p!=2}
    reject('bijection',lambda:need(actual=={(0,j) for j in range(len(ids))},'bijection'))
    s.invalidate(k)
    reject('batch',lambda:s.read(k,'audit',0,True))
    reject('batch',lambda:s.acquire(k,'late'))
    reject('batch',lambda:s.produce(k,'G',ids,new))
    s.release('P3')
    reject('busy',s.cancel)
    reject('busy',lambda:s.begin(q))
    s.release('audit')
    s.cancel()
    reject('batch',lambda:s.read(k,'audit',0,True))
    alias=replace(k,frame=(1<<32)+1)
    s.begin(alias)
    s.produce(alias,'L',ids,new,'omit_tile')
    s.acquire(alias,'P3')
    reject('stale header',lambda:s.read(alias,'P3',0,True))
    s.release('P3')
    s.cancel()
    top=replace(k,frame=MAX)
    s.begin(top)
    s.produce(top,'G',ids,new)
    s.cancel()
    for v in (0,1,MAX,MAX+1):
        reject('frame reuse',lambda:s.begin(replace(k,frame=v)))
    # A new namespace uses fresh, disjoint backing after drain.
    fresh=Slot(16,16,space=2)
    fresh.begin(Lease(2,1))
    assert not fresh.headers and not fresh.data
    print('PASS wrong bit/predicate/rank, six Lease fields, unconsumed, pinned readers, expired read, u64 wrap blocked')

def cases():
    def rays(ps):
        return [F(p,.2,(1<<32)+p,2,False,p%8) for p in ps]
    compare(17,19,[])
    compare(16,16,rays([255]))
    compare(17,19,rays([322]))
    compare(16,16,rays(range(256)))
    compare(17,19,rays([0,1])+[F(0,.2,2<<32,0),F(1,.4,3<<32,0,True)])
    compare(64,32,rays([y*64+x for y in (0,16) for x in (0,16,32,48)]))
    compare(64,32,rays(range(8)))
    rng=Random(219)
    for _ in range(96):
        w,h=rng.randint(1,49),rng.randint(1,37)
        draws=[F(rng.randrange(w*h),rng.choice([.2,.6,.6,1.]),(1<<32)+i,
                 rng.randrange(12),rng.random()<.2,rng.randrange(8)) for i in range(2*w*h)]
        compare(w,h,draws)
    print('PASS compact vs original L/G: 96 layered + 7 targeted fixtures, P3 and audit, mask/prefix inverse')
    negative_cases()
    for w,h in ((1536,1081),(2853,2007)):
        P=w*h
        N=((w+15)//16)*((h+15)//16)
        extra=16*(256*N-P)+48*N
        print(w,h,'padding B',16*(256*N-P),'header B',48*N,'delta B/slot',extra,
              'full header reads+writes GB/s @45 R=P/4',round((48*N+12*P)*45/1e9,4))

if __name__=='__main__':
    cases()
