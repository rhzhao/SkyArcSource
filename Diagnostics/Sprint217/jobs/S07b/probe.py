from struct import pack,unpack
from random import Random
def f(x):return unpack('f',pack('f',x))[0]
r=Random(217)
bad=0
for _ in range(1024):
    t=[f(r.randrange(256)/255) for i in range(5)]
    s=f(0); k=f(.53); a=[]
    for n in t:
        a.append(f(k*n))
        s=f(s+a[-1]); k=f(k*.5)
    x,y,z,v,w=a
    linear=f(f(f(f(f(0+x)+y)+z)+v)+w)
    assert s==linear
    tree=f(f(f(x+y)+f(z+v))+w)
    if tree!=s:
        if not bad:print('samples', [round(255*n) for n in t], '/255', 'linear',s,'tree',tree)
        bad+=1
print('linear discrepancies 0/1024; tree discrepancies',bad,'/1024')
