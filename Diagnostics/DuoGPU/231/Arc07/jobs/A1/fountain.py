"""N01. Exact footprint and manifold checks, then CPU sample sensitivity.
Proves enclosure of both 31 side bands from above in real arithmetic.
Does not prove execution of the fragment program, any Apple rounding bound,
early-Z, MSAA coverage, or correctness of removing either predicate.
"""
import re, math,csv,json
import numpy as np
from packets import rows,emit,read_faces,page_points
from policy import PACK,D1
from pathlib import Path
import zlib
B2=Path('../B2/ability')
W,H,A=1536,1081,2853/2007
def unit(x): return x/np.linalg.norm(x)
def det(u,v): return u[...,0]*v[...,1]-u[...,1]*v[...,0]
def triangles(a):
    return a[:,[0,1,2,0,2,3],:].reshape(-1,3,3)
def prove_prisms():
    src=rows('source31.csv')
    assert {(r['page'],r['tile'],r['id']) for r in src}=={('19','30','07-7568ffc566')}
    raw=zlib.decompress(PACK[7].read_bytes())
    off,n,d,k,_=read_faces(raw)
    found=np.flatnonzero(k==31)
    assert len(found)==48 and np.all(n[found]==4)
    assert np.array_equal(np.repeat(found,2),[int(r['source_face']) for r in src])
    m=next(r for r in rows('tiles.csv') if r['page']=='19' and r['tile']=='30')
    a,b=int(m['first_index']),int(m['end_index'])
    assert (a,b)==(1488906,1490634)
    report=[]; volumes=[]; ins=[]
    for j in range(2):
        start=int(found[24*j])
        assert np.array_equal(found[j*24:(j+1)*24],np.arange(start,start+24))
        shell=slice(start-46,start)
        side=slice(start-46,start-22)
        cap=slice(start-22,start)
        island=slice(start,start+24)
        allfaces=slice(start-46,start+24)
        assert np.all(k[side]==41) and np.all(n[side]==4)
        assert np.all(k[cap]==0) and np.all(n[cap]==3)
        assert np.all(d[allfaces]==3)
        def pts(sl): return page_points(raw,off[sl],n[sl]).astype(float)
        assert np.all(np.floor(pts(allfaces)[:,0,[0,2]]/448)==np.array([4,-5]))
        ext,tops,inside=pts(side),pts(cap)[:,:3],pts(island)
        # Consecutive vertical rectangular walls plus a reverse-oriented fan.
        assert np.array_equal(ext[:,3],np.roll(ext[:,0],-1,axis=0))
        assert np.array_equal(ext[:,2],np.roll(ext[:,1],-1,axis=0))
        assert np.array_equal(ext[:,1][:,[0,2]],ext[:,0][:,[0,2]])
        assert np.all(ext[:,0,1]==ext[0,0,1]) and np.all(ext[:,1,1]==ext[0,1,1])
        ring=ext[::-1,1]
        fan=np.stack([np.tile(ring[0],(22,1)),ring[1:-1],ring[2:]],axis=1)
        assert np.array_equal(tops,fan)
        top,base=ext[0,1,1],ext[0,0,1]
        ymax,ymin=inside[:,:,1].max(),inside[:,:,1].min()
        assert base<ymin<ymax<top
        # Coordinates are exact multiples of 1/8192 m. Subtract before
        # multiplying. Every signed cross fits in i64 (delta < 20*8192).
        Q=8192
        XZ=ext[:,0][:,[0,2]]*Q; U=inside.reshape(-1,3)[:,[0,2]]*Q
        assert np.all(XZ==np.round(XZ)) and np.all(U==np.round(U))
        XZ,U=XZ.astype(np.int64),U.astype(np.int64)
        assert np.all(np.ptp(np.vstack([XZ,U]),axis=0)<20*Q)
        edges=np.roll(XZ,-1,axis=0)-XZ
        area=det(edges[:,None,:],XZ[None,:,:]-XZ[:,None,:])
        margin=det(edges[:,None,:],U[None,:,:]-XZ[:,None,:])
        assert np.all(area>=0) and np.all((area==0).sum(axis=1)==2)
        assert np.all(margin>0)
        dist=np.min(margin/np.linalg.norm(edges,axis=1)[:,None]/Q)
        # Same bin + uninterrupted source-run guarantees the shell precedes
        # the side band in the same indexed draw, including all 22 cap faces.
        first_tri=int(src[48*j]['tri'])
        assert a<=3*(first_tri-70)<3*(first_tri+48)<=b
        assert [int(r['tri']) for r in src[48*j:48*j+48]]==list(range(first_tri,first_tri+48))
        volumes.append(np.concatenate([triangles(ext),tops]))
        ins.append(triangles(inside))
        report.append(dict(index=j,page=19,tile=30,id=src[48*j]['id'],centre_x=round(XZ[:,0].mean()/Q,3),
           centre_z=round(XZ[:,1].mean()/Q,3),outer_face=start-46,cap_face=start-22,inner_face=start,
           first_index_outer=3*(first_tri-70),first_index_31=3*first_tri,end_index_31=3*(first_tri+48),
           side_triangles=48,cap_triangles=22,inner_triangles=48,min_cross_fixed=int(margin.min()),
           lattice_m=1/Q,min_edge_m=round(float(dist),9),base_y=base,inside_min_y=ymin,inside_max_y=ymax,
           top_y=top,min_top_gap_m=top-ymax,open_bottom=1))
    emit('enclosure.csv',report)
    return np.concatenate(ins),np.array(volumes),report

def knots():
    data=(D1/'frozen.rs').read_text().split('const PATH: [Knot; 8] = [',1)[1].split('];',1)[0]
    return np.asarray([float(s) for s in re.findall(r'-?\d+\.\d*',data)]).reshape(8,12)
K=knots()
def recon(serial):
    # Quintic Hermite coefficients independently from value, velocity,
    # acceleration at the end points; this replica is double, not Metal.
    t=(serial-1)/30-2
    i=min(6,int(np.searchsorted(K[1:,0],t)))
    a,b=K[i:i+2]; h=b[0]-a[0]; x=(t-a[0])/h
    k=np.linalg.solve([[1,0,0,0,0,0],[0,1,0,0,0,0],[0,0,2,0,0,0],
       [1,1,1,1,1,1],[0,1,2,3,4,5],[0,0,2,6,12,20]],
       [a[1:4],a[4:7]*h,a[7:10]*h**2,b[1:4],b[4:7]*h,b[7:10]*h**2])
    p=np.power(x,np.arange(6))@k
    v=(np.power(x,np.arange(5))*np.arange(1,6))@k[1:]/h
    ease=10*x**3-15*x**4+6*x**5
    offsets=[0,-3.2,2.15,1,1.5,2.25,0,0]
    pan=offsets[i]*(1-ease)+offsets[i+1]*ease
    pitch=math.radians(a[11]*(1-ease)+b[11]*ease)
    yaw=math.atan2(v[0],-v[2])+math.radians(pan)
    ray=np.array([-math.sin(yaw)*math.cos(pitch),math.sin(pitch),math.cos(yaw)*math.cos(pitch)])
    return p,p+30.5*ray
def project(arr,p,eye):
    f=unit(p-eye); x=unit(np.cross(f,[0,1.,0.])); y=np.cross(x,f)
    v=(arr-eye)@np.array([x,y,f]).T
    z=v[...,2]; assert np.all(z>.55)
    xy=(v[...,:2]/z[...,None])*np.array([1/A,-1])/math.tan(math.radians(39)/2)
    return ((xy+1)*[W/2,H/2]),z
def weights(tr,px):
    # Shapes [N,3,2], [N,2], barycentric areas.
    toward=tr-px[:,None,:]
    areas=det(np.roll(toward,-1,axis=1),np.roll(toward,1,axis=1))
    return areas/areas.sum(axis=1)[:,None]
def centres(triangles,volumes,p,eye):
    pix,z=project(triangles,p,eye)
    lower=np.maximum(np.ceil(pix.min(axis=1)-.5),[0,0]).astype(int)
    upper=np.minimum(np.floor(pix.max(axis=1)-.5),[W-1,H-1]).astype(int)
    idx=[];xy=[]
    for i in np.flatnonzero(np.all(lower<=upper,axis=1)):
        u,v=lower[i];x,y=upper[i]
        pts=np.mgrid[u:x+1,v:y+1].transpose(1,2,0).reshape(-1,2)
        idx.extend([i]*len(pts));xy.extend(pts)
    if not idx: return []
    idx=np.array(idx);xy=np.array(xy)
    wt=weights(pix[idx],xy+.5)
    good=np.all(wt>0,axis=1)
    idx,xy,wt=idx[good],xy[good],wt[good]
    if not len(idx): return []
    zp=1/np.sum(wt/z[idx],axis=1)
    r=wt.astype('f4')/z[idx].astype('f4')
    m=(r*np.float32(31)).sum(axis=1)/r.sum(axis=1)
    assert np.all(np.rint(m)==31)
    outer,oz=project(volumes,p,eye)
    out=[]
    for pt,d,i,w in zip(xy,zp,idx,m):
        wall_weights=weights(outer[i//48],np.tile(pt+.5,(70,1)))
        valid=np.flatnonzero(np.all(wall_weights>0,axis=1))
        assert len(valid)
        depths=1/np.sum(wall_weights[valid]/oz[i//48,valid],axis=1)
        nearest=np.argmin(depths)
        assert depths[nearest]<d
        out.append(dict(face31=int(i),x=int(pt[0]),y=int(pt[1]),depth31=d,occluder='side41' if valid[nearest]<48 else 'top0',
                   depth_outer=depths[nearest],min_gap_m=d-depths[nearest],w_model=float(w),rounded31=1,exact31=int(w==31)))
    return out
def main():
    tri,vol,report=prove_prisms()
    poses=list(csv.reader((D1/'poses.csv').open()))
    assert min(float(p[7]) for p in poses)>max(r['top_y'] for r in report)
    s={int(r['serial']) for r in rows(D1/'parent.csv') if r['page']=='19' and int(r['first_index'])<=1488906 and int(r['end_index'])>=1490634}
    assert sorted(s)==list(range(180))
    positives=rows(B2/'positive31.csv')
    samples=[];checks=[];summ=[]
    for mode in ['quintic_f64','archived_mm']:
        probe=[]
        for pose in poses:
            sid=int(pose[0]); t=float(pose[1]); shot=int(pose[2])
            if sid not in s: continue
            p=np.array(pose[3:6],float);eye=np.array(pose[6:9],float)
            if mode=='quintic_f64':
                pp,ee=recon(sid)
                assert max(np.max(np.abs(pp-p)),np.max(np.abs(ee-eye)))<.001
                p,eye=pp,ee
            hits=centres(tri,vol,p,eye)
            for hit in hits:
                probe.append(dict(mode=mode,serial=sid,t=t,shot=shot,**hit))
            ref=positives[sid-1]; assert int(ref['serial'])==sid
            checks.append(dict(mode=mode,serial=sid,t=t,shot=shot,centres=len(hits),exact31=sum(h['exact31'] for h in hits),
              delta_centres_vs_B2=len(hits)-int(ref['centres']),delta_exact_vs_B2=sum(h['exact31'] for h in hits)-int(ref['exact31'])))
        samples+=probe
        for name,ff in [('lead',lambda x:x['t']<0),('route',lambda x:x['t']>=0 and not x['shot']),('all',lambda x:True)]:
            selected=[x for x in probe if ff(x)]
            summ.append(dict(mode=mode,window=name,centres=len(selected),frames=len(set(x['serial'] for x in selected)),
                  rounded31=len(selected),exact31=sum(x['exact31'] for x in selected),outer_wall=sum(x['occluder']=='side41' for x in selected),
                  outer_cap=sum(x['occluder']=='top0' for x in selected),min_gap_m=min(x['min_gap_m'] for x in selected),
                  unoccluded=0,hardware_hit=''))
    emit('centres31.csv',samples);emit('counts31.csv',checks);emit('summary31.csv',summ)
    keys=lambda row:tuple(int(row[k]) for k in ('serial','x','y','face31'))
    b2={keys(x) for x in rows(B2/'visible31.csv')}
    for mode in ['quintic_f64','archived_mm']:
        mine={keys(x) for x in samples if x['mode']==mode}
        if mode=='quintic_f64':
            assert mine==b2 and all(not x['delta_centres_vs_B2'] and not x['delta_exact_vs_B2'] for x in checks if x['mode']==mode)
        print(mode,len(mine),'A1_only',len(mine-b2),'B2_only',len(b2-mine),'exact_delta_frames',sum(x['delta_exact_vs_B2']!=0 for x in checks if x['mode']==mode))
    print('OK',report)
if __name__=='__main__': main()
