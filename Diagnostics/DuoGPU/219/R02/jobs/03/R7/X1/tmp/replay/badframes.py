"""Scalar, synthetic inputs only. No framework calls, threads or system clock."""
from dataclasses import dataclass
from math import floor, isfinite
from struct import pack, unpack

def f32(v):
    return unpack('<f',pack('<f',v))[0]

def compatible(taps,identity,z,near,slope,sky):
    """Depth32 point samples in the previous projection. Slope is a trusted
    predicted footprint bound in metres, never derived from the measured jump."""
    if any(t is None or t[0]!=identity or not isfinite(t[1]) for t in taps):
        return False
    if sky:
        return all(t[1]==0 for t in taps)
    if not (isfinite(near) and near>0 and 0<z<=1 and isfinite(slope) and slope>=0):
        return False
    if any(not 0<t[1]<=1 for t in taps):
        return False
    pred=near/z
    if not isfinite(pred) or slope>.02*pred:
        return False
    tol=max(.002,.001*pred)+slope
    ds=[near/t[1] for t in taps]
    return min(ds)>=pred-tol and all(isfinite(d) and abs(d-pred)<=tol for d in ds)

def motion(n,p,sky=False,occluded=False,layer=1.,cirrus=0.,dim=(1024,1024),
           j_prev=(0.,0.),j_now=(0.,0.),history=None,identity=1,near=.15,slope=0.):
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
    v=tuple(map(f32,v))
    half=unpack('<ee',pack('<ee',*v))
    if not all(map(isfinite,half)):
        return (0.,0.),1.
    occluded |= any(abs(a-b)>.25 for a,b in zip(v,half))
    sample=tuple(x-j for x,j in zip(b,j_prev))
    outside=not all(0<=x<limit for x,limit in zip(sample,dim))
    actual=tuple(x+mv-j for x,mv,j in zip(a,half,j_prev))
    raster=tuple(x-jn+mv-jp for x,jn,mv,jp in zip(a,j_now,half,j_prev))
    outside |= any(not all(0<=x<limit for x,limit in zip(pos,dim)) for pos in (actual,raster))
    if history is not None and not outside and not occluded:
        # Reject before any lookup if the actual half vector moves the stencil.
        def footprint(pos):
            return tuple(floor(v-.5) for v in pos)
        if not footprint(sample)==footprint(actual)==footprint(raster):
            return half,1.
        x,y=footprint(actual)
        if not (0<=x<dim[0]-1 and 0<=y<dim[1]-1):
            return half,1.
        taps=[history.get((i,j)) if 0<=i<dim[0] and 0<=j<dim[1] else None
              for i in (x,x+1) for j in (y,y+1)]
        z=p[2]/p[3]
        occluded |= not compatible(taps,identity,z,near,slope,sky)
    return half,max(float(outside or occluded),1.-layer,cirrus)

def masks(layers):
    pair=(0.,0.)
    for kind,a,energy,depth_pass,discard in layers:
        if not depth_pass or discard:
            continue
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
    drift: tuple=(0.,0.)
    tick: int=0
    winds: tuple=()  # one (wx,wz) per tick since the last T submission
    declared_gap: bool=False

def integrate(drift,winds):
    x,z=drift
    for wx,wz in winds:
        x=f32(f32(x)+f32(f32(wx)/120))
        z=f32(f32(z)+f32(f32(wz)/120))
    return x,z

def clock(prev,cur,dt_max=.1):
    if (cur.domain not in ('FrozenMap','FlightSim','FixedReplay30Hz','RealtimeNora')
        or type(cur.tick) is not int or cur.tick<0 or len(cur.drift)!=2
        or any(len(w)!=2 for w in cur.winds)
        or not all(isfinite(v) and abs(v)<=3.40282346e38
                   for v in (cur.eye_w,*cur.drift,*(c for w in cur.winds for c in w)))):
        return 'reject_reset'
    if prev is None or prev.domain!=cur.domain:
        return 'reset'
    dt=cur.eye_w-prev.eye_w
    ticks=cur.tick-prev.tick
    if not dt and not ticks and cur.drift==prev.drift and not cur.winds:
        return 'pause'
    if (dt<=0 or dt>dt_max or cur.domain=='FrozenMap' or ticks<=0 or
        (ticks!=1 and not cur.declared_gap) or len(cur.winds)!=ticks):
        return 'reset'
    try:
        expected=integrate(prev.drift,cur.winds)
    except OverflowError:
        return 'reject_reset'
    if tuple(map(f32,cur.drift))!=expected:
        return 'reset'
    return 'advance'

@dataclass(frozen=True)
class Decision:
    route: str
    reason: str
    snapshot: object
    reset: bool=False
    fallback: str=''

def original_a(snapshot,reason,ready):
    # Separate path, with no access to a T Surface. No simulated present.
    return Decision('A' if ready else 'hold',reason,snapshot,fallback='A')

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
        self.history_epoch=0

class Chain:
    def __init__(self,m,native=False,overlap_approved=False):
        assert m in (1,2,3)
        self.m=m
        self.native=native
        self.overlap=overlap_approved and not native
        self.gen=self.serial=self.attempt=self.a_frames=0
        self.retired={}
        self.jobs={}
        self.done={}
        self.quarantine=set()
        self.a_pending=False
        self.a_jobs={}  # independent A serial -> immutable pinned scene
        self.a_intents=0
        self.fresh()

    def fresh(self):
        assert not self.retired or (self.overlap and len(self.retired)==1)
        self.gen+=1
        self.s=Surface(self.gen,self.m)
        self.reset_pending=True

    def release(self,old):
        assert not old.live and not any(old.ring)
        self.retired.pop(old.gen,None)
        self.quarantine={q for q in self.quarantine if q[0]!=old.gen}

    def retire(self,poison=False):
        old=self.s
        if old is None:
            return
        old.poison=poison
        old.pending_waits.clear()
        if old.live:
            self.retired[old.gen]=old
        else:
            self.release(old)
        self.s=None
        self.reset_pending=True
        if not self.retired or (self.overlap and len(self.retired)<2):
            self.fresh()

    @property
    def inflight(self):
        total=len(self.jobs)+len(self.a_jobs)
        assert total<=3
        return total

    def finish_a(self,serial,error=False):
        if serial not in self.a_jobs:
            return 'stale'
        del self.a_jobs[serial]
        if error:
            self.a_pending=self.reset_pending=True
            return 'a_error'
        return 'complete'

    def submit(self,stamp=Stamp('FlightSim',0.),valid=True,drawable=True,
               encoded_abort=False,content_reset=False,snapshot=1,a_ready=True,
               available=True,a_commit=True):
        s=self.s
        def fallback(reason):
            self.reset_pending=True
            self.a_intents+=1
            self.a_pending=True
            ready=(valid and snapshot is not None and drawable and a_ready
                   and self.inflight<3 and reason!='invalid_clock')
            d=original_a(snapshot,reason,ready and a_commit)
            if d.route=='A':  # commit acknowledgement, not a route suggestion
                self.a_frames+=1
                self.a_jobs[self.a_frames]=snapshot
                self.a_pending=False
                assert self.inflight<=3
            return d
        if snapshot is None:
            return fallback('missing_snapshot')
        if not valid:
            self.retire(poison=True)
            return fallback('lease')
        how=clock(s.prev if s else None,stamp)
        if how=='reject_reset':
            return fallback('invalid_clock')
        if self.a_pending:
            return fallback('recover')
        if not available:
            return fallback('unsupported')
        if s is None or self.inflight>=3:
            return fallback('drain_or_busy')
        n=self.serial+1
        i=(n-1)%self.m
        if s.pool[i] is not None:
            s.pending_waits[i]=s.pool[i]
            return fallback('slot_busy')
        if s.ring[n%4]:
            return fallback('history_busy')
        if not drawable:
            return fallback('cancel')
        self.attempt+=1
        if encoded_abort:
            self.quarantine.add((s.gen,i,n%4,self.attempt))
            self.retire(poison=True)
            return fallback('abort')
        reset=self.reset_pending or content_reset or how=='reset'
        prev=None if reset else s.head%4
        if reset:
            s.history_epoch+=1
        s.live[n]=(prev,n%4,i)
        for k in (prev,n%4):
            if k is not None:
                s.ring[k].add(n)
        s.pool[i]=n
        self.jobs[n]=s
        s.head=self.serial=n
        s.phase=1 if reset else s.phase+1
        s.prev=stamp
        self.reset_pending=False
        return Decision('T','commit',snapshot,reset)

    def finish(self,n,error=False):
        if n not in self.jobs or n in self.done:
            return 'stale'
        s=self.jobs[n]
        current_error=error and s is self.s
        self.done[n]=error
        if error:
            if s is self.s:
                self.a_pending=True
                self.retire(poison=True)  # before ordered retirement
            else:
                s.poison=True  # old callback cannot poison a new instance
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
                self.release(old)
        if self.s is None and not self.retired:
            self.fresh()
        if current_error:
            return 'discard_fallback_A'
        if s.poison:
            return 'retired_discard'
        return 'defer' if n in self.jobs else 'complete'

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
    def plane(d):
        return (0.,0.,.15,d)
    def depths(ds):
        return {xy:(7,f32(.15/d)) for xy,d in zip(h,ds)}
    for d in (1500,2500):
        assert abs(.15/2000-.15/d)<1e-4
        assert motion(plane(2000),plane(2000),history=depths([2000]*3+[d]),identity=7)[1]==1
    panel=depths([.396,.399,.401,.404])
    assert motion(plane(.4),plane(.4),history=panel,identity=7,slope=.0041)[1]==0
    assert motion(plane(.4),plane(.4),history=panel,identity=7)[1]==1
    assert motion(plane(.4),plane(.4),history=panel,identity=7,slope=float('nan'))[1]==1
    for shift,reject in [(1024.25,0.),(1024.375,1.)]:
        assert motion((-1.,0.,.15,1.),(-1.+shift/2048,0.,.15,1.),dim=(4096,1024))[1]==reject
    print('PASS same ID 2000 vs 1500/2500 m rejected, 0.4 m sloped panel accepted, half 0.25/0.375 px')
    for k in ('headlights','plume','crest','obstruction','eddy','rotor','glass','windscreen','mist','spray'):
        assert masks([(k,.021 if k=='windscreen' else 0.,0.,True,False)])==(bytes(1),bytes(1))
    assert masks([('plume',0.,.5,True,False)])==(bytes([128]),)*2
    lamp=('headlights',1.,0.,True,False)
    assert masks([lamp,('sky',0.,1.,True,False)])==(bytes(1),bytes([255]))
    assert masks([lamp,('grove',0.,0.,True,False)])==(bytes(1),)*2
    for depth_pass,discard in ((False,False),(True,True)):
        assert masks([lamp,('grove',0.,0.,depth_pass,discard)])==(bytes([255]),)*2
    assert masks([('opaque',.25,.75,True,False),('headlights',1.,0.,False,False)])==(bytes([64]),bytes([191]))
    print('PASS zero contribution, additive plume, windscreen, sky, grove pass/fail/discard, transparent failed depth')
    f=Stamp('FlightSim',1.,(20.,-4.),120)
    wind=((12.,-6.),)
    step=Stamp(f.domain,1+1/120,integrate(f.drift,wind),121,wind)
    assert clock(f,step)=='advance' and clock(f,f)=='pause'
    assert motion(c,(.125,0.,.15,1.))[0]==(64.,0.)
    for drift in ((0.,0.),(step.drift[0],-4.),(20.,step.drift[1])):
        assert clock(f,Stamp(f.domain,step.eye_w,drift,121,wind))=='reset'
    assert clock(f,Stamp(f.domain,1.,step.drift,120))=='reset'
    winds=wind+((3.,2.),)
    for gap in (False,True):
        q=Stamp(f.domain,1+2/120,integrate(f.drift,winds),122,winds,gap)
        assert clock(f,q)==('advance' if gap else 'reset')
    for t in (.9,1.2):
        assert clock(f,Stamp(f.domain,t,step.drift,121,wind))=='reset'
    q=Stamp('FrozenMap',1.)
    assert clock(q,q)=='pause' and clock(q,Stamp('FrozenMap',1.001))=='reset'
    print('PASS 2D drift, exact f32 per-tick wind, axis jump, paused drift, gap declaration, reversal, long gap')
    s=Chain(3)
    old=s.s
    scaler=old.scaler
    assert s.submit(Stamp('FixedReplay30Hz',0.)).reset
    assert s.submit(Stamp('RealtimeNora',.01)).reset
    assert s.s is old and s.s.scaler is scaler and not old.poison and old.live[2][0] is None
    assert s.finish(1)=='complete' and s.finish(2)=='complete'
    assert s.submit(f).reset and not s.submit(step).reset
    assert s.submit(step,content_reset=True).reset and old.live[5][0] is None
    assert s.s is old and s.s.scaler is scaler and not old.poison
    for i in (3,4,5):
        assert s.finish(i)=='complete'
    for _ in range(4):
        r=s.submit(step,content_reset=True)
        assert r.route=='T' and r.reset and s.s is old and s.finish(s.serial)=='complete'
    assert s.submit(Stamp(f.domain,float('nan')),drawable=False).reason=='invalid_clock'
    assert s.submit(Stamp(f.domain,1.,(0.,float('inf')))).route=='hold'
    assert s.s is old and s.submit(f).route=='A' and s.submit(f).reset
    assert s.finish_a(1)=='complete'
    assert s.submit(step,drawable=False).reason=='cancel' and s.s.prev==f
    assert s.submit(step,available=False).route=='A' and s.s.prev==f
    assert s.submit(step).reset and s.s.live[s.serial][0] is None
    print('PASS content resets retain Surface/scaler and valid in-flight jobs, invalid clock before drawable, A gap reset')
    for m in (1,2,3):
        s=Chain(m)
        old=s.s
        for _ in range(m):
            assert s.submit().route=='T'
        assert s.submit().route==('A' if m<3 else 'hold')
        if m<3:
            assert old.pending_waits=={0:1}
        assert s.finish(1,True)=='discard_fallback_A'
        assert not old.pending_waits and old.signaled_val[0]==0
        for k in range(2,m+1):
            assert s.finish(k)=='retired_discard'
        assert s.submit().reason=='recover' and not s.a_pending
        assert not s.retired and s.s is not old and s.submit().reset
        for native,approved in ((False,False),(True,True)):
            s=Chain(m,native,approved)
            assert s.submit().route=='T'
            old=s.s
            s.retire()  # normal resize
            frozen=(s.serial,old.head,old.phase,old.prev,list(old.pool),repr(old.ring))
            for frame in range(3):
                snap=object()
                d=s.submit(snapshot=snap)
                assert s.s is None and d.route==d.fallback=='A' and d.snapshot is snap
                assert s.finish_a(s.a_frames)=='complete'
            assert s.a_frames==3 and frozen==(s.serial,old.head,old.phase,old.prev,old.pool,repr(old.ring))
            assert s.finish(1)=='complete' and s.submit().reset and s.s.live[2][0] is None
        s=Chain(m,overlap_approved=True)
        old=s.s
        assert s.submit().route=='T'
        s.retire()
        assert old.gen in s.retired and s.submit().route=='T'
        new=s.s
        assert old.pool is not new.pool and old.ring is not new.ring and old.scaler is not new.scaler
        assert s.finish(1,True)=='retired_discard' and not s.a_pending and s.s is new and not s.retired
        assert s.finish(2)=='complete' and not any(new.ring)
        assert s.submit(encoded_abort=True).route=='A' and not s.quarantine
        print('PASS M-%d: unsignaled error, default/native drain 3A+0T then reset, approved overlap late error'%m)
    s=Chain(3)
    assert s.submit().route=='T' and s.submit(encoded_abort=True).route=='A'
    assert s.serial==1 and len(s.quarantine)==1 and s.s is None
    assert s.finish(1)=='retired_discard' and not s.quarantine
    assert s.submit(valid=False)==Decision('hold','lease',1,False,'A')
    assert s.submit(a_ready=False,available=False).route=='hold'
    assert s.submit().route=='A' and s.submit().reset and s.finish(2)=='complete'
    assert s.finish_a(1)==s.finish_a(2)=='complete'
    for _ in range(3):
        assert s.submit().route=='T'
    old=s.s
    assert all(old.ring)
    assert s.finish(4,True)=='discard_fallback_A' and old.poison and s.s is None
    assert s.finish(3)=='retired_discard' and s.submit().route=='A'
    assert s.finish(5)=='retired_discard' and s.finish(4,True)=='stale'
    assert s.submit().reset and s.submit().route=='T'
    assert s.finish(7)=='defer' and s.finish(6)=='complete' and not s.jobs
    s=Chain(3,overlap_approved=True)
    assert s.submit().route=='T'
    s.retire()
    assert s.submit().route=='T'
    s.retire()
    assert s.s is None and len(s.retired)==2 and s.submit().route=='A'
    assert s.finish(1)=='complete' and s.finish(2)=='complete' and s.submit().reset
    s=Chain(3)
    for _ in range(3):
        assert s.submit().route=='T'
    assert s.finish(2,True)=='discard_fallback_A' and s.s is None
    assert s.finish(1)=='retired_discard' and s.submit().route=='A'
    assert s.finish(3)=='retired_discard' and s.submit().reset
    print('PASS two retired generations, early frame-2 error before frame 1')
    print('PASS quarantine release after final reader, stale lease hold, ordered retirement, error isolates descendants')

def recovery_cases():
    c=Chain(2)
    assert c.submit().route==c.submit().route=='T'
    def state():
        s=c.s
        return (s,s.gen,s.scaler,s.head,s.phase,s.prev,s.history_epoch,tuple(s.pool),
                tuple(map(frozenset,s.ring)),dict(s.live),c.serial,c.attempt)
    before=state()
    assert c.submit(snapshot=None)==Decision('hold','missing_snapshot',None,False,'A')
    assert c.a_pending and not c.a_frames and c.inflight==2 and state()==before
    assert not c.s.poison and not c.retired and c.reset_pending
    assert c.finish(1)==c.finish(2)=='complete' and c.s is before[0]
    assert c.submit().route=='A' and c.finish_a(1)=='complete'
    assert c.submit().reset and c.s is before[0] and c.finish(3)=='complete'
    print('PASS missing snapshot holds both healthy submissions, unchanged Surface/scaler/history, A then reset')

    c=Chain(1)
    assert c.submit().route=='T' and c.a_frames==0
    assert c.finish(1,True)=='discard_fallback_A' and c.a_pending and c.s.gen==2
    for kw in (dict(drawable=False),dict(a_ready=False),dict(snapshot=None),dict(a_commit=False)):
        assert c.submit(**kw).route=='hold' and c.a_pending and c.a_frames==c.inflight==0
    snap=object()
    assert c.submit(snapshot=snap).route=='A' and c.a_jobs[1] is snap
    assert not c.a_pending and c.a_intents==5 and c.a_frames==1 and c.serial==1
    assert c.s.prev is None and not any(c.s.ring) and not any(c.s.pool)
    assert c.submit().reset and c.s.live[2][0] is None
    assert c.finish_a(1)=='complete' and c.finish_a(1)=='stale'
    assert c.finish(2)=='complete' and c.inflight==0
    print('PASS current error survives fresh + four holds, 5 A intents / 1 commit, snapshot pinned, zero history')
    c=Chain(3)
    for _ in range(3):
        assert c.submit().route=='T'
    assert c.inflight==3 and c.submit().route=='hold' and c.a_frames==0
    assert c.finish(1)=='complete' and c.submit().route=='A'
    assert c.inflight==3 and c.submit().route=='hold'
    assert c.finish(2)=='complete' and c.submit().route=='A'
    assert c.inflight==3 and c.finish_a(1)=='complete'
    assert c.submit().reset and c.inflight==3
    assert c.finish_a(2)=='complete' and c.finish(3)=='complete' and c.finish(4)=='complete'
    assert c.inflight==0
    c=Chain(3,overlap_approved=True)
    assert c.submit().route=='T'
    c.retire()
    assert c.submit().route=='T'
    assert c.finish(1,True)=='retired_discard' and not c.a_pending
    d=c.submit()
    assert d.route=='T' and not d.reset and c.s.live[3][0]==2 and not c.a_frames
    print('PASS mixed A/T cap 3 incl retired, one freed credit, late old error leaves new chain intact')

def footprint_cases():
    size=(2048,2048)
    def clip(u):
        return (u[0]/1024-1,1-u[1]/1024,.15,1.)
    for axis in (0,1):
        for sign in (1,-1):
            a=[800.5,800.5]
            a[axis]=100.5 if sign==1 else 1900.5
            b=a[:]
            b[axis]+=sign*1023.875
            j=[0.,0.]
            j[axis]=-sign*.0625
            raw=b[axis]-j[axis]
            final=a[axis]+sign*1024-j[axis]
            assert abs(raw-final)==.125 and floor(raw-.5)!=floor(final-.5)
            if axis==0 and sign==1:
                assert (raw,final)==(1124.4375,1124.5625)
            other=800
            for obstruction in ((2,.15),(1,.25),(1,.15)):
                hx=floor(raw-.5)
                cells={(i,k) if axis==0 else (k,i):(1,.15)
                       for i in (hx,hx+1) for k in (other,other+1)}
                alien=hx+2 if sign==1 else hx-1
                cells[(alien,other) if axis==0 else (other,alien)]=obstruction
                mv,r=motion(clip(a),clip(b),dim=size,j_prev=j,history=cells)
                assert mv[axis]==sign*1024 and r==1
    h={(u,v):(1,.15) for u in (799,800,801) for v in (799,800,801)}
    c=clip((800.5,800.5))
    assert motion(c,c,dim=size,j_now=(.125,-.125),j_prev=(-.25,.25),history=h)==((0.,0.),0.)
    class NoReads:
        def get(self,key):
            raise AssertionError(('history read before jitter guard',key))
    for axis in (0,1):
        for v,jitter in ((800.25,-.25),(800.5,.25)):
            a=[800.5,800.5]
            a[axis]=v
            j=[0.,0.]
            j[axis]=jitter
            c=clip(a)
            assert floor(v-.5)!=floor(v-jitter-.5)
            assert motion(c,c,dim=size,history=h)==((0.,0.),0.)
            assert motion(c,c,dim=size,j_now=j,history=NoReads())==((0.,0.),1.)
    print('PASS four static jNow crossings x/y, zero motion, no history fetch, same-stencil jitter accepted')
    # Same cell, same depth, sub-quarter-pixel rounding is permitted.
    stable={(i,j):(1,.15) for i in (1124,1125) for j in (800,801)}
    near=clip((100.75,800.5))
    far=clip((1124.625,800.5))
    assert motion(near,far,dim=size,history=stable)==((1024.,0.),0.)
    # Raw stencil ends at the last valid column, rounded stencil spills out.
    border={(i,j):(1,.15) for i in (2046,2047) for j in (800,801)}
    assert motion(clip((1023.5,800.5)),clip((2047.375,800.5)),
                  dim=size,j_prev=(-.0625,0.),history=border)[1]==1
    edge=clip((2047.5,800.5))
    assert motion(edge,edge,dim=size,history=h)[1]==1
    print('PASS half footprints +/- x/y: 12 crossings incl 1124.4375 to 1124.5625, foreign ID, closer same ID, edge, static jitter')

if __name__=='__main__':
    cases()
    recovery_cases()
    footprint_cases()
