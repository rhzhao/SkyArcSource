"""Independent CPU nearest-hit test on an explicit 320 m x 256 m source patch.
The hardware terrain index is not used to build or select a triangle.
"""
from base import *
XY=range(2848,3169,32)
ZZ=range(-3552,-3295,32)
def projection_data():
    src=G.parent
    lab=D/'work/labw2'
    for name in ('crates/sky-world/src/lib.rs','crates/sky-world/src/kovik.rs','crates/sky-world/src/plan.rs',
                 'crates/sky-world/src/relief.rs','graphics/src/apple/trace.rs','graphics/src/world/lighting.rs',
                 'fixtures/world/ocean-bed.bin','fixtures/world/plan.bin','graphics/assets/atlas148/grade.f32'):
        a=read(src/name);b=read(lab/name)
        if name=='graphics/src/apple/trace.rs':
            assert b.startswith(a+b'\nimpl Trace {\n    pub(super) fn inputs231(')
        else:assert a==b,name
    assert struct.unpack_from('<I',read(src/'fixtures/world/ocean-bed.bin'),8)[0]>0
    grid=np.frombuffer(read(G/'assets/atlas148/grade.f32','3c40e5345bd044e420cc09d62d087cc3f6be26abb7c9012a5cbfad0f8833720d'),'<f4').reshape(322,292,2)
    def pt(x,z):
        y=float(grid[(z+5536)//16,(x-64)//16,0])
        assert np.isfinite(y) and x>2600 and z<0
        return (float(x),y,float(z))
    key=[];tris=[]
    for z in ZZ[:-1]:
        for x in XY[:-1]:
            assert (x+32)**2+z**2<10240**2
            a,b,c,d=pt(x,z),pt(x,z+32),pt(x+32,z),pt(x+32,z+32)
            for side,t in enumerate(((a,b,c),(c,b,d))):
                if max(v[1] for v in t)<-9:continue
                key.append((x,z,side));tris.append(t)
    return key,np.array(tris,dtype='f8')
def intersect(patch,o,v):
    # Vectorized Moller-Trumbore, double precision, no back-face exclusion.
    key,tris=patch
    x,y,z=tris.transpose(1,0,2)
    e1=y-x;e2=z-x
    h=np.cross(v,e2);det=(e1*h).sum(1)
    ok=np.abs(det)>1.e-12
    off=o-x
    q=np.cross(off,e1)
    denom=np.where(ok,det,1.)
    u=(off*h).sum(1)/denom
    w=(q*v).sum(1)/denom
    t=(q*e2).sum(1)/denom
    take=np.flatnonzero(ok&(u>=0)&(w>=0)&(u+w<=1)&(t>=6.))
    assert len(take)>0
    j=take[t[take].argmin()]
    return key[j],float(t[j]),float(min(u[j],w[j],1-u[j]-w[j]))
def fval(r,key):return fhex(int(r[key],16))
def vec(r,key):return np.array([fval(r,key+'_'+axis) for axis in 'xyz'],dtype='f8')
def decimal(x):return '%.12g'%float(x)
def vec_str(a):return ' '.join(decimal(x) for x in a)
def evaluate():
    patch=projection_data()
    print('patch',len(patch[0]))
    points=defaultdict(list)
    events=csvrows(R/'repeat-events.csv')
    for r in csvrows(R/'repeat-records.csv'):
        if r['serial']=='558':points[int(r['x']),int(r['y'])].append(r)
    assert len(points)==37
    combined={(int(r['x']),int(r['y'])) for r in events if r['main_changed']==r['witness_changed']=='1'}
    assert len(combined)==8
    byplane=defaultdict(set)
    results=[];swaps=[]
    for (x,y),s in points.items():
        assert [r['rep'] for r in s]==list('0123')
        fixed=('key','page','tri0','mat','glass','mainZ','exposure','bound','start_x','start_z','first','ordered',
               'terrain','first_depth','ordered_depth')
        assert all(len({r[h] for r in s})==1 for h in fixed)
        assert all(r['mat']=='32' and r['glass']=='1' and int(r['key'],16)>>31==1 for r in s)
        assert all(r['first']==r['ordered']=='80000000' and int(r['terrain'],16)>>30==1 for r in s)
        a=s[0];b=next(r for r in s if any(r[k]!=a[k] for k in FIELDS))
        changed=(x,y) in combined
        if changed:
            assert b['rep']=='3' and a['bgra']!=b['bgra']
            assert len({tuple(r[k] for k in FIELDS+['bgra']) for r in s[:3]})==1
        local=[]
        for r in s:
            o=vec(r,'start');v=vec(r,'dir')
            plane,d,w=intersect(patch,o,v)
            local.append(plane)
            ox,oz,side=plane
            byplane[plane].add(r['terrain'])
            depth=fval(r,'terrain_d')
            residual=d-depth
            word_gap=int(F(d).view('<u4'))-int(r['terrain_d'],16)
            end=o+v*d
            results.append(dict(x=x,y=y,changed=int(changed),rep=r['rep'],receiver_key=r['key'],
                terrain_flags_id1=r['terrain'],cell_x=ox,cell_z=oz,half=side,recorded_distance_m=depth,
                computed_distance_m=decimal(d),signed_m=decimal(residual),signed_F32_steps=word_gap,
                min_weight=decimal(w),point_xyz=vec_str(end)))
        assert len(set(local))==1
        o0=vec(a,'start');o1=vec(b,'start')
        v0=vec(a,'dir');v1=vec(b,'dir')
        trials=[intersect(patch,o,v) for o,v in [(o0,v0),(o1,v0),(o0,v1),(o1,v1)]]
        assert all(k==local[0] for k,d,w in trials)
        d0,do,dv,d1=[f[1] for f in trials]
        dh=fval(b,'terrain_d')-fval(a,'terrain_d')
        dist=float(np.linalg.norm((o1+v1*d1)-(o0+v0*d0)))
        deg=np.degrees(np.arctan2(np.linalg.norm(np.cross(v0,v1)),np.dot(v0,v1)))
        cc=np.frombuffer(bytes.fromhex(b['bgra']),'u1').astype('i2')-np.frombuffer(bytes.fromhex(a['bgra']),'u1')
        assert int(max(abs(cc)))==int(changed)
        swaps.append(dict(x=x,y=y,changed=int(changed),base=a['rep'],other=b['rep'],receiver_key=a['key'],
                x1_address=a['x1_key'],raw_start_y_base=a['start_y'],raw_start_y_other=b['start_y'],
                start_y_F32_steps=int(b['start_y'],16)-int(a['start_y'],16),
                angle_degrees=decimal(deg),start_y_delta_m=decimal(o1[1]-o0[1]),exposure=a['exposure'],
                mainZ=a['mainZ'],terrain_flags_id1=a['terrain'],recorded_delta_m=decimal(dh),CPU_start_only_m=decimal(do-d0),
                CPU_direction_only_m=decimal(dv-d0),CPU_both_m=decimal(d1-d0),interaction_m=decimal(d1-do-dv+d0),
                endpoint_shift_m=decimal(dist),dR=int(cc[2]),dG=int(cc[1]),dB=int(cc[0]),dA=int(cc[3])))
    assert all(len(k)==1 for k in byplane.values())
    def stats(flag):
        r=[x for x in results if x['changed']==flag]
        p=[x for x in swaps if x['changed']==flag]
        def val(key):return [abs(float(v[key])) for v in p]
        data=dict(positions=len(p),samples=len(r),max_depth_abs_steps=max(abs(x['signed_F32_steps']) for x in r),
              max_depth_abs_m=max(abs(float(x['signed_m'])) for x in r),min_barycentric_weight=min(float(x['min_weight']) for x in r),
              start_only_max_m=max(val('CPU_start_only_m')),direction_only_min_m=min(val('CPU_direction_only_m')),
              direction_only_max_m=max(val('CPU_direction_only_m')),angle_min_deg=min(val('angle_degrees')),
              angle_max_deg=max(val('angle_degrees')),endpoint_min_m=min(val('endpoint_shift_m')),
              endpoint_max_m=max(val('endpoint_shift_m')),observed_distance_abs_min_m=min(val('recorded_delta_m')),
              observed_distance_abs_max_m=max(val('recorded_delta_m')),
              max_dir_only_vs_recorded_m=max(abs(float(v['recorded_delta_m'])-float(v['CPU_direction_only_m'])) for v in p))
        return data
    triangle_data=[]
    for k in sorted(byplane):
        arr=patch[1][patch[0].index(k)]
        triangle_data.append(dict(cell_x=k[0],cell_z=k[1],half=k[2],observed_terrain_word=next(iter(byplane[k])),
            a=vec_str(arr[0]),b=vec_str(arr[1]),c=vec_str(arr[2])))
    report=dict(changed=stats(1),unchanged=stats(0),triangles=len(patch[0]))
    print(report)
    if '--trial' in sys.argv:return
    publish('relief_local.csv',results)
    publish('relief_swaps.csv',swaps)
    publish('relief_triangles.csv',triangle_data)
    finish('relief.json',report)
if __name__=='__main__':evaluate()
