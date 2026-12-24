"""Scalar, synthetic inputs only. No framework calls, threads or system clock."""
from dataclasses import dataclass
from math import floor, isfinite
from struct import pack, unpack

def motion(n,p,sky=False,occluded=False,layer=1.,cirrus=0.,dim=(1024,1024),
           j_prev=(0.,0.),j_now=(0.,0.),history=None,identity=1,tolerance=0.):
    """n and p are unjittered clips. history maps integer texels to (id,reverseZ)."""
    def valid(c):
        return (all(map(isfinite,c)) and c[3]>1e-6 and
                (c[2]==0 if sky else 0<c[2]<=c[3]))
    if not valid(n) or not valid(p) or not all(map(isfinite,(*j_prev,*j_now))):
        return (0.,0.),1.
    def pix(c):
        x,y,z,w=c
        return ((x/w*.5+.5)*dim[0],(.5-y/w*.5)*dim[1])
    a,b=pix(n),pix(p)
    v=tuple(u-t for u,t in zip(b,a))
    if not all(isfinite(x) and abs(x)<=65504 for x in v):
        return (0.,0.),1.
    half=unpack('<ee',pack('<ee',*v))
    if not all(map(isfinite,half)):
        return (0.,0.),1.
    sample=tuple(x-j for x,j in zip(b,j_prev))
    outside=not all(0<=x<limit for x,limit in zip(sample,dim))
    if history is not None and not outside:
        x,y=(floor(t-.5) for t in sample)
        taps=[history.get((i,j)) if 0<=i<dim[0] and 0<=j<dim[1] else None
              for i in (x,x+1) for j in (y,y+1)]
        z=p[2]/p[3]
        occluded |= (any(t is None or t[0]!=identity or not isfinite(t[1])
                         or not (t[1]==0 if sky else 0<t[1]<=1)
                         or abs(z-t[1])>tolerance for t in taps)
                     or max(t[1] for t in taps)>z+tolerance)
    return half,max(float(outside or occluded),1.-layer,cirrus)

def masks(layers):
    pair=(0.,0.)
    for kind,a,energy in layers:
        if kind in ('opaque','grove','sky'):
            pair=(a,energy)  # overwrite both channels at depth-passing samples
            continue
        weight=energy if kind in ('plume','windscreen') else a
        w=max(0.,min(1.,weight))
        pair=tuple(max(v,w) for v in pair)
    rg=bytes(round(255*x) for x in pair)
    return rg[:1],rg[1:]  # two distinct single-channel outputs

@dataclass(frozen=True)
class Stamp:
    domain: str
    eye_w: float
    drift: float

def clock(prev,cur,dt_max=.1):
    if not all(map(isfinite,(cur.eye_w,cur.drift))):
        return 'reject_reset'
    if prev is None or prev.domain!=cur.domain:
        return 'reset'
    dt=cur.eye_w-prev.eye_w
    if dt<0 or dt>dt_max or (cur.domain=='FrozenMap' and prev!=cur):
        return 'reset'
    return 'pause' if prev==cur else 'advance'

class Surface:
    def __init__(self,gen,m):
        self.gen=gen
        self.pool=[None]*m
        self.ring=[set() for _ in range(4)]
        self.scaler=object()
        self.live={}
        self.signaled_val=[0]*m
        self.pending_waits={}  # CPU intents only. No encoded GPU waits.
        self.head=self.phase=0
        self.prev=None
        self.poison=False

class Chain:
    def __init__(self,m,native=False):
        self.m=m
        self.native=native
        self.gen=self.serial=self.attempt=0
        self.retired={}
        self.jobs={}
        self.done={}
        self.quarantine=[]
        self.fresh()

    def fresh(self):
        assert not self.native or not self.retired
        self.gen+=1
        self.s=Surface(self.gen,self.m)

    def invalidate(self):
        old=self.s
        if old is not None:
            old.poison=True
            old.pending_waits.clear()
            if old.live:
                self.retired[old.gen]=old
        self.s=None
        if not self.retired or (not self.native and len(self.retired)<2):
            self.fresh()

    def submit(self,stamp=Stamp('FlightSim',0.,0.),valid=True,drawable=True,
               encoded_abort=False):
        if not valid:
            return 'reject'
        s=self.s
        if s is None or len(self.jobs)>=3:
            return 'wait'
        n=self.serial+1
        i=(n-1)%self.m
        if s.pool[i] is not None:
            s.pending_waits[i]=s.pool[i]
            return 'wait'
        if s.ring[n%4]:
            return 'wait'
        if not drawable:
            return 'cancel'
        how=clock(s.prev,stamp)
        if how=='reject_reset':
            self.invalidate()
            return 'reject_reset'
        if how=='reset' and s.prev is not None:
            self.invalidate()
            return 'retry_reset'
        self.attempt+=1
        if encoded_abort:
            self.quarantine.append((s.gen,i,n%4,self.attempt))
            self.invalidate()
            return 'abort'
        prev=s.head%4 if s.head else None
        s.live[n]=(prev,n%4,i)
        for k in (prev,n%4):
            if k is not None:
                s.ring[k].add(n)
        s.pool[i]=n
        self.jobs[n]=s
        s.head=self.serial=n
        s.phase+=1
        s.prev=stamp
        return 'commit'

    def finish(self,n,error=False):
        if n not in self.jobs or n in self.done:
            return 'stale'
        s=self.jobs[n]
        self.done[n]=error
        if error and s is self.s:
            self.invalidate()  # before the ordered retirement gate
        while self.jobs and min(self.jobs) in self.done:
            k=min(self.jobs)
            failed=self.done.pop(k)
            old=self.jobs.pop(k)
            prev,cur,i=old.live.pop(k)
            for j in (prev,cur):
                if j is not None:
                    old.ring[j].remove(k)
            assert old.pool[i]==k
            if not failed:
                old.signaled_val[i]=k
            old.pending_waits.pop(i,None)
            old.pool[i]=None
            if not old.live:
                self.retired.pop(old.gen,None)
        if self.s is None and not self.retired:
            self.fresh()
        return 'discard' if s.poison else ('defer' if n in self.jobs else 'complete')

def mirror(encoded,proof,weight,terrain=1,relief=1,cover=1):
    if encoded:
        return 'sample',weight
    if weight>0 and not (proof and terrain==relief==cover):
        return 'rebuild',0.
    return 'skip',0.

def cases():
    c=(0.,0.,.15,1.)
    for p in ((0.,0.,.15,.149),(0.,0.,-.01,1.),(0.,0.,0.,0.),(0.,0.,0.,1.),
              (float('nan'),0.,.15,1.),(140.,0.,.15,1.)):
        assert motion(c,p)==motion(p,c)==((0.,0.),1.)
    assert motion(c,(.15,0.,.15,.15))[0]==(512.,0.)
    assert motion(c,(2.,0.,.15,1.))==((1024.,0.),1.)
    assert motion(c,(.5,0.,.15,1.),occluded=True)==((256.,0.),1.)
    sky=(0.,0.,0.,1.)
    assert motion(sky,(.25,0.,0.,1.),sky=True,layer=.75,cirrus=.5)==((128.,0.),.5)
    assert motion(c,(65504/512,0.,.15,1.))[0][0]==65504.
    p=(.1/512-1,1-10/512,.15,1.)
    assert motion(c,p,j_prev=(.25,0.))[1]==1 and motion(c,p)[1]==0
    assert motion(c,c,j_prev=(.25,0.),j_now=(-.25,.25))==((0.,0.),0.)
    h={(i,j):(1,.15) for i in (511,512) for j in (511,512)}
    assert motion(c,c,history=h)[1]==0
    for t in ((1,.25),(1,0.),(2,.15),None):
        h[511,511]=t
        assert motion(c,c,history=h)[1]==1
    assert mirror(False,False,.9)==mirror(False,True,.9,terrain=2)==('rebuild',0.)
    assert mirror(False,True,.9)==('skip',0.)
    print('PASS finite reverse-Z, sky rotation, jittered edge, half, 4 point taps, occlusion, terrain invalidation')
    for k in ('headlights','plume','crest','obstruction','eddy','rotor','glass','windscreen','mist','spray'):
        assert masks([(k,.021 if k=='windscreen' else 0.,0.)])==(bytes(1),bytes(1))
    assert masks([('plume',0.,.5)])==(bytes([128]),)*2
    assert masks([('headlights',1.,0.),('sky',0.,1.)])==(bytes(1),bytes([255]))
    assert masks([('headlights',1.,0.),('grove',0.,0.)])==(bytes(1),)*2
    print('PASS zero coverage, additive plume, windscreen base, night overwrite, separate mask bytes')
    s=Chain(3)
    assert s.submit(valid=False)=='reject' and s.serial==s.s.phase==0
    assert s.submit()=='commit' and s.submit()=='commit'
    assert s.finish(2)=='defer' and s.finish(1)=='complete' and not s.jobs
    s=Chain(3)
    assert s.submit(Stamp('FixedReplay30Hz',0.,0.))=='commit'
    assert s.submit(Stamp('RealtimeNora',.01,0.))=='retry_reset'
    assert s.submit(Stamp('RealtimeNora',.01,0.))=='commit' and s.s.live[2][0] is None
    assert s.finish(1)=='discard' and s.finish(2)=='complete'
    f=Stamp('FlightSim',1.,.1)
    for t in (.9,1.2):
        assert clock(f,Stamp(f.domain,t,.1))=='reset'
    for d in ('FixedReplay30Hz','RealtimeNora','FrozenMap'):
        q=Stamp(d,1.,.1)
        assert clock(f,q)=='reset' and clock(q,q)=='pause'
    assert clock(q,Stamp('FrozenMap',1.001,.1))=='reset'
    assert clock(f,f)=='pause' and motion(c,(.125,0.,.15,1.))[0]==(64.,0.)
    s=Chain(3)
    assert s.submit(f)=='commit'
    assert s.submit(Stamp(f.domain,1.04,.2),drawable=False)=='cancel' and s.s.prev==f
    assert s.submit(Stamp(f.domain,1.08,.3))=='commit' and s.s.prev.drift==.3
    assert s.submit(Stamp(f.domain,float('nan'),.4))=='reject_reset' and s.s.prev is None
    print('PASS clock domains, pause with camera change, rollback, long gap, dropped tick, NaN')
    for m in (1,2,3):
        s=Chain(m)
        old=s.s
        for _ in range(m):
            assert s.submit()=='commit'
        assert s.submit()=='wait'
        if m<3:
            assert old.pending_waits=={0:1}
        assert s.finish(1,True)=='discard' and not old.pending_waits and old.signaled_val[0]==0
        assert s.s is not old and s.s.prev is None
        for k in range(2,m+1):
            assert s.finish(k)=='discard'
        assert not s.retired
        old=s.s
        assert s.submit()=='commit'
        s.invalidate()
        assert old.gen in s.retired and s.submit()=='commit'
        new=s.s
        assert old.pool is not new.pool and old.ring is not new.ring and old.scaler is not new.scaler
        assert s.finish(m+1,True)=='discard' and s.s is new and not s.retired
        assert s.finish(m+2)=='complete' and not any(new.ring)
        assert s.submit(encoded_abort=True)=='abort' and s.serial==m+2 and s.quarantine
        assert s.s is not new and s.submit()=='commit'
        s=Chain(m,native=True)
        assert s.submit()=='commit'
        s.invalidate()
        assert s.s is None and s.submit()=='wait'
        assert s.finish(1)=='discard' and s.submit()=='commit'
        print('PASS M-%d: unsignaled error, isolated pools, late error, quarantine, native drain'%m)
    s=Chain(3)
    assert s.submit()=='commit' and s.finish(1)=='complete'
    for _ in range(3):
        assert s.submit()=='commit'
    old=s.s
    assert all(old.ring)
    assert s.finish(3,True)=='discard' and old.poison and not s.s.head
    assert s.finish(2)=='discard' and s.submit()=='commit'
    assert s.s.live[5][0] is None and s.finish(4)=='discard' and not s.retired
    assert s.finish(3,True)=='stale' and s.finish(5)=='complete'
    s=Chain(3)
    for _ in range(3):
        assert s.submit()=='commit'
    assert s.finish(2,True)=='discard' and s.s.gen==2 and s.s.prev is None
    assert s.finish(1)=='discard' and s.submit()=='commit' and s.s.live[4][0] is None
    assert s.finish(3)=='discard' and s.finish(4)=='complete'
    print('PASS 4 live history slots, out-of-order 2-error before 1, poisoned descendants, duplicate callback')

if __name__=='__main__':
    cases()
