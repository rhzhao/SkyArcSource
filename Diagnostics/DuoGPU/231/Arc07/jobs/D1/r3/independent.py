"""Second numerical path. Ray/triangle solve on original world-space f32 vertices promoted to f64."""
from registration import *
def solve(v,q,h):
    o,d,n=ray(v,q)
    a,b,c=np.asarray(h.t.xyz)
    # Relative vertices occur only in aircraft and foliage records and are excluded from this check.
    assert h.t.kind not in ('wild','avenue','air','air_bind','outfit','canopy')
    # O+tD = A+u(B-A)+v(C-A)
    t,u,w=np.linalg.solve(np.column_stack((d,a-b,a-c)),a-o)
    bary=np.array([1.-u-w,u,w])
    p=o+t*d
    residual=max(abs(p-(a+u*(b-a)+w*(c-a))))
    inside=bool(t>=n and min(bary)>=0)
    return t,bary,n/t,inside,residual
def edge(v,q,h):
    origin,inv,near=v[q[0]]
    m=np.linalg.inv(inv)
    vs=np.column_stack((np.asarray(h.t.xyz)-origin,np.ones(3)))@m.T
    if np.any(vs[:,3]<=0):return None
    xy=vs[:,:2]/vs[:,3,None]*np.array([W/2,-H/2])+np.array([W/2,H/2])
    pts=np.array(q[1:])+0.5
    s=np.roll(xy,-1,axis=0)-xy;v=pts-xy
    det=np.abs(s[:,0]*v[:,1]-s[:,1]*v[:,0])
    return np.min(det/np.linalg.norm(s,axis=1)),np.min(det/np.sum(abs(s),axis=1))
def run():
    guard()
    cover=take()[0];active=active_tiles();view=rays()
    rows=[];summary=[];centers=read('points.csv')
    for r in centers:
        q=xy(r)
        layers=[h for h in chosen(cover[q],q[0],active)if ground(h)or veneer(h)or h.t.kind.startswith('fused')]
        k=layers[0];solved=[]
        for idx,h in enumerate(layers):
            t,b,z64,inside,maxerr=solve(view,q,h)
            e=edge(view,q,h)
            ulp=asu(z64)-h.z
            rows.append((*q,idx,tri_id(h),address(h),int(inside),t,*b,z64,z(h),ulp,maxerr,*(e if e else ('',''))))
            if inside:solved.append((t,idx,h))
        assert solved
        solved.sort()
        first64=solved[0][2]
        t,b,z64,inside,err=solve(view,q,k)
        e=edge(view,q,k)
        shifts=[]
        for delta in [1/256.,1/16.,.25]:
            shifts.append(sum(solve(view,(q[0],q[1]+di,q[2]+dj),k)[3]for di,dj in itertools.product((-delta,delta),repeat=2)))
        summary.append((*q,r['class'],address(k),address(first64),int(k!=first64),len(layers)-len(solved),min(b),*(e if e else ('','')),*shifts,
                         solved[1][0]-solved[0][0] if len(solved)>1 else ''))
    table('solve.csv','serial x y rank id geometry inside axial_m wa wb wc z64 z32 depth64_minus32_ulp residual_m screen_margin perpendicular_square_radius',rows)
    table('ray_check.csv','serial x y class model_first first64 changed recorded_misses min_bc frame_margin_px square_radius_px kept4_1over256 kept4_1over16 kept4_quarter first_two_axial_gap_m',summary)
    # Match X1's existing sample owner IDs. No claim about X1 hardware execution.
    rp=X/'evidence/pixel-evidence.npz';sp=X/'sample.npz'
    for p in (rp,sp,X/'fixture.py'):digest(p)
    with np.load(rp,allow_pickle=False)as a:owner=a['owner']
    with np.load(sp,allow_pickle=False)as a:tid=a['tid']
    mismatch=0
    for r in read('roi325.csv'):
        x,y=nums(r,'x y');i=int(owner[y-640,x-704])
        pred=int(r['x1_top_tid']or 0)
        mismatch+=int(pred!=(0 if i<0 else int(tid[i])))
    assert mismatch==0,mismatch
    print('recorded opaque layers',len(rows),'misses',sum(1 for r in rows if not r[6]),'largest xyz reconstruction residual',max(r[14]for r in rows),'m')
    print('nearest changes',sum(r[6]for r in summary),'of',len(summary),'X1 owner disagreements',mismatch)
    print('quarter sample survival by class',Counter((r[3],r[13])for r in summary))
    store('independent.sha256')
if __name__=='__main__':run()
