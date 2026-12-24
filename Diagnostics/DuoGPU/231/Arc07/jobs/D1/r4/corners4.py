"""Independent sparse ray tests. No inference about Apple sample locations."""
from layers4 import *
def dot(a,b):return np.einsum('...i,...i->...',a,b)
class Pool:
    def __init__(self,sn,tris):
        # Pull the matrix directly from the captured Globals. Use the stored VP,
        # not its separately quantized companion inverse nor the R3 projection.
        p=blob('i02',sn,3,'globals');digest(p)
        m=np.fromfile(p,'<f4').reshape(48,4).astype('f8')
        vp=m[:4].T
        self.iv=np.linalg.inv(vp);self.near=vp[2,3]
        self.eye=self.iv[:3,2]*self.near
        xyz=np.array([h.t.xyz for h in tris],dtype='f8')
        is_world=np.array([h.t.kind not in RELATIVE for h in tris])
        xyz[is_world]-=m[21,:3]
        self.samples=tris
        a,b,c=np.moveaxis(xyz,1,0)
        self.e1=b-a;self.e2=c-a;self.delta=self.eye-a
        self.cross=np.cross(self.delta,self.e1)
        self.dist=dot(self.e2,self.cross)
        self.eye_err=float(np.linalg.norm(self.eye-m[20,:3]))
    def nearest(self,x,y):
        beam=np.array([2*(x+.5)/W-1,1-2*(y+.5)/H,0.,1.])
        d=np.einsum('ij,j->i',self.iv,beam)[:3]
        p=np.cross(d,self.e2)
        det=dot(self.e1,p)
        safe=det!=0
        inv=np.divide(1.,det,out=np.zeros_like(det),where=safe)
        u=dot(self.delta,p)*inv;v=dot(d,self.cross)*inv;t=self.dist*inv
        use=np.nonzero(safe&(u>=0.)&(v>=0.)&(u+v<=1.)&(t>=self.near))[0]
        return [(self.samples[i],t[i])for i in use[np.argsort(t[use],kind='stable')]]
def pools(sns,selected):
    groups=defaultdict(list)
    for label0 in ('facade','terrain','other','grove','surface'):
        for r in b.load_z(label0+'-tris.csv.z'):
            tid,s=nums(r,'id serial')
            if s not in sns:continue
            t=g.Triangle(label0,tid,s,r['kind'],*nums(r,'page draw0 first tag'),nums(r,'i0 i1 i2'),g.unpack(r),r['winding'],float(r['area']),int(r['clip_mask']))
            h=g.Hit(t,0,0.,0)
            if considered([h],s,selected):groups[s].append(h)
    return {s:Pool(s,v)for s,v in groups.items()}
def probes():
    guard()
    central=read('centers.csv')
    pool=pools({xy(r)[0]for r in central},active())
    trial=[];sensitivity=[];gaps=[]
    known=defaultdict(set)
    for r in read('layers.csv'):
        if r['role']in ('eligible','pre_alpha','moving_pose_unknown'):known[xy(r)].add(r['id'])
    for r in central:
        s,x,y=q=xy(r);family=r['family']
        scope=pool[s]
        refs=scope.nearest(x,y)
        f,d=refs[0]
        assert address(f)==r['model_first']
        observed=asf(int(r['stored_z_bits']));d_obs=scope.near/observed
        baseline={tri_id(h)for h,t in refs}
        other=next(((h,t)for h,t in refs if not glass(h) and veneer(h)),(None,None))
        nontown=next(((h,t)for h,t in refs if not veneer(h)),(None,None))
        secondary=refs[1]
        gaps.append((*q,family,label(f),scope.eye_err,len(scope.samples),len(baseline),len(baseline-known[q]),len(known[q]-baseline),
                     d,d_obs,d_obs-d,label(secondary[0]),secondary[1]-d_obs,label(other[0]),other[1]-d_obs if other[0] else '',
                     label(nontown[0]),nontown[1]-d_obs))
        for scale in (1/256,1/16,.25):
            total=same=samemat=unseen=0
            for dx,dy in itertools.product((-scale,scale),repeat=2):
                hits=scope.nearest(x+dx,y+dy)
                if not hits:
                    trial.append((*q,family,scale,dx,dy,'',0,0,0,''));continue
                h,z0=hits[0]
                total+=1
                a=int(f.t==h.t);b0=int(f.t.kind==h.t.kind and tag(f)==tag(h))
                new=int(tri_id(h)not in baseline)
                same+=a;samemat+=b0;unseen+=new
                trial.append((*q,family,scale,dx,dy,label(h),a,b0,new,z0-d))
            sensitivity.append((*q,family,scale,total,same,samemat,unseen))
    table('cross_rays.csv','serial x y family nearest eye_inversion_error_m pool_size counted additional_layers missing_layers axial_f64_m recorded_m recorded_minus_f64_m next next_minus_recorded_m non_glass_label non_glass_minus_recorded_m first_non_facade non_facade_minus_recorded_m',gaps)
    table('corners.csv','serial x y family shift dx dy nearest same_primitive same_kind_and_tag absent_from_center axial_minus_center_m',trial)
    table('sensitivity.csv','serial x y family shift tested4 same_primitive same_kind_and_tag absent_from_center',sensitivity)
    print('pool layer discrepancies',sum(x[8]for x in gaps),sum(x[9]for x in gaps),'frames',len(pool))
    print('corners',[(d,sum(a[5]for a in sensitivity if a[4]==d),sum(a[6]for a in sensitivity if a[4]==d),sum(a[7]for a in sensitivity if a[4]==d))for d in (1/256,1/16,.25)])
    store('corners.sha256')
if __name__=='__main__':probes()
