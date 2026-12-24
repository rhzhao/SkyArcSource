"""FP32 local gate model. Inputs are post-support factors, not scene samples."""
from itertools import product
from struct import pack,unpack
def bits(x): return pack('<f',x)
def f(x): return unpack('<f',bits(x))[0]
def chain(*args):
    out=f(args[0])
    for y in args[1:]: out=f(out*f(y))
    return out
def density(c,w,h,cut,gate,tail,guard):
    d=0.
    if c and (not guard or cut!=0):
        d=f(d+chain(.78,.9,.95,.8,cut,.9,tail))
    if w and (not guard or gate!=0):
        d=f(d+chain(.9,.7,.8,.9,gate,.35))
    if h: d=f(d+f(.24))
    return max(0.,d)
values=list(map(f,[0.,1e-20,1e-6,.001,.1,.98,1.]))
n=0
for row in product((0,1),(0,1),(0,1),values,values,map(f,[-.03,.2,.99])):
    a,b=(density(*row,g) for g in (False,True))
    assert bits(a)==bits(b),row
    n+=1
print(n,'local gate cases, exact match')
for row in [(1,1,0,0.,1.,.5),(0,1,1,0.,0.,.4),(1,0,0,.001,0.,.4)]:
    print(row,density(*row,False))
# Injected angular/noise inputs, theta=0, t=pulse.w=0, axial flow.
from math import sin
def smooth(a,b,x):
    t=f(min(1,max(0,f(f(f(x)-f(a))/f(f(b)-f(a))))))
    return chain(t,t,f(3-chain(2,t)))
x,y,b,z,r,v=map(f,(.1,.4,.9,7.7,5.887,.02))
plume=f(f(z-4.5)-chain(3,b))
dz=z+2.94-(1.55*b-.68*x)
pad=.64*(.48+b)+.555*(1.58+2.48*b)
assert .94*r-pad-.22 < dz < 1.32*r+pad+2.42
assert -2.01<plume<6.01 and abs(r-5.14-.38*plume-.83*b)<3.47
cut=smooth(-.26,.085,f(v+f(.132))-chain(b,f(.4)+chain(.19,sin(z))))
shell=abs(r-5.14-.38*plume-.83*b-1.6*v-.41)
gate=smooth(-.035,.29,v)
w=chain(y,smooth(-2,1,plume),1-smooth(1,6,plume),1-smooth(.14,1.93,shell),gate,.35)
assert cut==0 and w>.003
print('synthetic cone cut, wake gate, wake density',cut,gate,w)
