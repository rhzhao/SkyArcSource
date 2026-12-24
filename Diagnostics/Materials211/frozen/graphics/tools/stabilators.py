"""Tag connected tailplane shells once per exported LOD. No in-flight position guesses."""
from pathlib import Path
import numpy as np
import struct

def tag(v,tri):
    # Weld only for connectivity: do not discard the split normals at panel seams.
    _,parent=np.unique(np.round(v[:,:3],5),axis=0,return_inverse=True)
    parent=parent.reshape(-1)
    while True:
        edges=parent[tri]
        roots=np.arange(len(v))
        np.minimum.at(roots,edges,edges.min(1)[:,None])
        for _ in range(12): roots=roots[roots]
        updated=roots[parent]
        if np.array_equal(updated,parent):break
        parent=updated
    x,y,z=v[:,:3].T
    islands=np.unique(parent[(np.abs(x)>2.6)&(z>4.65)&(np.abs(y)<.36)])
    assert len(islands)==2
    for key in islands:
        ids=parent==key
        assert z[ids].min()>3.6 and z[ids].max()>7.5 and abs(y[ids]).max()<.25
        assert abs(x[ids]).min()>1.0 and abs(x[ids]).max()>4.5
        v[ids,10]=15
    assert (np.ptp(v[tri,10],axis=1)==0).all()
    return int((v[:,10]==15).sum())

if __name__=='__main__':
    for path in sorted((Path(__file__).resolve().parents[1]/'assets').glob('arc09*.mesh')):
        buf=bytearray(path.read_bytes())
        channel,n,m=struct.unpack_from('<III',buf,12)
        assert channel==0 and buf[:8]==b'ARC09M01'
        vertices=np.frombuffer(buf,'<f4',count=n*11,offset=24).reshape(-1,11)
        tri=np.frombuffer(buf,'<u4',count=m,offset=24+44*n).reshape(-1,3)
        print(path.name,tag(vertices,tri))
        path.write_bytes(buf)
