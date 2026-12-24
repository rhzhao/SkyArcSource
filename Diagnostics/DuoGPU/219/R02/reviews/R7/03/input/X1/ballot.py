"""J03-R3-02, CPU only. Full 32-lane bijection including masked and tail lanes."""
from pathlib import Path
from random import Random
from runpy import run_path

FULL=(1<<32)-1

def popcount(x):
    return bin(x).count('1')

def select(mask,k):
    assert 0<=k<popcount(mask)
    pos=0
    for step in (16,8,4,2,1):
        low=mask & ((1<<step)-1)
        c=popcount(low)
        if k>=c:
            k-=c
            mask>>=step
            pos+=step
        else:
            mask=low
    assert k==0 and mask==1
    return pos

def mapping(dirs,mode,fast=False):
    """Only admitted groups enter. Padding lanes have no ray or output."""
    assert len(dirs)==32 and mode in ('identity','U','C')
    keys=[None if d is None else int(d[0]<0)+2*int(d[1]<0)+4*int(d[2]<0) for d in dirs]
    live=sum(1<<i for i,k in enumerate(keys) if k is not None)
    idle=FULL^live
    bins=[sum(1<<i for i,k in enumerate(keys) if k==g) for g in range(8)] if mode=='C' else [live]
    count=popcount(live)
    if mode=='identity' or (fast and (not live or FULL in bins)):
        return list(range(32)),list(range(32)),live
    off=[0]
    for mask in bins:
        off.append(off[-1]+popcount(mask))
    assert off[-1]==count
    src=[]
    inv=[]
    for i,k in enumerate(keys):
        if i<count:
            g=sum(i>=o for o in off[1:-1])
            src.append(select(bins[g],i-off[g]))
        else:
            src.append(select(idle,i-count))
        below=(1<<i)-1
        if k is None:
            inv.append(count+popcount((idle & below)))
        else:
            g=k if mode=='C' else 0
            inv.append(off[g]+popcount((bins[g]&below)))
    return src,inv,(1<<count)-1

def check(dirs,mode,ref,fast=False):
    src,inv,mask=mapping(dirs,mode,fast)
    assert sorted(src)==sorted(inv)==list(range(32))
    assert all(src[inv[i]]==inv[src[i]]==i for i in range(32))
    def key(i):
        d=dirs[i]
        if mode=='identity': return 0
        if d is None: return 9
        if mode=='U': return 0
        return sum(2**j for j,v in enumerate(d) if v<0.)
    assert src==sorted(range(32),key=key)
    order=[src[i] for i in range(32) if mask>>i&1]
    assert order==ref[1]
    answers=[None]*32
    writes=set()
    for dest,i in enumerate(src):
        assert bool(mask>>dest&1)==(dirs[i] is not None)
        if mask>>dest&1:
            assert i not in writes
            writes.add(i)
            answers[dest]=(0x80000000+i,0xffffffff if i%3==0 else 31-i)
    assert [answers[j] for j in inv]==ref[2]
    return order

def cases():
    run=run_path(str(Path(__file__).with_name('model.py')))['run']
    rng=Random(218)
    d=[None]*32
    for i,v in [(1,(-1.,0.,0.)),(4,(0.,0.,1.)),(8,(-1.,0.,0.)),
                (17,(1.,-1.,0.)),(31,(-0.,0.,1.))]:
        d[i]=v
    assert check(d,'C',run(d,'C'))==[4,31,1,8,17]
    # A live lane at 31 collides with src[31]=31 if the naive tail is used.
    tail=[None]*31+[(1.,0.,0.)]
    assert mapping(tail,'C')[0]==[31]+list(range(31))
    for n in range(33):
        for trial in range(32):
            d=[None]*32
            for i in rng.sample(range(32),n):
                d[i]=(1.,1.,1.) if not trial else tuple(rng.choice((-1.,1.)) for _ in range(3))
            for mode in ('identity','U','C'):
                ref=run(d,mode,cap=n)
                check(d,mode,ref)
                if mode=='C': check(d,mode,ref,True)
    print('PASS ballot: 1056 x (identity, U, C, C_fast) vs Bitonic + stable sort, full inverse, sparse lane 31')
    for length in (0,1,3,17,31,32,33,47,63,65,127,255,256,257):
        out=[]
        for base in range(0,length,32):
            n=min(32,length-base)
            d=[((-1.)**i,1.,(-1.)**(i//2)) for i in range(n)]+[None]*(32-n)
            ids=check(d,'C',run(d,'C'),True)
            out.extend(base+i for i in ids)
        assert sorted(out)==list(range(length))
    print('PASS 14 stream lengths, empty, odd tail and multi-group offsets. No GPU or shader evidence.')

if __name__=='__main__':
    cases()
