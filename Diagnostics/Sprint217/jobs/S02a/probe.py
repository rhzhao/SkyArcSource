"""Small CPU branch probes for frozen 216. No tracer or GPU emulation."""
from struct import pack,unpack
def f(x):return unpack('f',pack('f',x))[0]
def smooth(a,b,x):
    t=max(0,min(1,f(f(x-a)/f(b-a))))
    return f(f(t*t)*f(3-f(2*t)))
def film(a,m):
    k=round(f(a))
    return 'low' if f(f(a)-k)>f(.3125) else 'film' if f(m)>f(.025) and k!=3 else 'base'
for a,m,ref in [(1,.025,'base'),(1,.025001,'film'),(1.3125,1,'film'),(1.312501,1,'low'),(3,1,'base')]:
    assert film(a,m)==ref
    print('paint,mask,output',a,m,ref)
for d,h in [(2350,400),(2775,450),(3199,400),(3200,400)]:
    outer=f(1-smooth(2350,3200,d))
    inner=f(1-smooth(400,500,h))
    print('eye,city,query,weight_before_extinction',d,h,d<3200,f(outer*inner))
    if d==2775: assert f(outer*inner)==.25
for hits,ref in [([(10,91),(10,3)],(10,3)), ([(10,91),(10.001,3)],(10,91))]:
    assert min(hits)==ref
    print('candidate distance,ID',hits,'expected',ref)
