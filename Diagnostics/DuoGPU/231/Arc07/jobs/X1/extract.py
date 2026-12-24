"""Rebuild the tiny offline sample directly from the frozen F230 city layer and D1 draw log."""
from pathlib import Path
from hashlib import sha256
import argparse, csv, json, struct, zlib
import numpy as np

ROOT = Path(__file__).resolve().parent
A = Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406')
PACK = A/'work/f230/graphics/assets/atlas152/06.z'
PARENTS = A/'jobs/D1/parent.csv'
PAGES = A/'jobs/D1/pages.csv'
W,H = 128,96
CROP = np.array([704,640],np.int32)
ORIGIN = np.array([1015.,263.,-2867.],np.float32)
ALLOW = (0,33,40,43,44)
f32=np.float32
def digest(path):
    return sha256(path.read_bytes()).hexdigest()

def camera():
    # Nora 8.8 s keyframe, using the analytic rotation equivalent to D1 frozen.rs.
    yaw=np.deg2rad(np.degrees(np.arctan2(199.,45.))+2.15)
    pitch=np.deg2rad(13.6)
    look=np.array([np.sin(yaw)*np.cos(pitch),-np.sin(pitch),-np.cos(yaw)*np.cos(pitch)])
    right=np.array([np.cos(yaw),0.,np.sin(yaw)])
    up=np.cross(right,look)
    return (-30.5*look).astype(f32),np.stack([right,up,look],axis=0).astype(f32)

EYE,BASIS=camera()
def project(p):
    v=p-EYE
    x,y,w=[(v[...,0]*t[0]+v[...,1]*t[1])+v[...,2]*t[2] for t in BASIS]
    f=f32(1/np.tan(np.deg2rad(19.5)))
    den=np.maximum(w,0.55)
    xy=np.stack([(1.+(x*(f/f32(2853/2007)))/den)*768.,(1.-y*f/den)*540.5],axis=-1)
    return xy,w

def extract():
    assert digest(PACK)=='4330ae19099b2827cf46577b6de808f6793a6c3e02531fb628192cfbaef204a3'
    assert digest(PARENTS)=='487df615ffb8325f0319de6c548534b0c6e0a158b0641925ab12da3eba0d580b'
    assert digest(PAGES)=='5fe20ae70513a7d65f61edda38daf13e2beadb222c71adef9246b66a577cb473'
    frames=[(int(page),int(start),int(end)) for serial,_,page,start,end in csv.reader(PARENTS.open()) if serial=='325']
    assert len(frames)==36 and sum((b-a)//3 for _,a,b in frames)==6341445
    pages=[(int(r['page']),int(r['vertices']),int(r['triangles'])) for r in csv.DictReader(PAGES.open()) if r['layer']=='6' and r['mode']=='Mono']
    b=zlib.decompress(PACK.read_bytes())
    magic,nf,nv,ni=struct.unpack_from('<8sIII',b)
    assert magic==b'KOVIK005' and nv==sum(r[1] for r in pages) and ni==3*sum(r[2] for r in pages)
    b8=np.frombuffer(b,np.uint8)
    at=20
    decoded_faces=0
    counts=[]
    crossing=[]
    groups=[]
    for page,nverts,ntris in pages:
        starts=[]
        total=0
        while total<nverts:
            starts.append(at)
            n=b[at]
            if n not in (3,4): raise ValueError('invalid face')
            total+=n
            at+=6+n*12+12*int(24<=b[at+2]<=27)
        assert total==nverts
        decoded_faces+=len(starts)
        off=np.array(starts,np.int32)
        size,detail,tag,r,g,bb=(b8[off+j] for j in range(6))
        count=(size-2).astype(np.int32)
        assert count.sum()==ntris
        # Face vertices in packed file. Both triangles of a quad start at v0.
        vi=np.cumsum(size,dtype=np.int32)-size
        v0=b8[off[:,None]+6+np.arange(12,dtype=np.int32)].view('<f4')
        tx,tz=(np.floor(v0[:,j]/448.).astype(np.int32) for j in (0,2))
        order=np.lexsort((tz,tx,detail))
        first=np.empty_like(count)
        first[order]=3*(np.cumsum(count[order],dtype=np.int32)-count[order])
        assert first.min()==0 and (first+3*count).max()==3*ntris
        keep=np.zeros(len(size),bool)
        for pg,a,bound in frames:
            if pg==page: keep|=(first>=a)&(first+3*count<=bound)
        nsub=int(count[keep].sum())
        assert nsub==sum((end-lo)//3 for pg,lo,end in frames if pg==page)
        keep &= np.isin(tag,ALLOW)
        ids=np.flatnonzero(keep)
        # Fetch projected vertices once per face. Mask out 4th point on triangles.
        idx=np.minimum(np.arange(4)[None,:],size[ids,None]-1)
        pts=b8[off[ids,None,None]+6+idx[:,:,None]*12+np.arange(12)].view('<f4')
        p=pts-ORIGIN
        xy,w=project(p)
        front=(w>=0.55).all(axis=1)
        crossing_mask=(w<0.55).any(axis=1)&(w>=0.55).any(axis=1)
        near=int(crossing_mask.sum())
        # Conservative screen-plane rejection before division. No face crossing
        # the near plane may reach this ROI for this restricted source domain.
        l=p[crossing_mask]-EYE
        u,v,d=[l[...,0]*t[0]+l[...,1]*t[1]+l[...,2]*t[2] for t in BASIS]
        sy=f32(1/np.tan(np.deg2rad(19.5)))
        sx=sy/f32(2853/2007)
        planes=((d+u*sx)*768.-CROP[0]*d,
                (CROP[0]+W)*d-(d+u*sx)*768.,
                (d-v*sy)*540.5-CROP[1]*d,
                (CROP[1]+H)*d-(d-v*sy)*540.5)
        culled=np.logical_or.reduce([(bound < -0.01).all(1) for bound in planes])
        crossing.append(dict(page=page,cross_near=near,outside_roi=int(culled.sum()),uncertain=int((~culled).sum())))
        xy=xy-CROP.astype(f32)
        mask=front&(xy.max(1)>=0.).all(1)&(xy.min(1)<np.array([W,H],f32)).all(1)
        row=np.flatnonzero(mask)
        both=np.concatenate((row,row[size[ids[row]]==4]))
        sub=np.arange(len(both))>=len(row)
        sel=ids[both]
        v=np.where(sub[:,None],[0,2,3],[0,1,2])
        colours=np.stack((r[sel],g[sel],bb[sel]),axis=1).astype(f32)/255.
        colours=colours*colours
        colours[:,1:]=np.floor(colours[:,1:]*1024.+0.5)/1024.
        paint=np.concatenate((colours,tag[sel,None].astype(f32)),axis=1)
        group=dict(xy=xy[both[:,None],v],w=w[both[:,None],v],p=p[both[:,None],v],
                   paint=np.repeat(paint[:,None,:],3,axis=1),tag=tag[sel].astype(np.int32),
                   page=np.full(len(both),page,np.int32),first=first[sel]+3*sub.astype(np.int32),
                   vertex=(vi[sel,None]+v).astype(np.int32),face=(sel+1).astype(np.int32))
        sort=np.argsort(group['first'])
        groups.append({k:a[sort] for k,a in group.items()})
        counts.append(dict(page=page,submitted=nsub,eligible=int(count[keep].sum()),cross_near_faces=near,roi_bbox=len(sel)))
        print(counts[-1],flush=True)
    print('near-plane conservative tests',crossing)
    assert not sum(g['uncertain'] for g in crossing)
    assert decoded_faces==nf==(nv-ni//3)//2
    tri={k:np.concatenate([g[k] for g in groups]) for k in groups[0]}
    for k,a in tri.items(): tri[k]=np.concatenate((np.zeros_like(a[:1]),a))
    tri.update(crop=CROP,origin=ORIGIN,eye=EYE,basis=BASIS)
    return tri,counts,crossing

def raster(s):
    # Exact top-left rule on a diagnostic 8-bit subpixel grid. Input stays two-sided.
    V=np.rint(s['xy']*256.).astype(np.int64)
    lo=np.maximum(0,(V.min(1)-128+255)//256)
    hi=np.minimum([W-1,H-1],(V.max(1)-128)//256)
    sizes=np.maximum(hi-lo+1,0)
    n=sizes[:,0]*sizes[:,1]
    n[0]=0
    tid=np.repeat(np.arange(len(V),dtype=np.int32),n)
    offset=np.arange(len(tid))-(np.cumsum(n)-n)[tid]
    x=lo[tid,0]+offset%sizes[tid,0]
    y=lo[tid,1]+offset//sizes[tid,0]
    p=np.stack((x*256+128,y*256+128),axis=1)
    a=V[tid]
    b=a[:,[1,2,0]]
    edge=b-a
    def cross(u,v):
        return u[...,0]*v[...,1]-u[...,1]*v[...,0]
    area=cross(a[:,1]-a[:,0],a[:,2]-a[:,0])
    sign=np.sign(area)
    e=cross(edge,p[:,None,:]-a)*sign[:,None]
    dx,dy=(edge[...,j]*sign[:,None] for j in (0,1))
    topleft=(dy<0)|((dy==0)&(dx>0))
    mask=(area!=0)&((e>0)|((e==0)&topleft)).all(1)
    tid=tid[mask]
    edge=e[mask][:,[1,2,0]]
    bc=(edge/np.abs(area[mask,None])).astype(f32)
    z=(bc*(f32(.55)/s['w'][tid])).sum(1,dtype=f32)
    return dict(x=x[mask].astype(np.int32),y=y[mask].astype(np.int32),tid=tid,bc=bc,z=z,edge=edge)
if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--copy-to',help='optional NEW child directory for reproduced files')
    args=parser.parse_args()
    tri,counts,crossing=extract()
    hits=raster(tri)
    meta=dict(sha256={str(p):digest(p) for p in (PACK,PARENTS,PAGES)},serial=325,seconds=8.8,pages=counts,crop=CROP.tolist(),width=W,height=H,allowed=list(ALLOW),surfaces=len(tri['tag'])-1,samples=len(hits['x']))
    print(meta)
    print('samples by tag',np.unique(tri['tag'][hits['tid']],return_counts=True))
    print('eye',EYE+ORIGIN)
    if args.copy_to:
        folder=(ROOT/args.copy_to).resolve()
        if folder.parent!=ROOT:
            raise ValueError('output must be a new direct child of the X1 directory')
        folder.mkdir(exist_ok=False)
        np.savez_compressed(folder/'sample.npz',**tri,**hits)
        (folder/'source.json').write_text(json.dumps(meta,indent=2)+'\n')
    if (ROOT/'sample.npz').exists():
        with np.load(ROOT/'sample.npz',allow_pickle=False) as original:
            rebuilt={**tri,**hits}
            assert set(rebuilt)==set(original.files)
            for key,val in rebuilt.items():
                reference=original[key]
                assert val.dtype==reference.dtype and val.shape==reference.shape and val.tobytes()==reference.tobytes(),key
        assert json.loads((ROOT/'source.json').read_text())==meta
        print('all decoded sample arrays and source metadata exactly match')
