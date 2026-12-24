# How much of the page geometry is Rooms, and how much is lit by place at night but not marked.
import struct,sys,glob
from array import array
from collections import Counter
P='/Volumes/SkyArcStorage/Diagnostics/LOD/01/data/pages/page%02d.bin'
c=Counter(); n=0
for page in range(1,23):
    b=open(P%page,'rb').read(); nv,ni,_=struct.unpack_from('<3I',b,8)
    v=array('f'); v.frombytes(b[20:20+44*nv]); i=array('I'); i.frombytes(b[20+44*nv:20+44*nv+4*ni])
    for t in range(0,ni,3):
        o=i[t]*11; k=v[o+9]; p=v[o+10]; n+=1
        if p==3.5 and k==int(k):
            k=int(k)
            c['Rooms 37' if k==37 else 'Rooms 59' if k==59 else 'glass 32/49 lit by place, not marked' if k in(32,49) else 'block 1-5/54-58 lit by place, not marked' if (1<=k<=5 or 54<=k<=58) else 'lamp' if k in(47,53) else 'other 3.5']+=1
        else: c['part 1 (lit by place, not marked)' if p==1 else 'part %g'%p]+=1
for k,x in c.most_common(): print(f'{k}: {x} ({100*x/n:.1f}%)')
