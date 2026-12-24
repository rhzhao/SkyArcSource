# Upright faces of materials 32, 37, 49 by page: area and triangles.
import struct
from array import array
from collections import Counter
P='/Volumes/SkyArcStorage/Diagnostics/LOD/01/data/pages/page%02d.bin'
tri=Counter(); area=Counter(); by=Counter()
for page in range(1,23):
    b=open(P%page,'rb').read(); nv,ni,_=struct.unpack_from('<3I',b,8)
    v=array('f'); v.frombytes(b[20:20+44*nv]); i=array('I'); i.frombytes(b[20+44*nv:20+44*nv+4*ni])
    for t in range(0,ni,3):
        o=i[t]*11; k=v[o+9]
        if v[o+10]!=3.5 or k not in (32,37,49): continue
        q=i[t+1]*11; r=i[t+2]*11
        a=[v[q+j]-v[o+j] for j in range(3)]; c=[v[r+j]-v[o+j] for j in range(3)]
        n=(a[1]*c[2]-a[2]*c[1],a[2]*c[0]-a[0]*c[2],a[0]*c[1]-a[1]*c[0]); l=sum(x*x for x in n)**.5
        if l>0 and abs(n[1])<.67*l:
            tri[k]+=1; area[k]+=l/2
            if k!=37: by[page]+=1
for k in (32,37,49): print(f'material {k:.0f}: {tri[k]} upright triangles, {area[k]:.0f} m2')
print('pages with most of 32/49:', by.most_common(6))
