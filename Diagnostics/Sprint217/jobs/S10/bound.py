"""S10 · solar_depth 刚体组半径界。只读 D/frozen/graphics/assets。
按 src/gpu/flight_rays.rs:54-79 的分组：part 15->组1/2(尾翼)，0..2/9/14/20->组0，3..8->起落架。
输出各组顶点到局部原点的最大距离；尾翼组另给绕 (y,z)=(-.012,5.52) 枢轴的上界。"""
import sys,math
from pathlib import Path
from struct import unpack_from as rd
base=Path(sys.argv[1]) if len(sys.argv)>1 else Path(__file__).resolve().parents[2]/"frozen/graphics/assets"
def load(name,groups=None):
    b=(base/name).read_bytes(); assert b[:8]==b"ARC09M01"; o=12; tris=[]
    for k in range(rd("<I",b,8)[0]):
        g,n,m=rd("<III",b,o); o+=12
        V=[rd("<3f",b,o+44*i)+(rd("<f",b,o+44*i+40)[0],) for i in range(n)]; o+=44*n
        I=rd("<%dI"%m,b,o); o+=4*m
        if groups is None or k in groups:
            tris+= [tuple(V[I[j+t]] for t in range(3)) for j in range(0,m,3)]
    assert o==len(b); return tris
def group(part,x):
    p=int(part)
    if p==15: return 1+(x>0)
    if p in (0,1,2,9,14,20): return 0
    if 3<=p<=8: return 8+p-3
    return None
for tag in ("arc49","arc09"):
    if not (base/f"{tag}-lod2.mesh").exists(): print(tag,"missing"); continue
    jet=load(f"{tag}-lod2.mesh",range(0,3))
    out=[t for t in load(f"{tag}-outfit.mesh") if int(t[0][3]) in ((1,9,14) if tag=="arc49" else (9,14))]
    gear=load(f"{tag}-lod1.mesh",range(3,99))
    R={}
    for t in jet+out+gear:
        gid=group(t[0][3],t[0][0])
        if gid is None: continue
        for v in t:
            r=math.sqrt(v[0]**2+v[1]**2+v[2]**2)
            rp=math.sqrt(v[0]**2+(v[1]+.012)**2+(v[2]-5.52)**2)+math.hypot(.012,5.52)
            a,bb=R.get(gid,(0,0)); R[gid]=(max(a,r),max(bb,rp))
    for gid in sorted(R): print(tag,"group",gid,"max|p|=%.4f"%R[gid][0],"pivot-bound=%.4f"%R[gid][1])
