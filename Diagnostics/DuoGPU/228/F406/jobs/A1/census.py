"""Read the frozen KOVIK005 packets in districts() order. No camera/visibility assumptions."""
from collections import Counter
import hashlib, json, math, struct, zlib
from pathlib import Path
ROOT=Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/223/Solar01/work/solar225/graphics/assets')
def area(u,v,w):
    x,y,z=[b-a for a,b in zip(u,v)]
    a,b,c=[b-a for a,b in zip(u,w)]
    return math.hypot(y*c-z*b,z*a-x*c,x*b-y*a)/2.
def census():
    result={'first_vertex_xz_filter':[950,1900,-3400,-2530],'sources':{}}
    count=Counter()
    square=Counter()
    for i,a in enumerate([150,150,152,152,150,152,150,154],1):
        name=f'atlas{a}/{i:02d}.z'
        raw=(ROOT/name).read_bytes()
        result['sources'][name]=hashlib.sha256(raw).hexdigest()
        b=zlib.decompress(raw)
        magic,nfaces,nv,ni=struct.unpack_from('<8sIII',b)
        assert magic==b'KOVIK005'
        off=20
        for _ in range(nfaces):
            n,detail,k=b[off:off+3]
            assert n in (3,4) and detail<=3
            off+=6
            p=struct.unpack_from('<3f',b,off)
            if 950<=p[0]<1900 and -3400<=p[2]<-2530:
                q,r=struct.unpack_from('<3f',b,off+12),struct.unpack_from('<3f',b,off+24)
                count[k]+=1
                square[k]+=area(p,q,r)
                if n==4:
                    square[k]+=area(p,r,struct.unpack_from('<3f',b,off+36))
            off+=n*12+12*(24<=k<=27)
            nv-=n
            ni-=(n-2)*3
        assert nv==ni==0
    result['faces']=sum(count.values())
    result['area_m2']=round(sum(square.values()),3)
    result['by_paint']={k:{'faces':n,'area_m2':round(square[k],3)} for k,n in count.most_common()}
    return result
if __name__=='__main__': print(json.dumps(census(),indent=2))
