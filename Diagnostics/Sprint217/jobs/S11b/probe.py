"""Two-lane scalar witness for fog factor reuse. No engine, GPU or texture reads."""
from struct import pack, unpack
from math import exp
from itertools import product
def f(x): return unpack('f',pack('f',x))[0]
def add(x,y): return f(f(x)+f(y))
def mul(x,y): return f(f(x)*f(y))
def div(x,y): return f(f(x)/f(y))
def mix(a,b,t): return add(mul(a,add(1,-t)),mul(b,t))
def tone(c):
    x=max(0,mul(c,1.02))
    return min(1,div(mul(x,add(mul(2.51,x),.03)),add(mul(x,add(mul(2.43,x),.59)),.14)))
def pair(h0,h1,sea,storm):
    fall=div(1,add(add(435,-mul(sea,260)),mul(storm,170)))
    s=mul(abs(add(h1,-h0)),fall)
    gain=add(1,-mul(.5,s)) if s<f(.002) else div(add(1,-f(exp(-s))),max(s,f(.002)))
    path=mul(exp(mul(-min(h0,h1),fall)),gain)
    clear=mul(add(add(.000032,mul(.000012,sea)),mul(.000043,storm)),exp(mul(-mul(add(h0,h1),.5),.00015)))
    return path,clear
def lane(c,pc,ext,reach):
    path,clear=pc
    t=f(exp(-mul(mul(4235,add(clear,mul(path,ext))),reach)))
    return tone(.35 if t<f(.002) else mix(.35,c,t))
n=0
for h0,h1,(sea,storm),bank in product([0,1000],[0,.86999,.87,.87001,1000,1080,3000],[(0,0),(.5,0),(1,0),(1,1)],[.71,1,1.3]):
    args=h0,h1,sea,storm
    ext=add(add(.000051,mul(sea,.00033)),mul(storm,.00047))
    if sea>.01 and min(h0,h1)<1080: ext=mul(ext,mix(1,bank,sea))
    u=div(4235-1500,9200-1500)
    reach=add(1,-mul(mul(.26,add(1,-sea)),mul(mul(u,u),add(3,-mul(2,u)))))
    pc=pair(*args)
    ref=mix(lane(.03,pair(*args),ext,reach),lane(1,pair(*args),ext,reach),.5)
    shared=mix(lane(.03,pc,ext,reach),lane(1,pc,ext,reach),.5)
    assert ref==shared
    if n==0: print("two tones",ref,"premix",lane(mix(.03,1,.5),pc,ext,reach))
    n+=1
print("same scalar result",n)
