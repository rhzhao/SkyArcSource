"""Small FP32 interval and pyramid structural checks, no GPU, timings or assets."""
from struct import Struct
from math import floor
from random import Random
F=Struct("=f")
def f(x):return F.unpack(F.pack(x))[0]
rg=Random(21711)
def number(a,b):return f(rg.uniform(a,b))
sx,sy=f(f(2.004)/64),f(f(2.004)/48)
def x(i):return f(f(-1.002)+f(i*sx))
def sample(u,v,d,dx,dy):
    return [f(f(d[k]+f(dx[k]*u))+f(dy[k]*v)) for k in range(3)]
assert f(x(7)+sx)>x(8)
print("edge undershoot if x(8) replaces x(7)+sx",x(8),f(x(7)+sx))
points,levels=0,0
for j in range(48):
    for i in range(0,64,8):
        start,end=x(i),f(x(i+7)+sx)
        y=f(f(-1.002)+f(j*sy))
        d=[number(-1,1),number(-2,-1.1),number(-1,1)]
        dx,dy=([number(-.5,.5) for _ in range(3)] for _ in (0,1))
        height=number(40,1800)
        for v in (y,f(y+sy)):
            a,b=[sample(u,v,d,dx,dy) for u in (start,end)]
            scales=[f(height/-z[1]) for z in (a,b)]
            hull={k:[f(z[k]*s) for z in (a,b) for s in scales] for k in (0,2)}
            for k in range(i,i+8):
                for u in (x(k),f(x(k)+sx)):
                    assert start<=u<=end
                    vec=sample(u,v,d,dx,dy)
                    ratio=f(height/-vec[1])
                    for axis in (0,2):
                        q=f(vec[axis]*ratio)
                        assert min(hull[axis])<=q<=max(hull[axis])
                    points+=1

def chosen(a,b):
    lvl=0
    while max(y-x for x,y in zip(a,b))>3:
        a,b=tuple(x//2 for x in a),tuple(x//2 for x in b)
        lvl+=1
    return lvl,a,b
for _ in range(2048):
    a=tuple(rg.randrange(768) for _ in range(2))
    b=tuple(rg.randrange(x,768) for x in a)
    c=tuple(rg.randrange(x,y+1) for x,y in zip(a,b))
    d=tuple(rg.randrange(x,y+1) for x,y in zip(c,b))
    m,u,v=chosen(a,b)
    n,w,z=chosen(c,d)
    assert m>=n
    for j in (0,1):
        assert u[j] <= w[j]>>(m-n) <= z[j]>>(m-n) <= v[j]
    levels+=1
print("included FP32 projected corners",points,"covered child boxes",levels)
