"""Field accounting and destructive controls on preexisting CPU/hardware data.
No new shader and no candidate. This is not a hardware interpolation model.
"""
from auditlib import *
from coverage import selection, screen, raster, edge, visible
import re
F=np.float32

def closure():
    s=check_f()
    functions={}
    for m in re.finditer(r'^(?:inline |__attribute__\(\(noinline\)\) )?[\w:]+ (\w+)\(\n',s,re.M):
        functions[m[1]]=s[m.start():s.index('\n}',m.start())+2]
    todo=['f1_landscape']
    seen=set()
    while todo:
        k=todo.pop()
        if k in seen:continue
        seen.add(k)
        todo.extend(fn for fn in re.findall(r'\b(\w+)\(',functions[k]) if fn in functions)
    code='\n'.join(functions[k] for k in sorted(seen))
    assert not re.search(r'\.clip\b',code)
    grad=[(k,line.strip()) for k in sorted(seen) for line in functions[k].splitlines()
          if re.search(r'metal::(dfdx|dfdy|fwidth)\(',line)]
    assert {g[0] for g in grad}=={'hills','district_normal','f1_landscape'} and len(grad)==4
    samples=[line for line in code.splitlines() if '.sample(' in line]
    assert all('metal::level(' in line for line in samples)
    compare=[(k,line.strip()) for k in sorted(seen) for line in functions[k].splitlines() if '.sample_compare(' in line]
    checks=['f_2.part = 3.5;', 'p_71 - _e390.xyz','metal::float2(_e433, 0.0)',
            's_22.local + (_e5.xyz + _e9.xyz)','metal::length(s_22.p - _e27.xyz)',
            'float footprint_1 = metal::max(0.01, metal::length(_e54));']
    assert all(mark in s for mark in checks)
    return dict(textual_function_count=len(seen),derivatives=grad,explicit_level_samples=len(samples),sample_compare=compare,
                source_checks=checks,consumes_surface_clip=False)

def bits(x):
    return [f'{a:08x}' for a in np.ascontiguousarray(x,dtype='<f4').view('<u4').reshape(-1)]
def mismatch(a,b):
    assert a.shape==b.shape and a.dtype==b.dtype==np.float32
    return (a.view('<u4')!=b.view('<u4')).reshape(len(a),-1).any(1)
def predicates(raw):
    # Exact tests in the old R2 diagnostic for the selected tag domain.
    assert np.isin(np.rint(raw),[0,33,40,43]).all()
    return np.select([raw==0,raw==33,raw==40,raw==43,(raw>=38)&(raw<=45)],[0,33,40,43,100],default=-1).astype('<i4')
def record_change(a,b,pixels,keys):
    bad=mismatch(a,b)
    i=np.flatnonzero(bad)
    item=dict(changed=len(i),max_abs=float(np.max(np.abs(a-b))))
    if len(i):
        at=i[0]
        item['example']=dict(x=int(pixels[at]%W+X0),y=int(pixels[at]//W+Y0),key=f'{keys[at]:08x}',
                             reference=bits(a[at]),lossy=bits(b[at]))
    return item

def direct_proxy():
    read(X/'r2/probe.metal')
    a=readback('direct0','record')
    b=readback('direct0','detail')
    d=readback('direct0','depth')
    assert a.tobytes()==readback('direct1','record').tobytes()
    assert b.tobytes()==readback('direct1','detail').tobytes()
    assert d.tobytes()==readback('direct1','depth').tobytes()
    retained=readback('retain','record')
    assert np.array_equal(retained[:,0],a[:,0])
    assert b.tobytes()==readback('retain','detail').tobytes() and d.tobytes()==readback('retain','depth').tobytes()
    assert retained.tobytes()==readback('record16','record').tobytes()
    assert readback('record16','depth').tobytes()==d.tobytes()
    s=sample()
    key=source(s['page'],s['first'])
    pixels=np.flatnonzero(a[:,0]!=0)
    ids=a[pixels,0]
    tid=np.searchsorted(key,ids)
    assert np.array_equal(key[tid],ids)
    src=s['paint'][tid,0]
    direct=np.column_stack((a[pixels,1:],b[pixels,0])).view('<f4')
    assert src.tobytes()==direct.tobytes()
    assert np.array_equal(predicates(direct[:,3]),b[pixels,2].view('<i4'))
    assert np.array_equal(b[pixels,3],d[pixels])
    stats=dict(pixels=len(pixels),hardware_direct_paint_diff_from_first_vertex=0,
               hardware_direct_repeat_differences=0,retain_key_raw_route_depth_differences=0,
               retained_rgb_tested=False)
    for kind in ['bc3','bc2']:
        r=readback(kind,'record')
        g=readback(kind,'detail')
        dep=readback(kind,'depth')
        assert np.array_equal(r[:,0],a[:,0]) and dep.tobytes()==d.tobytes()
        v=np.column_stack((r[pixels,1:],g[pixels,0])).view('<f4')
        assert np.array_equal(predicates(v[:,3]),g[pixels,2].view('<i4'))
        branch=g[pixels,2]!=b[pixels,2]
        rgb=mismatch(direct[:,:3],v[:,:3])
        raw=mismatch(direct[:,3],v[:,3])
        z=g[pixels,3]!=b[pixels,3]
        assert np.array_equal(branch,raw) and np.array_equal(g[:,1],b[:,1])
        u=(642-Y0)*W+748-X0
        assert (r[u]==a[u]).all() and g[u,3]==b[u,3]==d[u] and b[u,0]==0x42200000 and g[u,0]==0x42200001
        assert b[u,2]==40 and g[u,2]==100
        stats[kind]=dict(rgb=int(rgb.sum()),paint_w=int(raw.sum()),branch=int(branch.sum()),
                         integer_material=0,depth_D32=0,frag_vs_estimated_z=int(z.sum()),
                         rgb_only_with_raw_and_z_equal=int((rgb&~raw&~z).sum()),
                         raw_only_with_rgb_and_z_equal=int((raw&~rgb&~z).sum()),
                         rgb_or_raw=int((raw|rgb).sum()),witness_748_642=dict(key_hex=f'{a[u,0]:08x}',
                         hardware=f'{b[u,0]:08x}',recovered=f'{g[u,0]:08x}',retained_z=f'{d[u]:08x}'))
    return stats

def interpolate(bc,w,val):
    weight=bc/w
    d=(weight[:,0]+weight[:,1])+weight[:,2]
    assert (d>0).all()
    p=weight[:,:,None]*val
    return ((p[:,0]+p[:,1])+p[:,2])/d[:,None]
def normal_fp(local,dx,dy):
    n=np.cross(dy,dx)
    n/=np.sqrt(np.maximum(F(1e-18),(n*n).sum(axis=1)))[:,None]
    n=np.where(((n*local).sum(axis=1)>0)[:,None],-n,n)
    u=np.abs(dx)+np.abs(dy)
    return n,np.maximum(F(.01),np.sqrt((u*u).sum(axis=1)))
def norm(a):
    return np.sqrt(np.sum(a*a,1))
def cpu_payload():
    keys,q,s=selection()
    tri,origin,eye,vp=geometry()
    t,p,z=raster(q,True)
    win,d=visible(t,p,z)
    pix=np.flatnonzero(win>=0)
    chosen=win[pix]
    ids=keys[chosen]
    pkeys=np.zeros(NS,'<u4')
    pkeys[pix]=ids
    # Verify that this test is on the original-F CPU selected window, not the older camera.
    through=gzip.decompress(read(R/'pixels.csv.gz')).decode()
    table=list(csv.DictReader(io.StringIO(through)))
    actual=np.array([int(r['snap_selected_key_hex'],16) for r in table],'<u4')
    in_full=np.array([int(r['snap_all_key_hex'],16) for r in table],'<u4')
    assert np.array_equal(pkeys,actual)
    same=in_full[pix]==ids
    corners=np.rint(screen(q[chosen])[:,:,:2]*256.)/256.
    a,b,c=corners[:,0],corners[:,1],corners[:,2]
    area=edge(a,b,c)
    x,y=pix%W+X0,pix//W+Y0
    def bary(ax,ay):
        pt=np.stack((ax+.5,ay+.5),1)
        return (np.stack((edge(b,c,pt),edge(c,a,pt),edge(a,b,pt)),1)/area[:,None]).astype('<f4')
    bc=bary(x,y)
    w=q[chosen,:,3]
    pv=tri[chosen,:,3:6]
    lv=pv-eye
    p=interpolate(bc,w,pv)
    local=interpolate(bc,w,lv)
    vertex=s['paint'][chosen+1]
    paint=interpolate(bc,w,vertex)
    raw=paint[:,3]
    assert (vertex==vertex[:,:1]).all()
    across=interpolate(bary(x^1,y),w,lv)
    down=interpolate(bary(x,y^1),w,lv)
    sx=np.where(x&1,F(-1),F(1))[:,None]
    sy=np.where(y&1,F(-1),F(1))[:,None]
    dx=(across-local)*sx;dy=(down-local)*sy
    n,fp=normal_fp(local,dx,dy)
    # Negative control. Substituting the resolved neighbour samples mixes sources.
    # If a neighbour is absent use the current centre, exposing that boundary too.
    vals=np.zeros((NS,3),'<f4')
    vals[pix]=local
    nx,ny=pix^1,pix^W
    rx=np.where((win[nx]>=0)[:,None],vals[nx],local)
    ry=np.where((win[ny]>=0)[:,None],vals[ny],local)
    ndx=(rx-local)*sx;ndy=(ry-local)*sy
    wrong_n,wrong_fp=normal_fp(local,ndx,ndy)
    changes={
        'relative_p_from_local_plus_eye':(p,local+eye),
        'local_from_relative_p_minus_eye':(local,p-eye),
        'distance_from_local':(norm(p-eye),norm(local)),
        'world_position_from_p_plus_origin':(local+(eye+origin),p+origin),
        'paint_rgb_from_first_vertex':(paint[:,:3],vertex[:,0,:3]),
        'raw_from_rint':(raw,np.rint(raw)),
        'neighbourhood_normal':(n,wrong_n),'neighbourhood_fp':(fp,wrong_fp),
        'fp16_paint':(paint,paint.astype('<f2').astype('<f4'))}
    report={}
    for k,(left,right) in changes.items():
        report[k]=record_change(left,right,pix,ids)
        report[k]['within_same_full_facade_source']=int((mismatch(left,right)&same).sum())
    branch=predicates(raw)!=predicates(np.rint(raw))
    report['branch_after_rint']=dict(changed=int(branch.sum()),within_same_full_facade_source=int((branch&same).sum()))
    report['helper_source']=dict(at_least_one_other_source=int(((win[nx]!=chosen)|(win[ny]!=chosen)).sum()),
                                 missing_at_least_one_neighbour=int(((win[nx]<0)|(win[ny]<0)).sum()),
                                 derivative_changed=int((mismatch(dx,ndx)|mismatch(dy,ndy)).sum()))
    # Plain field copy only. A byte count does not prove a Metal stage split equivalent.
    fields=np.column_stack((p,local,paint,n,fp))
    assert fields.dtype==np.float32 and fields.shape==(9781,14)
    words=np.column_stack((ids,fields.view('<u4')))
    assert len(words.tobytes())==60*len(pix)
    copy=np.frombuffer(words.tobytes(),'<u4').reshape(len(pix),15)
    assert np.array_equal(copy[:,0],ids) and copy[:,1:].tobytes()==fields.tobytes()
    return dict(selected=len(pix),same_full_source=int(same.sum()),field_count=14,copy_differences=0,
                fields_and_key_sha256=sha(words.tobytes()),tests=report)

def sizes():
    terms={'source_key':4,'raw_paint_w':4,'paint_rgb':12,'p':12,'local':12,
           'resolved_normal':12,'footprint':4,'raw_normal':12,'occlusion':8,'barycentric_3':12}
    tests={'key_and_raw':['source_key','raw_paint_w'],
           'withdrawn_record_and_raw':['source_key','barycentric_3','raw_paint_w'],
           'key_and_paint':['source_key','raw_paint_w','paint_rgb'],
           'resolved_fields':['p','local','raw_paint_w','paint_rgb','resolved_normal','footprint'],
           'resolved_fields_with_key':['source_key','p','local','raw_paint_w','paint_rgb','resolved_normal','footprint'],
           'all_interpolants_with_key':['source_key','p','local','raw_paint_w','paint_rgb','raw_normal','occlusion'],
           'all_interpolants_and_derived_with_key':list(terms)[:-1]}
    count={}
    for name,fields in tests.items():
        size=sum(terms[k] for k in fields)
        count[name]=dict(fields=fields,bytes_per_pixel=size,crop_128x96=size*NS,selected_9781=size*9781,
                         full_1536x1081=size*1536*1081,full_write_read_if_materialized=2*size*1536*1081)
    assert count['resolved_fields_with_key']['bytes_per_pixel']==60
    assert count['all_interpolants_and_derived_with_key']['bytes_per_pixel']==80
    return dict(terms=terms,logical_bytes=count)
if __name__=='__main__':
    done('payload.json',dict(frozen_F=closure(),hardware_proxy=direct_proxy(),cpu=cpu_payload(),storage=sizes()))
