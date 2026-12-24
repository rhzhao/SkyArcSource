"""Frozen 216 scene.wgsl scalar reference. Split f32 ops, ideal bilinear RG8Unorm."""
import struct, math
class F(float):
    def __new__(cls,x):return super().__new__(cls,struct.unpack('f',struct.pack('f',x))[0])
    def __add__(s,x):return F(float(s)+float(F(x)))
    __radd__=__add__
    def __sub__(s,x):return F(float(s)-float(F(x)))
    def __rsub__(s,x):return F(x)-s
    def __mul__(s,x):return F(float(s)*float(F(x)))
    __rmul__=__mul__
    def __truediv__(s,x):return F(float(s)/float(F(x)))
def clamp(x,l=0,h=1):return F(max(l,min(h,x)))
def cubic(t):return t*t*(3-2*t)
def ss(a,b,x):return cubic(clamp((x-F(a))/(F(b)-a)))
def mix(a,b,t):return a*(1-t)+b*t
rng=723899
table=[]
for i in range(65536):
    rng=(rng*1664525+1013904223)&0xffffffff
    table.append((rng>>24))
def tex(x,y):return F(table[(y%256)*256+x%256])/255
def noise(x,y,z=None):
    i,j,k=map(math.floor,(x,y,z or 0))
    a,b,c=cubic(x-i),cubic(y-j),cubic(F(z or 0)-k)
    u=(F(i)+37*k+a+.5)/256*256-.5
    v=(F(j)+17*k+b+.5)/256*256-.5
    l,m=math.floor(u),math.floor(v)
    def sample(X,Y):
        def row(y):return mix(tex(X,y),tex(X+1,y),u-l)
        return mix(row(Y),row(Y+1),v-m)
    return mix(sample(l,m),sample(l+37,m+17),c)
def fbm(x,y):
    k,s=F(.53),F(0)
    for _ in range(5):
        s+=k*noise(x,y)
        x,y=x*1.58-y*1.29+1.43,x*1.29+y*1.58+1.43
        k*=.5
    return s
def test(x,y,z,n):
    x,y,z,n=map(F,(x,y,z,n))
    off=100*clamp(3.1*(.58*noise(x/815,z/815)+.28*noise(x/173+17,z/173-9)+.14*noise(x/39-4,z/39+56)-.5),-1,1)
    a=F(0) if y<=1340 else F(1) if y>=1860 else ss(-160,160,y-1600-off)
    v=fbm((x+y*.21)*.026,(z+y*.14)*.026)
    w=noise((x+y*.16)*.015,(z+y*.10)*.015)
    rock=ss(.196,.517,1-n+.16*v)
    ridge=ss(.166,.51,1-n+.163*w)
    ledge=.84*rock*(1-ss(890,1270,y-400*rock+(v-.5)*262))
    def tint(q):
        fold=noise(x*.036+q,y*.036+q,z*.036+q)
        dr=noise(x*.015+y*.026,z*.015+y*.026)
        fl=noise(x*.17,y*.09,z*.18)
        relief=1-.34*(1-ss(.10,.62,n))*(.46+.54*fold)
        return mix(.407,.855,ss(.21,.77,fold*.63+dr*.37))*relief*(.94+.14*fl)
    return off,a,rock,ridge,ledge,rock*(1-a),tint(v),tint(w)
for x,z in [(0,0),(900,-500),(-1800,540),(1500,3200)]:
    for y in [1340,1400,1530,1600,1750,1800,1860]:
        print(x,y,z,.4,*('%.8g'%i for i in test(x,y,z,.4)))
for n in [1,.94,.91,.90,.89,.88,.87]:
    print(0,1450,0,n,*('%.8g'%i for i in test(0,1450,0,n)))
for y in [1810,1815,1816]:print(0,y,0,.4,*('%.8g'%i for i in test(0,y,0,.4)))
for d in (2170,3290,3291,4235,5179,5180):print('LOD',d,ss(3290,5180,F(d)))
assert test(0,1400,0,.4)[1]==0<test(1500,1400,3200,.4)[1]
assert test(0,1450,0,.90)[2]==0<test(0,1450,0,.90)[3]
assert 0<test(0,1810,0,.4)[5]<.001<test(0,1800,0,.4)[5]
assert test(0,1860,0,.4)[1]==1 and abs(test(0,1860,0,.4)[6]-test(0,1860,0,.4)[7])>.08
