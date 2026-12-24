"""Post hoc DYN-03 off-camera caster test. Original PNGs are only read."""
from projection222 import *
from quality import rgb
from pathlib import Path
def at_height(v,h,period):
    # Use analytic camera for the planar masks. Per-pixel contacts use the logged matrix.
    top=clip(v,1,1,h)
    if len(top)<3:return
    f=np.asarray(top);f=f-(f[:,1,None]-h)*SUN[period]/SUN[period,1]
    p=clip(eye_coords(f,2),2,1,.55001)
    if len(p)<3:return
    xy=project(np.asarray(p))
    for j in range(1,len(xy)-1):yield xy[0],xy[j],xy[j+1]
def launch(frame,xy):
    vp=np.array(frame['vp']).reshape(4,4).T
    inv=np.linalg.inv(vp)
    pts=np.column_stack([(xy+.5)/[W,H]*[2.,-2.]+[-1.,1.],np.full(len(xy),.5),np.ones(len(xy))])
    h=np.einsum("ij,kj->ki",inv,pts)
    e=np.array(frame['origin'])+np.array(frame['eye'])
    # Use two depths to remove any rounding of the camera centre in the log.
    pts[:,2]=.001;g=np.einsum("ij,kj->ki",inv,pts)
    d=g[:,:3]/g[:,3,None]-h[:,:3]/h[:,3,None]
    d/=np.linalg.norm(d,axis=1,keepdims=True)
    assert np.linalg.norm(e-camera(2)[0])<.002
    a=np.array([np.r_[e,r] for r in d])
    z=subprocess.check_output([str(D/'rolls/terrain222B/contact')],input=''.join(' '.join(map(str,row))+'\n' for row in a),text=True)
    assert len(z.splitlines())==len(d)
    return [list(map(float,r.split())) if r!='unresolved' else [] for r in z.splitlines()]
def intersect(pts,v,period):
    # Parallel rays from receiver toward the source. Two-sided triangles, one class at a time.
    t=SUN[period]/np.linalg.norm(SUN[period]);a=v[:,0]
    u=v[:,1]-a;w=v[:,2]-a
    h=np.cross(t,w);det=np.einsum('ij,ij->i',u,h)
    use=np.abs(det)>1e-11
    b=(1./det[use])
    a,u,w,h=(x[use] for x in (a,u,w,h))
    times=[]
    for start in range(0,len(pts),64):
        s=pts[start:start+64,None,:]-a
        j=np.einsum('ijk,jk->ij',s,h)*b
        q=np.cross(s,u);k=np.einsum('ijk,k->ij',q,t)*b
        dist=np.einsum('ijk,jk->ij',q,w)*b
        times.append(np.where((j>=0)&(k>=0)&(j+k<=1)&(dist>0),dist,np.inf).min(axis=1))
    return np.concatenate(times)
def main():
    out=D/'rolls'/sys.argv[1];assert out.parent==D/'rolls' and out.name.startswith('shadow222');out.mkdir()
    v,_,_,level=extract(); records=[]; direction=[];checks=[];bind={}
    for p,g in enumerate(('r9daya','r9duska')):
        q=D/'images/b222'/g
        rec=load(q/'checked.json')['files']
        for f in ('pixels.csv','base.json','remove.json'):
            bind[str(q/f)]=sha(q/f);assert sha(q/f)==rec[f]
        r=next(x for x in rows(q/'pixels.csv') if x['id']=='DYN-03' and x['edit']=='remove' and x['source_edit']=='base')
        a,b=[Path(r[k+'_path']) for k in 'ab']
        frame=load(q/'base.json')['frames'][2];other=load(q/'remove.json')['frames'][2]
        assert frame['pose_sha256']==other['pose_sha256']==r['pose_sha']
        assert frame['vp']==other['vp'] and sha(a)==frame['sha256'] and sha(b)==other['sha256']
        assert frame['in_frustum']['main']['old'][0]==0 and frame['in_frustum']['blas']['old']==[0,843]
        d=rgb(b).astype('i2')-rgb(a).astype('i2')
        absd=np.abs(d).max(axis=-1);brighter=d[:,:,:3].sum(axis=-1)>0
        assert np.count_nonzero(absd)==int(r['changed']) and absd.max()==int(r['peak'])
        x,y=[int(z) for z in r['where'].split(',')[:2]]
        assert absd[y,x]==absd.max()
        peak=[(x,y)]
        for solar in (0,1):
            for height in (20.65,22.,22.05):
                mask=np.zeros((H,W),bool);coarse=mask.copy()
                for tri,l in zip(v,level):
                    for tr in at_height(tri,height,solar):
                        for box,_,_,inside in samples(*tr):
                            mask[box]|=inside
                            if l==0:coarse[box]|=inside
                for cut in (0,8,32,64):
                    m=absd>cut
                    records.append(dict(observed=p,sun=solar,receiver_y=height,over=cut,changed=counts(m),brighter=counts(m&brighter),inside_full=counts(mask&m),inside_843=counts(coarse&m),mask_area_full=counts(mask),peak_x=x,peak_y=y,peak_in_full=bool(mask[y,x]),peak_in_843=bool(coarse[y,x])))
        # Uniform spatial sample from the changed region. First row is the actual peak.
        yy,xx=np.where((absd>8)&(np.indices(absd.shape)[0]%12==0)&(np.indices(absd.shape)[1]%12==0))
        pts=np.asarray(peak+list(zip(xx,yy)))
        contacts=launch(frame,pts)
        assert contacts[0]
        valid=np.array([bool(f) for f in contacts])
        c=np.asarray([f for f in contacts if f])
        px=pts[valid]
        mat=np.array(frame['vp']).reshape(4,4).T
        h=np.einsum('ij,kj->ki',mat[:,:3],c[:,:3]-frame['origin'])+mat[:,3]
        assert np.all(h[:,3]>0) and np.isfinite(h).all()
        ee=np.max(np.abs((h[:,:2]/h[:,3,None]*[1,-1]+1)*[W/2,H/2]-px-.5))
        assert ee<.10,ee
        for solar in (0,1):
            tf=intersect(c[:,:3],v,solar);tc=intersect(c[:,:3],v[level==0],solar)
            assert np.all(tf<=tc+1e-7)
            for i,((x,y),xyz,full,coarse) in enumerate(zip(px,c,tf,tc)):
                direction.append(dict(observed=p,sun=solar,point='peak' if i==0 else 'grid12',x=int(x),y=int(y),peak_abs=int(absd[y,x]),rgb_sum_delta=int(d[y,x,:3].sum()),wx=xyz[0],wy=xyz[1],wz=xyz[2],bed=xyz[3],water=xyz[4],hit_full_m=round(full,4) if np.isfinite(full) else '',hit_843_m=round(coarse,4) if np.isfinite(coarse) else ''))
            checks.append(dict(observed=p,sun=solar,grid_over8=len(pts)-1,resolved_grid=len(px)-1,grid_hit_full=counts(np.isfinite(tf[1:])),grid_hit_843=counts(np.isfinite(tc[1:])),max_reproj_px=float(ee),peak=direction[-len(px)]))
    output(out/'planes.csv',records);output(out/'rays.csv',direction)
    put(out/'summary.json',dict(results=checks,files=tree(out),bindings=bind,contact=sha(K/'contact222.rs'),analysis=sha(K/'shadow222.py'),limits='Post hoc. Ignores intervening geometry, offset, raster depth, reflection, waves, temporal reconstruction and penumbra. Model intersection does not establish a hardware hit or the cause of a changed pixel.'))
    for r in checks:print(r['observed'],r['sun'],r['resolved_grid'],r['grid_hit_full'],r['grid_hit_843'],r['peak']['hit_843_m'])
if __name__=='__main__':main()
