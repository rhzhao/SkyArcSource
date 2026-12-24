"""Synthetic scalar probes, binary32 rounded separately at each op."""
from struct import pack,unpack
from math import floor
def f(x):return unpack('<f',pack('<f',x))[0]
def bits(x):return unpack('<I',pack('<f',x))[0]
def neighbor(x,i):return unpack('<f',pack('<I',bits(x)+i))[0]
a=f(1.62)
for i in (-1,0,1):
    u=neighbor(f(13*a),i)
    d,r=f(u/a),f(u*f(1/a))
    print('u',u,'divide',d,'reciprocal',r,'cell',floor(d),floor(r),'ulp',abs(bits(d)-bits(r)))
    if i==0:assert (floor(d),floor(r))==(13,12)
for i in (-1,0,1):
    x=neighbor(3200,i)
    dist=f(f(x+8192)-8192)
    print('local',x,'world roundtrip',dist,'query if local/world',x<3200,dist<3200)
    if i==-1:assert x<3200 and dist==3200
for i in (-1,0,1):
    y=neighbor(.025,i)
    print('ray.y',y,'cloud',y>f(.025))
