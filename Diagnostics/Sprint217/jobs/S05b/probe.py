"""Finite FP32 model, no GPU or image comparison."""
from struct import pack, unpack
from itertools import product
def f(x):
    return unpack('f',pack('f',x))[0]
def step(a,b,x):
    t = max(0.,min(1.,f(f(f(x)-f(a))/f(f(b)-f(a)))))
    return f(f(t*t)*f(3.-2.*t))
def detail(w,b,g):
    z=f(f(f(.59)*f(b-.5))+f(f(.34)*f(g-.5)))
    return f(1.+f(w*z))
cnt = skipped = 0
for foot in (.01,.7,3.,5.99,5.999,5.9999995,6.,6.0000005,15.,64.):
    w=f(1.-step(.7,6.,foot))
    for b,g in product((0.,f(.18),.5,f(.93),1.),repeat=2):
        cnt+=1
        skipped+=w==0
        assert detail(w,b,g)==(1. if w==0 else detail(w,b,g))
    print(f(foot),w,detail(w,1.,1.))
print('checked/skipped',cnt,skipped)
for a in (i/1000 for i in range(30,221)):
    for b in (i/1000 for i in range(401,911)):
        x,y=f(a),f(b)
        z=f(x+f(y-x))
        if z!=y:
            print('mix variant x,y,x+round(y-x)',x,y,z)
            break
    else:
        continue
    break
print('partial snow at y=1760, offset=100',step(-160.,160.,1760.-1600.-100.))
