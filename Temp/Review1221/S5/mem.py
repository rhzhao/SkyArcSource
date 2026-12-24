exec(open('tri.py').read().split('tot=0;')[0])
import collections
# vertex sharing and page memory as uploaded (24 B FacadeVertex; u32 indices when page > 65536 verts)
tv=ti=0;uniq=0;tt=0
for pk in packs:
    s=set();n=0
    for lod,k,c,p in parse(G+pk+'.z'):
        tv+=len(p);ti+=3*(len(p)-2);n+=len(p)
        for v in p:s.add((v,k,c))
    uniq+=len(s);print(pk,n,len(s))
print('verts',tv,'indices',ti,'vbytes',tv*24,'ibytes',ti*4,'unique(pos,mat,color)',uniq)
# pixel-size threshold distance for 1081 px high, 39 deg vfov
import math
f=540.5/math.tan(math.radians(19.5));print('focal px',f,[(w,round(w*f)) for w in (0.05,0.064,0.1,0.2,0.35)])
