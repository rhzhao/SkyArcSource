"""CPU finite synthetic panel factor only. Independent binary32 rounding."""
from struct import pack, unpack
from itertools import product
def f(x): return unpack('f',pack('f',x))[0]
def smooth(a,b,x):
    t=min(1.,max(0.,f(f(f(x)-f(a))/f(f(b)-f(a)))))
    return f(f(t*t)*f(3.-f(2.*t)))
def test(aa,grain,seam,bevel,rivets):
    detail=f(1.-smooth(.042,.178,aa))
    base=f(1.+f(f(.105)*f(grain-.5)))
    terms=f(f(f(f(.156)*bevel)-f(f(.474)*seam))-f(f(.504)*rivets))
    old=f(base+f(terms*detail))
    new=base if detail==0 else old
    assert pack('f',new)==pack('f',old)
    return detail,old,base
n=z=0
for args in product([.001,.042,.1,.17,.177,.1779,.178,.179,1.],[0.,.5,1.],*[ [0.,.5,1.] ]*3):
    z+=test(*args)[0]==0
    n+=1
print(n,z)
for args in [(.17,.5,1.,0.,0.),(.178,1.,1.,0.,0.)]:
    print(args,test(*args))
