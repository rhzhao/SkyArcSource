"""X1 R7, isolated CPU protocol. No Metal, timing, or cross-frame image reuse."""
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

BATCH='<10Q'
ABI=7
assert calcsize(BATCH)==80

@dataclass(frozen=True,eq=False)
class Ticket:
    backing:int
    key:Lease
    attempt:int
    serial:int
    role:str

    def batch(self):
        k=self.key
        return pack(BATCH,k.space,k.frame,k.scene,k.resource,k.pool,k.view,
                    self.backing,self.attempt,self.serial,ABI)

class Slot:
    """Serial model of a submission lock. Only completion permits reuse."""
    counter=0
    def __init__(self,w,h,space=1,chain=None):
        self.w,self.h=w,h
        self.n=((w+15)//16)*((h+15)//16)
        self.space=space
        self.chain=chain
        Slot.counter+=1
        self.backing=Slot.counter
        self.last=self.attempt=self.serial=0
        self.headers={}
        self.data={}
        self.batch=b''
        self.state='idle'
        self.writer=None
        self.pending=set()
        self.failed=False

    def begin(self,key):
        need(self.state=='idle','busy')
        need(key.space==self.space,'namespace')
        need(0<key.frame<=MAX and key.frame>=self.last,'frame reuse')
        serial=(self.chain.serial if self.chain else self.serial)+1
        need(self.attempt<MAX and serial<=MAX and self.backing<=MAX,'exhausted')
        need(all(type(x) is int and 0<=x<=MAX for x in vars(key).values()),'lease')
        self.last=key.frame
        self.attempt+=1  # never rolled back, including unsubmitted work
        tokens=tuple(Ticket(self.backing,key,self.attempt,serial,r)
                     for r in ('writer','P3','audit'))
        self.writer=tokens[0]
        self.pending=set(tokens)
        self.state='encoded'
        self.failed=False
        self.started=False
        return tokens

    def submit(self,w):
        need(w is self.writer and self.state=='encoded','ticket')
        if self.chain:
            need(self.chain.serial+1==w.serial,'sequence')
            need(self.chain.submit(snapshot=w.key).route=='T','not committed')
        self.serial=w.serial
        self.state='submitted'

    def cancel(self,w):
        need(w is self.writer and self.state in ('encoded','submitted','sealed'),'ticket')
        self.failed=True
        if self.state=='encoded':
            self.pending.clear()
            self.writer=None
            self.state='idle'
        else:
            self.state='quarantine'  # cannot revoke an already-issued write

    def writable(self,w):
        need(w is self.writer and w in self.pending and self.state=='submitted','write')

    def store(self,w,addr,value):
        self.writable(w)
        need(0<=addr<256*self.n,'address')
        self.data[addr]=value

    def produce(self,w,mode,flags,results,fault='',visible=True):
        self.writable(w)
        need(mode in ('L','G') and not self.started,'mode')
        self.started=True
        self.batch=w.batch()
        tiles={}
        for p in flags:
            need(0<=p<self.w*self.h,'edge')
            t,i=index(self.w,p)
            tiles.setdefault(t,{})[i]=p
        for t in (sorted(tiles,reverse=True) if mode=='L' else range(self.n)):
            lanes=tiles.get(t,{})
            if not lanes:
                need(mode=='G','empty list')
                self.headers[t]=encode([],w.attempt)
                continue
            if fault=='omit_tile':
                continue
            ordered=sorted(lanes)
            issued=0
            for j,i in enumerate(ordered):
                p=lanes[i]
                need(p in results,'missing result')
                if fault=='missing_record' and not j:
                    continue
                self.store(w,t*256+j,results[p])
                issued+=1
            need(issued==len(ordered),'partial block')
            if fault!='missing_header':
                self.headers[t]=encode(ordered,w.attempt)
        need(visible,'unsealed')
        self.state='sealed'

    def read(self,r,p,valid):
        need(r in self.pending and r.role in ('P3','audit') and self.state=='sealed','reader')
        need(valid and 0<=p<self.w*self.h,'predicate')
        need(self.batch==r.batch(),'batch bytes')
        t,i=index(self.w,p)
        need(t in self.headers,'no header')
        j=rank(self.headers[t],i,r.attempt)
        need(t*256+j in self.data,'unwritten')
        return self.data[t*256+j],(t,j)

    def consume(self,r,p,expected):
        v,addr=self.read(r,p,True)
        need(v==expected,'oracle mismatch')
        return addr

    def finish(self,t,error=False):
        need(t in self.pending and self.state in ('submitted','sealed','quarantine'),'ticket')
        if error or self.state=='submitted':
            self.failed=True
            self.state='quarantine'
        self.pending.remove(t)
        if not self.pending:
            self.state='done'
            if self.chain:
                return self.chain.finish(t.serial,self.failed)
            return 'error' if self.failed else 'complete'

    def retire(self,w):
        need(w is self.writer and self.state=='done' and not self.pending,'busy')
        need(not self.chain or w.serial not in self.chain.jobs,'ordered')
        self.writer=None
        self.state='idle'

def complete(s,tokens):
    for t in tokens:
        s.finish(t)
    s.retire(tokens[0])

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
        tickets=slot.begin(k)
        writer,p3,audit=tickets
        slot.submit(writer)
        slot.produce(writer,mode,ids,out)
        if mode=='G':
            assert len(slot.headers)==slot.n
        seen={}
        for p in sorted(ids,reverse=True):
            addr=slot.consume(p3,p,token(win[p]))
            need(addr not in seen,'writeback')
            seen[addr]=p
            assert slot.consume(audit,p,token(win[p]))==addr
        need(seen==stats['route'] and len(seen)==len(ids),'bijection')
        complete(slot,tickets)

def reject(reason,op):
    try:
        op()
    except Reject as err:
        assert str(err)==reason,(str(err),reason)
        return
    raise AssertionError(reason)

class MemoryFault(Slot):
    """Inject between issue and memory. The producer's counter is unaffected."""
    defect=''
    def store(self,w,addr,value):
        self.writable(w)
        if addr==0:
            if self.defect=='lost':
                return
            if self.defect=='misaddress':
                addr=1
        super().store(w,addr,value)

def negative_cases():
    k=Lease(1,1)
    q=Lease(1,2)
    ids={0,2,255}
    old={p:(1,p,3,4) for p in ids}
    new={p:(2,p,3,4) for p in ids}
    def published(s,key=k,mode='L',out=old,fault=''):
        tokens=s.begin(key)
        w=tokens[0]
        s.submit(w)
        s.produce(w,mode,ids,out,fault)
        return tokens
    for mode in 'LG':
        for defect in ('omit_tile','missing_header','missing_record','lost','misaddress','overwrite'):
            s=MemoryFault(16,16)
            complete(s,published(s,k,mode))
            tickets=s.begin(q)
            w,r,a=tickets
            s.submit(w)
            s.defect=defect
            if defect=='missing_record':
                reject('partial block',lambda:s.produce(w,mode,ids,new,defect))
                reject('reader',lambda:s.read(r,0,True))
            else:
                s.produce(w,mode,ids,new,defect)
                if defect in ('omit_tile','missing_header'):
                    reject('stale header',lambda:s.read(r,0,True))
                else:
                    if defect=='overwrite':
                        s.data[0]=old[0]
                    assert s.read(r,0,True)[0]==old[0]
                    reject('oracle mismatch',lambda:s.consume(a,0,new[0]))
            s.cancel(w)
            complete(s,tickets)
    print('PASS L/G stale tile, unpublished header and producer-known missing record rejected')
    print('LIMIT L/G silent store loss, misaddress, post-seal overwrite: issued count and fresh header pass; independent oracle rejects')
    s=Slot(16,16)
    t=published(s)
    w,r,a=t
    reject('missing bit',lambda:s.read(r,1,True))
    reject('predicate',lambda:s.read(r,0,False))
    reject('rank overflow',lambda:rank(encode([255],1)[:39]+bytes([255])+encode([255],1)[40:],255,1))
    actual={s.consume(r,p,old[p]) for p in ids if p!=2}
    reject('bijection',lambda:need(actual=={(0,j) for j in range(len(ids))},'bijection'))
    ref=s.batch
    for offset in range(0,80,8):
        b=bytearray(ref)
        b[offset+7]^=128
        s.batch=bytes(b)
        for reader in (r,a):
            reject('batch bytes',lambda:s.read(reader,0,True))
    s.batch=ref
    other=Slot(16,16)
    u=published(other,replace(k,view=2),out=new)
    assert s.headers==other.headers and w.serial==u[0].serial
    def swap():
        for name in ('batch','headers','data'):
            x,y=getattr(s,name),getattr(other,name)
            setattr(s,name,y)
            setattr(other,name,x)
    swap()
    reject('batch bytes',lambda:s.read(r,0,True))
    reject('batch bytes',lambda:other.read(u[1],0,True))
    swap()
    reject('ticket',lambda:s.finish(u[1]))
    complete(other,u)
    complete(s,t)
    reject('namespace',lambda:s.begin(Lease(2,1)))
    assert s.batch==ref and s.attempt==1
    s.attempt=1<<32
    t=published(s,k,fault='omit_tile')
    reject('stale header',lambda:s.read(t[1],0,True))
    complete(s,t)
    s.attempt=MAX-1
    t=published(s,replace(k,frame=MAX))
    assert t[0].attempt==MAX and s.consume(t[1],0,old[0])==(0,0)
    complete(s,t)
    for v in (0,1,MAX+1):
        reject('frame reuse',lambda:s.begin(replace(k,frame=v)))
    reject('exhausted',lambda:s.begin(replace(k,frame=MAX)))
    fresh=Slot(16,16,space=2)
    assert not fresh.headers and not fresh.data and fresh.backing!=s.backing
    complete(fresh,published(fresh,Lease(2,1)))
    print('PASS bit/predicate/rank/coverage, 10 packed fields x 2 readers, cross-bound views, same-backing namespace restart, u64 exhaustion')
    s=Slot(16,16)
    abandoned=s.begin(k)
    s.cancel(abandoned[0])
    reject('ticket',lambda:s.finish(abandoned[0]))
    t=s.begin(k)
    w,r,a=t
    assert w.serial==abandoned[0].serial and w.attempt!=abandoned[0].attempt
    s.submit(w)
    reject('unsealed',lambda:s.produce(w,'G',ids,old,visible=False))
    reject('reader',lambda:s.read(r,0,True))
    s.cancel(w)
    complete(s,t)
    def snapshot():
        return (s.writer,s.state,s.failed,s.pending.copy(),s.batch,dict(s.headers),dict(s.data))
    for error in (False,True):
        s=Slot(16,16)
        w,r,a=s.begin(k)
        s.submit(w)
        s.store(w,0,old[0])
        s.cancel(w)
        s.finish(a)
        s.finish(r)
        reject('busy',lambda:s.begin(q))
        reject('busy',lambda:s.retire(w))
        # A queued physical store cannot be recalled. Its target is still isolated.
        s.data[1]=old[2]
        assert s.pending=={w} and s.state=='quarantine'
        reject('busy',lambda:s.begin(q))
        assert s.finish(w,error)=='error'
        s.retire(w)
        t=published(s,q,out=new)
        assert s.data[1]==new[2]
        s.finish(t[2])
        before=snapshot()
        for expired in (r,a,w,replace(t[1]),replace(t[1],role='late')):
            reject('ticket',lambda:s.finish(expired,True))
            assert snapshot()==before
        reject('ticket',lambda:s.cancel(w))
        reject('write',lambda:s.store(w,0,old[0]))
        reject('write',lambda:s.store(t[0],0,old[0]))
        reject('reader',lambda:s.read(r,0,True))
        assert snapshot()==before and s.consume(t[1],0,new[0])==(0,0)
        s.finish(t[0])
        reject('busy',lambda:s.begin(Lease(1,3)))
        s.finish(t[1])
        s.retire(t[0])
    print('PASS abort + same-frame retry, visibility, late store quarantined through Completed/Error, duplicate F1 P3/audit/cancel cannot change F2')
    s=Slot(16,16)
    f1=published(s)
    complete(s,f1)
    f2=published(s,q,out=new)
    s.finish(f2[0])
    s.finish(f2[2])
    before=snapshot()
    reject('ticket',lambda:s.finish(f1[1]))
    reject('ticket',lambda:s.cancel(f1[0]))
    reject('busy',lambda:s.begin(Lease(1,3)))
    assert snapshot()==before and s.pending=={f2[1]}
    assert s.consume(f2[1],0,new[0])==(0,0)
    s.finish(f2[1])
    s.retire(f2[0])
    print('PASS normal F1 retirement, F2 P3 sole remaining owner survives duplicate same-name callback')
    Chain=run_path(str(Path(__file__).with_name('badframes.py')))['Chain']
    for m in (1,2,3):
        chain=Chain(m)
        slots=[Slot(16,16,chain=chain) for _ in range(m)]
        tickets=[published(slot,Lease(1,i+1)) for i,slot in enumerate(slots)]
        assert chain.inflight==m
        if m==3:
            assert chain.submit().route=='hold'
        else:
            assert chain.submit(available=False).route=='A' and chain.inflight==m+1
        for i in reversed(range(m)):
            slot=slots[i]
            w,r,a=tickets[i]
            slot.finish(a)
            slot.finish(r)
            result=slot.finish(w,error=(i==min(1,m-1)))
            if i==min(1,m-1):
                assert result=='discard_fallback_A'
            if i:
                reject('ordered',lambda:slot.retire(w))
                reject('busy',lambda:slot.begin(q))
        assert not chain.jobs and chain.a_pending
        for slot,t in zip(slots,tickets):
            slot.retire(t[0])
        if m<3:
            assert chain.finish_a(1)=='complete'
        assert chain.inflight==0 and chain.submit().route=='A'
    print('PASS joined Chain M=1/2/3 incl A, reverse callbacks, error 2 before 1, no slot reuse before ordered retirement')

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
        extra=16*(256*N-P)+48*N+calcsize(BATCH)
        print(w,h,'padding B',16*(256*N-P),'header B',48*N,'batch B',calcsize(BATCH),'delta B/slot',extra,
              'full header reads+writes GB/s @45 R=P/4',round((48*N+12*P)*45/1e9,4))

if __name__=='__main__':
    cases()
