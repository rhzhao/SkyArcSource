"""Synthetic binary32 scalar probe. No texture, shader compilation or GPU."""
import struct, math
def f(x): return struct.unpack("f",struct.pack("f",x))[0]
def around(x):
    i=struct.unpack("I",struct.pack("f",x))[0]
    return [struct.unpack("f",struct.pack("I",i+j))[0] for j in (-1,0,1)]
def smooth(a,b,x):
    a,b,x=map(f,(a,b,x))
    t=min(1.,max(0.,f(f(x-a)/f(b-a))))
    return f(f(t*t)*f(3.-f(2.*t)))
def near(fp): return f(1.-smooth(.18,1.35,fp))
def track_mask(x,fp,n):
    aa=max(f(.012),f(fp*f(.48)))
    d=abs(f(f(x-f(3.61))+f(n*f(.59))))
    rubber=f(1.-smooth(.18,f(f(.5)+aa),d))
    line=f(1.-smooth(.018,f(f(.034)+aa),abs(f(d-f(.43)))))
    return f(rubber+f(f(.74)*line))
def gate(x,fp):
    return near(fp)!=0. and (fp>f(1.35) or (x>1.5 and x<5.))
xs=[f(0),f(3.61),f(3.7),f(46.999)]+sum([around(s) for s in (1.5,5.,1.872,4.758,4.5)],[])
fps=[f(.01),f(.5),f(1.2),f(2.),f(8.)]+sum([around(s) for s in (.092,1.35,1.8,2.)],[])
count=skipped=0
for x in xs:
    for fp in fps:
        for i in range(17):
            count+=1
            n=f(i/16)
            v=f(near(fp)*track_mask(x,fp,n))
            if not gate(x,fp):
                skipped+=1
                assert v==0., (x,fp,n,v)
print("track total, gated, false skips",count,skipped,0)
x,fp,n=map(f,(4.5,1.2,0))
print("unsafe x>=4.5 counterexample, mask*near",f(track_mask(x,fp,n)*near(fp)))
print("wheels multiplier x=3.7 y=970 fp=2",f(1.-f(.3)))
for fp in map(f,(1.8,1.9,2.)):
    print("road fp, near, grain input weight",fp,f(1.-smooth(.4,1.8,fp)),f(1.-smooth(.6,2.,fp)))
