"""All first and alternative covering surfaces, depth residuals, and sparse discrepancies."""
from focus5 import *
def log(source):
    guard();stage=A/source
    c=lookup('surface.csv')
    examples={xy(r)for r in read(stage/'formal_examples.csv')if r['run']=='obs2-W'}
    qc=set(c)|examples
    # Include every compact full-resolution counterexample already present in sparse observations.
    for r in read('sparse.csv'):
        if r['run']=='obs2-W'and r['state']not in ('same','zero_expected_no_facade'):qc.add(xy(r))
    sel=defaultdict(set)
    for r in read('active.csv'):sel[int(r['serial'])].add(int(r['tile']))
    raw0,raw1=geo.coverage()
    cam=g.rays()
    pairs={xy(r):[] for r in read('paired.csv')}
    for r in read('paired.csv'):
        if r['event']or r['family']:
            k=(r['run'],int(r['mainZ_bits']))
            if k not in pairs[xy(r)]:pairs[xy(r)].append(k)
    complete=[];recon=[];sparse=[];counts=[]
    pk=defaultdict(dict)
    for r in read('sparse.csv'):
        if r['run']=='obs2-W':pk[xy(r)]=r
    for q in sorted(qc):
        s,x,y=q;zs=pairs.get(q,[])
        if not zs:
            p=data('obs2-W',s,0,'mainZ')
            zs=[('obs2-W',int(np.memmap(p,'<u4','r').reshape(H,W)[y,x]))]
        for run,bits in zs:
            z0=cam[s][2]/g.asf(bits)if bits else 0
            for mode,raw in enumerate((raw0,raw1)):
                hits=geo.considered(raw[q],s,sel)
                h=g.first(hits)
                f=geo.lookup(hits,{'facade'})
                nt=g.first([k for k in hits if k.t.kind not in geo.LEAVES])
                nearest=min(hits,key=lambda a:abs(a.z-bits))if hits else None
                def info(t):
                    return (geo.label(t),bits-t.z,z0-cam[s][2]/g.z(t))if t else ('','','')
                if q in c:
                    counts.append((run,*q,mode,z0,*info(h),*info(nt),*info(nearest),*info(f),sum(r.t.kind in geo.LEAVES for r in hits),len(hits)))
                    for j,a in enumerate(raw[q]):
                        reason=geo.reason(a,s,sel)
                        if reason in ('eligible','pre_alpha','moving_pose_unknown'):
                            try:
                                d,bary,z,inside,e=geo.world_ray(cam,q,a)
                            except np.linalg.LinAlgError:inside='';e=''
                        else:inside='';e=''
                        complete.append((run,*q,mode,j,geo.label(a),reason,a.z,a.edge,a.t.area,a.t.winding,a.t.clip,geo.slope(a.t),cam[s][2]/g.z(a),bits-a.z,z0-cam[s][2]/g.z(a),inside,e))
                if run=='obs2-W'and mode==0 and (q in examples or q not in c):
                    d=pk[q];snap=geo.considered(raw1[q],s,sel);sf=geo.lookup(snap,{'facade'})
                    sparse.append((*q,int(q in examples),d['state'],d['actual'],address(addr(f)),address(addr(sf)),geo.label(h),geo.label(g.first(snap)),geo.label(nt),geo.label(nearest),bits-h.z if h else'',bits-nearest.z if nearest else'',h.edge if h else'',f.edge if f else''))
    table('layers.csv','run serial x y mode rank address status depth_bits edge_px area_px2 winding clip tilt_deg axial_m mainZ_minus_layer_ulp axial_delta_m solve_inside residual_m',complete)
    table('depth.csv','run serial x y mode main_axial_m first gap_ulp delta_m non_tree non_tree_gap_ulp non_tree_delta_m closest_depth closest_gap_ulp closest_delta_m nearest_facade facade_gap_ulp facade_delta_m foliage_layers layers',counts)
    table('counter.csv','serial x y selected_sample state actual model_facing snap_facing first snapped non_tree nearest_depth gap_ulp best_gap_ulp margin_px facade_margin_px',sparse)
    print('logged all focus layers',len(complete),'sensitivity and negative controls',len(sparse))
if __name__=='__main__':log(sys.argv[1])
