"""Finite FP32 expression probe for independent turf/shore weights. No Metal simulation."""
from struct import pack, unpack
from itertools import product
def f(x): return unpack('f',pack('f',x))[0]
def mul(x,y): return f(f(x)*f(y))
def add(x,y): return f(f(x)+f(y))
def ss(a,b,x):
    t=max(0.,min(1.,f(add(x,-a)/add(b,-a))))
    return mul(mul(t,t),add(3.,-mul(2.,t)))
def fade(a,b,x): return add(1.,-ss(a,b,x))
def around(*xs):
    for x in xs:
        u=unpack('I',pack('f',x))[0]
        for d in (-1,0,1): yield unpack('f',pack('I',u+d))[0]
reads=[0]*4
skips=[0]*4
def check(i,old,gate,calc,sample):
    if old:
        reads[i]+=1
        skips[i]+=int(not gate)
        assert calc(sample)==calc(sample if gate else 0.), (i,gate,sample)
for fp,flat,lot,paved,u in product(around(.08,.18,.41,.6,.8,2.2), (0.,.3,1.), (0.,.5,1.), (0.,1.), (0.,.31,1.)):
    mr=fade(.6,2.2,fp)
    mm=fade(.18,.8,fp)
    mf=fade(.08,.41,fp)
    cement=paved>0 and mul(paved,lot)!=0
    check(0,flat,flat and mr!=0,lambda r:mul(mul(.23,add(r,-.5)),mr),u)
    check(1,flat or paved,(flat and mm!=0) or cement,
          lambda m:(mul(flat,mul(mul(.24,add(m,-.5)),mm)),mul(mul(paved,lot),mul(.32,m))),u)
    check(2,True,mf!=0,lambda t:mul(add(mul(.28,add(t,-.5)),-mul(.33,ss(.83,.97,t))),mf),u)
for h,r,u in product(around(-1.,.3,.75,6.8),(0.,.1,.5,1.),(0.,.31,1.)):
    rim=mul(mul(ss(-1.,.3,h),fade(.75,6.8,add(h,mul(r,2.)))),.88)
    check(3,True,rim!=0,lambda s:mul(add(.14,mul(.18,s)),rim),u)
print('synthetic active / gated off',dict(zip(('rake','mulch','flecks','lake_salt'),zip(reads,skips))))
print('fp=3 lot=paved=1 mulch 0->1 cement red delta',mul(.272,.32))
print('y=3 dist=100 tide=0 beach line coefficient',mul(-.16,fade(1.9,5.9,3.)))
for raw in [(1.,1.,0.),(1.,2.,3.)]:
    def norm(n):
        q=f(1./f(add(add(mul(n[0],n[0]),mul(n[1],n[1])),mul(n[2],n[2]))**.5))
        return tuple(mul(x,q) for x in n)
    n=norm(raw)
    if n!=norm(n): print('normalizing again can matter',raw,n,norm(n))
