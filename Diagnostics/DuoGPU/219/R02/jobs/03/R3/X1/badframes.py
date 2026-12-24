"""Standalone scalar safety cases. No device, threading, scheduling or clocks."""
from math import isfinite
from struct import pack, unpack

def motion(n,p,sky=False,occluded=False,layer=1.,cirrus=0.,dim=(1024,1024)):
    def valid(c):
        return (all(map(isfinite,c)) and c[3]>1e-6 and
                (sky or 0 <= c[2] <= c[3]))
    if not valid(n) or not valid(p):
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
    outside=not all(0<=x<limit for x,limit in zip(b,dim))
    return half,max(float(outside or occluded),1.-layer,cirrus)

class Chain:
    """Single view. Monotonic serial, 3 live jobs, 4 versioned history slots."""
    def __init__(self,m):
        self.m=m
        self.frames={}
        self.pool=[None]*m
        self.head=0
        self.gen=1
        self.serial=0
        self.phase=0
        self.retired=set()
        self.reset=True

    def submit(self,valid=True,drawable=True,encoded_abort=False):
        if not valid:
            return 'reject'
        if not drawable:
            return 'cancel'
        n=self.serial+1
        i=(n-1)%self.m
        if len(self.frames)>=3 or self.pool[i] is not None:
            return 'wait'
        if any(n%4 in rec[:2] for rec in self.frames.values()):
            return 'wait'
        if encoded_abort:
            self.invalidate()
            return 'abort'
        prev=None if self.reset else self.head%4
        self.frames[n]=(prev,n%4,self.gen,i)
        self.pool[i]=n
        self.head=self.serial=n
        self.phase+=1
        self.reset=False
        return 'commit'

    def consumed(self,n):
        # Completion of the last scratch read, not retirement of scene/metadata.
        i=self.frames[n][3]
        assert self.pool[i]==n
        self.pool[i]=None

    def invalidate(self):
        if any(rec[2]==self.gen for rec in self.frames.values()):
            self.retired.add(self.gen)
        self.gen+=1
        self.head=self.phase=0
        self.reset=True

    def finish(self,n,error=False):
        if n != min(self.frames):
            return 'defer'  # caller buffers and redelivers in submission order
        _,_,g,i=self.frames[n]
        if self.pool[i]==n:
            self.consumed(n)
        del self.frames[n]
        if error and g==self.gen:
            self.invalidate()
        if not any(rec[2]==g for rec in self.frames.values()):
            self.retired.discard(g)
        return 'discard' if g!=self.gen or error else 'complete'

def mirror(encoded,proof,weight):
    if encoded:
        return 'sample',weight
    if weight>0 and not proof:
        return 'rebuild',0.
    return 'skip',0.

def cases():
    c=(0.,0.,.15,1.)
    for p in ((0.,0.,.15,.149),(0.,0.,-.01,1.),(0.,0.,0.,0.),
              (float('nan'),0.,.15,1.),(140.,0.,.15,1.)):
        assert motion(c,p)==((0.,0.),1.)
    assert motion(c,(.15,0.,.15,.15))[0]==(512.,0.)
    assert motion(c,(2.,0.,.15,1.))==((1024.,0.),1.)
    assert motion(c,(.5,0.,.15,1.),occluded=True)==((256.,0.),1.)
    assert motion(c,c,sky=True,layer=.75,cirrus=.5)[1]==.5
    assert motion(c,c,sky=True,layer=.1,cirrus=.2)[1]==.9
    assert motion(c,(65504/512,0.,.15,1.))[0][0]==65504.
    assert mirror(False,False,.9)==('rebuild',0.)
    assert mirror(False,True,.9)==('skip',0.)
    print('PASS reverse-Z, invalid w, near equality, NaN, half overflow, offscreen, disocclusion, cloud and mirror')
    for m in (1,2,3):
        s=Chain(m)
        assert s.submit()=='commit'
        s.finish(1)
        for n in (2,3,4):
            if n-1>m:
                assert s.submit()=='wait'
                s.consumed(n-m)
            assert s.submit()=='commit'
        # slots read/written by three queued jobs cover four distinct slots
        assert {x for rec in s.frames.values() for x in rec[:2]}==set(range(4))
        snapshot=repr(vars(s))
        assert s.submit(False,False)=='reject' and s.submit(drawable=False)=='cancel'
        assert s.submit()=='wait' and repr(vars(s))==snapshot
        assert s.finish(4)=='defer' and repr(vars(s))==snapshot
        assert s.finish(2,True)=='discard' and s.reset and s.retired=={1}
        assert s.finish(3)=='discard' and s.retired=={1}
        assert s.finish(4)=='discard' and not s.retired
        assert s.submit()=='commit' and s.frames[5][0] is None
        s.consumed(5)
        assert s.submit(encoded_abort=True)=='abort' and s.reset
        assert s.finish(5)=='discard' and not s.retired
        assert s.submit()=='commit'
        s.invalidate()  # size/anchor change
        assert s.retired and s.finish(6)=='discard' and not s.retired
        print('PASS M-%d: no overwrite, cancellation, stale, deferred completion, error descendants, late completion, abort, resize'%m)

if __name__=='__main__':
    cases()
