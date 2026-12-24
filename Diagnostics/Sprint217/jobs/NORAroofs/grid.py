"""Build exact maxima (metres) of frozen static faces clipped to 4 m squares."""
from decode import decode, np, Path, manifest, packets, read, struct
import hashlib, json
HERE=Path(__file__).resolve().parent
X,Z,W,H,C=-512,-5632,1088,1408,4
def tri_max(q,x0,z0,x1,z1):
    """Max y over each triangle intersected with its closed x,z box; -inf if empty."""
    # The maximum lies on a clipped triangle edge or at an enclosed box corner.
    q=np.asarray(q,dtype='f8')
    high=np.full(len(q),-np.inf)
    for j in range(3):
        a=q[:,j]
        d=q[:,(j+1)%3]-a
        lo=np.zeros(len(q))
        hi=np.ones(len(q))
        for axis,l,r in [(0,x0,x1),(2,z0,z1)]:
            t=d[:,axis]
            s=a[:,axis]
            den=np.where(t==0,1.,t)
            u=(l-s)/den
            v=(r-s)/den
            lo=np.maximum(lo,np.where(t!=0,np.minimum(u,v),np.where((s<l)|(s>r),2.,0.)))
            hi=np.minimum(hi,np.where(t!=0,np.maximum(u,v),1.))
        y=a[:,1]+d[:,1]*np.clip(np.where(d[:,1]>0,hi,lo),0.,1.)
        high=np.maximum(high,np.where(lo<=hi+1e-12,y,-np.inf))
    a,b,c=q[:,0],q[:,1]-q[:,0],q[:,2]-q[:,0]
    det=b[:,0]*c[:,2]-c[:,0]*b[:,2]
    den=np.where(det==0,1.,det)
    for x,z in ((x0,z0),(x1,z0),(x0,z1),(x1,z1)):
        dx,dz=x-a[:,0],z-a[:,2]
        u=(dx*c[:,2]-dz*c[:,0])/den
        v=(dz*b[:,0]-dx*b[:,2])/den
        inside=(det!=0)&(u>=-1e-12)&(v>=-1e-12)&(u+v<=1.+1e-12)
        y=a[:,1]+u*b[:,1]+v*c[:,1]
        high=np.maximum(high,np.where(inside,y,-np.inf))
    return np.minimum(high,q[:,:,1].max(1))
def insert(cell,y,face,channel):
    sel=y>top[cell]
    if not sel.any():return
    cell,y,face=cell[sel],y[sel],face[sel]
    np.maximum.at(top,cell,y)
    winner=y==top[cell]
    source[cell[winner]]=face[winner]+channel*4000000
def raster(q,n,base):
    # Mark all cells with vertices first. Skip further clipping only if the
    # entire face lies below an already established maximum for this cell.
    verts=q.reshape(-1,3)
    xi=np.floor(verts[:,0]/C).astype('i4')-X//C
    zi=np.floor(verts[:,2]/C).astype('i4')-Z//C
    admissible=(xi>=0)&(xi<W)&(zi>=0)&(zi<H)
    ids=np.flatnonzero(admissible)
    insert((xi+zi*W)[ids],verts[ids,1],base+ids//q.shape[1],n)
    xlo,ylo,zlo=q.min(1).T
    xhi,yhi,zhi=q.max(1).T
    xlo=np.maximum(np.ceil(xlo/C).astype('i4')-X//C-1,0)
    zlo=np.maximum(np.ceil(zlo/C).astype('i4')-Z//C-1,0)
    xhi=np.minimum(np.floor(xhi/C).astype('i4')-X//C,W-1)
    zhi=np.minimum(np.floor(zhi/C).astype('i4')-Z//C,H-1)
    wid=np.maximum(xhi-xlo+1,0)
    cnt=wid*np.maximum(zhi-zlo+1,0)
    f=np.repeat(np.arange(len(q),dtype='i4'),cnt)
    offset=np.arange(len(f),dtype='i4')-(np.cumsum(cnt,dtype='i4')-cnt)[f]
    ix=xlo[f]+offset%wid[f]
    iz=zlo[f]+offset//wid[f]
    cell=iz*W+ix
    use=(top[cell]<yhi[f])
    f,cell=f[use],cell[use]
    for first in range(0,len(f),50000):
        group=slice(first,first+50000)
        idx=f[group]
        target=cell[group]
        x=X+C*(target%W)
        z=Z+C*(target//W)
        t=q[idx]
        high=tri_max(t[:,:3],x,z,x+C,z+C)
        if t.shape[1]==4:
            high=np.maximum(high,tri_max(t[:,[0,2,3]],x,z,x+C,z+C))
        insert(target,high,base+idx,n)
    return len(f)
def arc_measure():
    out={}
    for suffix in ('','-lod1','-lod2','-outfit','-cabin'):
        name='graphics/assets/arc49'+suffix+'.mesh'
        b=read(name)
        assert b[:8]==b'ARC09M01'
        radii=[]
        p=12
        ng=struct.unpack_from('<I',b,8)[0]
        for g in range(ng):
            i,n,k=struct.unpack_from('<III',b,p);p+=12
            assert i==g
            v=np.frombuffer(b,'<f4',n*11,p).reshape(-1,11)[:,:3];p+=44*n+4*k
            radii.append(float(np.max(np.linalg.norm(v.astype('f8'),axis=1),initial=0)))
        assert p==len(b) and max(radii)<12
        out[name]=dict(sha256=manifest[name],group_radii=radii)
    return out
if __name__=='__main__':
    top=np.full(W*H,-np.inf,dtype='f8')
    source=np.full(W*H,-1,dtype='i4')
    for i in range(9):
        p,s=decode(i)
        assert len(p)<4000000 and np.isfinite(p).all()
        # Confirm all northern (z < 0) packet geometry fits the compact grid.
        q=p[p[:,:,2].min(1)<0]
        if len(q):
            assert q[:,:,0].min()>X and q[:,:,0].max()<X+W*C and q[:,:,2].min()>Z
        del q
        checks=sum(raster(p[j:j+40000],i,j) for j in range(0,len(p),40000))
        print('layer',i,'faces',len(p),'face-cell clips',checks,'covered cells',np.isfinite(top).sum(),'max',top.max(),flush=True)
        del p,s
    assert np.array_equal(np.isfinite(top),source>=0)
    file=HERE/'tops.npz'
    np.savez_compressed(file,height=top.reshape(H,W),source=source.reshape(H,W),grid=[X,Z,W,H,C])
    info=dict(packet_hash={p:manifest[p] for p in packets},aircraft=arc_measure(),sha256=hashlib.sha256(file.read_bytes()).hexdigest(),scripts={s:hashlib.sha256((HERE/s).read_bytes()).hexdigest() for s in ['grid.py','decode.py']})
    (HERE/'grid.json').write_text(json.dumps(info,indent=2)+'\n')
