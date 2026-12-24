"""Read-only audit of the eight packs kovik::districts() turns into facade pages.
append_city gives each face 3-4 fresh vertices and writes n and paint.zw once per
face, so they are constant per triangle by construction. This counts the domain
and checks the packs parse exactly as the loader expects."""
import zlib,struct,json,hashlib
from collections import Counter
A='/Volumes/SkyArcStorage/Diagnostics/DuoGPU/223/Solar01/work/solar225/graphics/assets/'
FILES=[('atlas150','01'),('atlas150','02'),('atlas152','03'),('atlas152','04'),('atlas150','05'),('atlas152','06'),('atlas150','07'),('atlas154','08')]
tris=Counter();ribbon=verts=faces_all=0;far=0.;sha={}
for d,n0 in FILES:
    b=open(f'{A}{d}/{n0}.z','rb').read();sha[f'{d}/{n0}.z']=hashlib.sha256(b).hexdigest()
    raw=zlib.decompress(b);assert raw[:8]==b'KOVIK005'
    faces,nv,ni=struct.unpack_from('<3I',raw,8);o=20;V=I=0
    for _ in range(faces):
        n,detail,k=raw[o],raw[o+1],raw[o+2];o+=6
        assert n in(3,4) and detail<4 and k<128
        p=struct.unpack_from('<%df'%(3*n),raw,o);o+=12*n;far=max(far,abs(p[0]),abs(p[2]))
        if 24<=k<=27:o+=12;ribbon+=n-2
        tris[k]+=n-2;V+=n;I+=3*(n-2)
    assert (V,I)==(nv,ni),(d,n0)
    verts+=V;faces_all+=faces
print(json.dumps(dict(faces=faces_all,vertices=verts,triangles=sum(tris.values()),
 triangles_needing_smooth_paint_xy=ribbon,max_abs_xz=far,materials=dict(sorted(tris.items())),sha256=sha),indent=1))
