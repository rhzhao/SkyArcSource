"""Synthetic operator-order check only. No texture or GPU simulation."""
from struct import pack, unpack
def f(x): return unpack('f', pack('f',x))[0]
def neighbors(x):
    i=unpack('I',pack('f',x))[0]
    return [unpack('f',pack('I',i+k))[0] for k in (-1,0,1)]
def trace(den, night, ds, mirror, early):
    if den<=f(.0005) or night: return []
    reads=['qa','qa2']
    if early: reads.append('qb')
    if ds<205: reads.append('qa4')
    if not early: reads.append('qb')
    if mirror<.5 and ds<520: reads+=['qb2','qb4']
    return reads
cases=moved=0
for den in neighbors(.0005):
 for night in (True,False):
  for ds in [0,800]+sum(map(neighbors,[85,172,180,205,360,520]),[]):
   for mirror in [0,1]+neighbors(.5):
    a,b=[trace(den,night,ds,mirror,x) for x in (False, True)]
    assert sorted(a)==sorted(b)
    cases+=1
    moved+=a!=b
print('cases',cases,'reordered',moved)
# Neg control: at zero fade distance, cancelling the far mean changes rounding.
for i in range(1,256):
 x,y,z=[f(((i*k)%256)/255) for k in (1,71,37)]
 base=f(f(.59)*x)
 extra=f(f(f(.26)*y)+f(f(.125)*z))
 far=f(f(base+f(.1925))+f(extra-f(.1925)))
 alt=f(base+extra)
 def weight(v):return min(1,max(0,f(f(v-f(.466))*5)))
 if weight(far)!=weight(alt):
    print('qb,qb2,qb4',x,y,z,'original',far,weight(far),'cancelled',alt,weight(alt))
    break
else: raise AssertionError
