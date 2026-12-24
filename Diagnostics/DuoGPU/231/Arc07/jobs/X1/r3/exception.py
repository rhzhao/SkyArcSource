"""Post-hoc, fixed-coordinate sensitivity test for the xscene-01 extra difference.
The hardware output is a colour buffer. All triangle IDs and plane data are CPU diagnostics.
"""
from auditlib import *
from coverage import geometry_all, selection, screen, edge, visible, projection, raster
XY=(737,674)
P=np.array(XY)+.5
I=(XY[1]-Y0)*W+XY[0]-X0
A,B,C,E=0x0f0676b3,0x0f01cb2f,0x0f0676af,0x12033d93
def hx(x):return f'{x:08x}'
def zbits(v):return int(np.float32(v).view('<u4'))
def arraysize(a):return int(np.sum(a))
def locked_window():
    # The frozen v1 harness, not any later mutable scene checkout.
    pins={name:val for val,name in (l.split('  ',1) for l in read(MAC/'xscene-01.sha256').decode().splitlines())}
    def get(name):
        return read(D/name,pins[name])
    host=get('tools/xscene/v1/pilot.rs').decode()
    for substring in ['assert_eq!(blob,&r[8..]);','id==word(r,k+2)','first==lo+word(r,6)*3',
                      'e.set_scissor_rect(MTLScissorRect{x,y,width:w,height:h});','assert_eq!(sums,(6341445,7,43871));']:
        assert substring in host
    get('maclab/xscene.md')
    for name in ('vertices.bin','faces.bin','camera.f32','draws.csv'):
        get('jobs/X1/r3/'+name)
    scene=lambda n:get('maclab/xscene-01/'+n)
    actual=list(csv.DictReader(io.StringIO(scene('draws.csv').decode())))
    ref=rows(R/'draws.csv')
    assert len(actual)==len(ref)==36
    assert all(a['alternate']=='0' and all(a[n]==r[n] for n in ('page','first_index','end_index','index_bytes')) for a,r in zip(actual,ref))
    g=np.frombuffer(scene('globals.bin'),'<f4')
    # Globals begins with five 4x4 matrices, then float4 eye and float4 origin.
    assert np.r_[g[84:87],g[80:83],g[:16]].tobytes()==(R/'camera.f32').read_bytes()
    pilot=list(csv.DictReader(io.StringIO(scene('pilot.csv').decode())))
    assert len(pilot)==12 and all(r['invalid_alpha']=='0' and r['bytes']=='49152' for r in pilot)
    output={}
    for geom in ('full','select'):
        buffers=[scene(f'{geom}-{step}.bgra') for step in ('A1','B','C','D','A2')]
        assert len(set(buffers))==1 and not any(scene(f'{geom}-N.bgra'))
        output[geom]=np.frombuffer(buffers[0],'u1').reshape(NS,4)
    full=output['full'];sub=output['select']
    changed=(full!=sub).any(1)
    assert changed.sum()==3392 and changed[I]
    shader=check_f()
    frag=shader[shader.index('fragment facade_fsOutput facade_fs('):].split('\n}',1)[0]
    vert=shader[shader.index('vertex facade_vsOutput facade_vs('):].split('\n}',1)[0]
    assert 'primitive_id' not in frag and 'primitive_id' not in vert
    return full,sub,changed

def test_models(q,dedupe):
    # One controlled change at a time. All variants use the same clip words,
    # order, pixel sample, depth rule and unmodified z/w at the vertices.
    base=screen(q)
    xy=base[:,:,:2]
    f32_nearest=xy.astype('<f4').astype('<f8')
    ndc=q[:,:,:2]/q[:,:,3,None]
    step=(np.float32(1)+ndc*np.array([1,-1],'<f4'))*np.array([768.,540.5],'<f4')
    single=(np.array([768.,540.5])+ndc.astype('<f8')*np.array([768.,-540.5])).astype('<f4')
    isolated=xy.copy()
    isolated[dedupe,1]=f32_nearest[dedupe,1]
    return {
       'fp64':xy,
       'screen_to_fp32':f32_nearest,
       'ndc32_muladd_once':single.astype('<f8'),
       'ndc32_separate':step.astype('<f8'),
       'only_shared_endpoint_y':isolated}

def raster_fixed(xy,z_over_w):
    # Signed integer edge tests in 1/256 pixel units. Independent of the
    # floating point edge functions used to obtain the original crop report.
    v=np.rint(xy*256.).astype('<i8')
    lo=np.maximum((v.min(1)-128+255)//256,[X0,Y0])
    hi=np.minimum((v.max(1)-128)//256,[X0+W-1,Y0+H-1])
    size=np.maximum(hi+1-lo,0)
    n=size.prod(axis=1)
    t=np.repeat(np.arange(len(v),dtype='i4'),n)
    rank=np.arange(len(t))-(np.cumsum(n)-n)[t]
    x=lo[t,0]+rank%size[t,0]
    y=lo[t,1]+rank//size[t,0]
    p=np.stack((x*256+128,y*256+128),1)
    u=v[t]
    area=edge(u[:,0],u[:,1],u[:,2])
    e=np.stack([edge(u[:,a],u[:,b],p) for a,b in ((1,2),(2,0),(0,1))],1)
    sign=np.sign(area)
    side=(u[:,[2,0,1]]-u[:,[1,2,0]])*sign[:,None,None]
    top=(side[:,:,1]<0)|((side[:,:,1]==0)&(side[:,:,0]>0))
    positive=e*sign[:,None]
    ok=(area!=0)&(((positive>0)|((positive==0)&top)).all(1))
    t=t[ok]
    weighted=e[ok]*z_over_w[t]
    depth=(((weighted[:,0]+weighted[:,1])+weighted[:,2])/area[ok]).astype('<f4')
    pixel=(y[ok]-Y0)*W+x[ok]-X0
    return t,pixel,depth

def resolve(m,keys,selected,t,p,z,changed,ref_all,ref_sub):
    win,dep=visible(t,p,z)
    take=selected[t]
    sw,sd=visible(t[take],p[take],z[take])
    assert np.all(win>=0)
    f=keys[win]
    s=np.where(sw>=0,keys[sw],0)
    delta=f!=s
    j=np.flatnonzero(p==I)
    j=j[np.lexsort((-t[j],-z[j]))]
    stack=[dict(key=hx(keys[t[r]]),depth=hx(zbits(z[r])),selected=bool(take[r])) for r in j]
    assert set(keys[t[j]].tolist())=={A,B,C,E}
    assert s[I]==A
    fa=f!=ref_all
    sa=s!=ref_sub
    cpu_disagreement=delta!=changed
    return dict(total_hits=len(t),full_source_changed_vs_snap256=arraysize(fa),
                selected_source_changed_vs_snap256=arraysize(sa),full_source_examples=triplet(fa),
                full_minus_selected_keys=arraysize(delta),colour_differences_without_key_change=arraysize(changed&~delta),
                key_changes_without_colour_difference=arraysize(delta&~changed),
                difference_mask_xor=arraysize(cpu_disagreement),mask_xor_examples=triplet(cpu_disagreement),
                full_source_sha256=sha(f.tobytes()),selected_source_sha256=sha(s.tobytes()),
                mask_sha256=sha(delta.astype('u1').tobytes()),stack=stack,
                full_key=hx(f[I]),selected_key=hx(s[I]),full_depth=hx(zbits(dep[I])),
                selected_depth=hx(zbits(sd[I])),gap_A_minus_B_ULP=zbits(z[j[np.flatnonzero(keys[t[j]]==A)[0]]])-zbits(z[j[np.flatnonzero(keys[t[j]]==B)[0]]]))

def plane(xy,z,pt=P):
    a,b,c=xy
    def det(u,v,w):
        return (v[0]-u[0])*(w[1]-u[1])-(v[1]-u[1])*(w[0]-u[0])
    area=det(a,b,c)
    assert area!=0.
    e=np.array([det(b,c,pt),det(c,a,pt),det(a,b,pt)])
    bary=e/area
    lengths=np.linalg.norm(xy[[2,0,1]]-xy[[1,2,0]],axis=1)
    signed=np.sign(area)*e/lengths
    slopes=np.array([((z[1]-z[0])*(c[1]-a[1])-(z[2]-z[0])*(b[1]-a[1]))/area,
                     ((b[0]-a[0])*(z[2]-z[0])-(c[0]-a[0])*(z[1]-z[0]))/area])
    val=float(np.sum(bary*z))
    return dict(centre_z=val,centre_depth_bits=hx(zbits(val)),depth_per_pixel_xy=slopes.tolist(),
                minimum_signed_edge_px=float(signed.min()),edge_signed_px=signed.tolist(),
                barycentric=bary.tolist(),area_pixels=float(abs(area)*.5))

def original_faces(m,q,indices,keys):
    # Decode all four centre contributors (including previously unselected
    # faces) and the nearest geometric non-contributor directly from 06.z.
    data=zlib.decompress(read(PACK,'4330ae19099b2827cf46577b6de808f6793a6c3e02531fb628192cfbaef204a3'))
    magic,nf,nv,ni=struct.unpack_from('<8sIII',data)
    at=20;pg=12;v=0;face=0
    seek={(int(m[j,0]),int(m[j,3])):j for j in indices}
    assert len(seek)==len(indices)
    draws=rows(R/'draws.csv')
    cam=np.frombuffer(read(R/'camera.f32'),'<f4')
    refs=np.frombuffer(read(R/'vertices.bin'),U)
    known={(int(r['page']),int(r['index'])):r['vertex'].tobytes() for r in refs}
    selected=np.frombuffer(read(R/'faces.bin'),'<u4').reshape(T,8)
    sk=source(selected[:,0],selected[:,1])
    result={}
    for root in range(1,nf+1):
        if v>=1000000:pg+=1;v=0;face=0
        face+=1
        n=data[at];material=data[at+2]
        if (pg,face) in seek:
            j=seek.pop((pg,face))
            p,first,tag,uid,draw,layer,a,b,c=map(int,m[j])
            assert layer==6 and tag==material and p==pg
            assert not (24<=tag<=27 or 54<=tag<=60)
            idx=np.array([a,b,c])-v
            assert idx.tolist() in [[0,1,2],[0,2,3]]
            assert idx.max()<n
            tint=np.array(list(data[at+3:at+6]),'<f4')/np.float32(255.)
            tint*=tint
            verts=np.zeros(3,V)
            verts['xyz']=np.frombuffer(data,'<f4',n*3,at+6).reshape(n,3)[idx]
            verts['nt'][:,3]=tag
            verts['u']=tint[0]
            verts['vw']=np.floor(tint[1:].astype('<f8')*1024+.5).astype('<i2')
            assert projection(verts['xyz']-cam[:3],cam[6:].reshape(4,4)).tobytes()==q[j].tobytes()
            seed=keys[j]
            row=np.flatnonzero(sk==seed)
            if len(row):
                assert all(known[(pg,i)]==vertex.tobytes() for i,vertex in zip([a,b,c],verts))
            cmd=draws[draw]
            lo=int(cmd['first_index'])
            assert int(cmd['index_bytes'])==4 and lo<=first<int(cmd['end_index']) and int(cmd['page'])==pg
            result[hx(seed)]=dict(page=p,face1=uid,source_face1_layer6=root,face_offset_uncompressed=at,face_vertices=n,
                triangle_slots=idx.tolist(),first=first,tri_indices=[a,b,c],vertex_byte_offsets=[24*i for i in (a,b,c)],
                tag=tag,draw0=draw,index_bytes=4,draw_first=lo,first_byte=first*4,primitive_id=(first-lo)//3,
                selected_tid1=int(row[0]+1) if len(row) else None,
                selected_draw_primitive_id=int(row[0]+1-int(cmd['first_tid1'])) if len(row) else None,
                world=verts['xyz'].tolist(),packed_24B_hex=[r.tobytes().hex() for r in verts],
                sha256_3x24=sha(verts.tobytes()),clip=q[j].tolist())
            if not seek:break
        at+=6+12*n+12*int(24<=material<=27)
        v+=n
    assert not seek
    assert result[hx(A)]['packed_24B_hex'][:2]==result[hx(C)]['packed_24B_hex'][2:0:-1]
    return result

def detail(m,q,keys,order,models):
    centres=screen(q)
    point=np.tile(P,(len(m),1))
    a,b,c=centres[:,0],centres[:,1],centres[:,2]
    area=edge(a,b,c)
    edges=np.stack([edge(b,c,point),edge(c,a,point),edge(a,b,point)],1)
    with np.errstate(divide='ignore',invalid='ignore'):
        distance=edges*np.sign(area)[:,None]/np.linalg.norm((centres[:,[2,0,1]]-centres[:,[1,2,0]])[:,:,:2],axis=2)
    signed=np.min(distance,1)
    nearest=np.argsort(-np.nan_to_num(signed,nan=-np.inf))[:5]
    assert set(keys[nearest[:4]].tolist())=={A,B,C,E} and signed[nearest[4]]<0
    idx=[order[k] for k in [A,B,C,E]]+[nearest[4]]
    faces=original_faces(m,q,idx,keys)
    pts={'unsnapped':centres[:,:,:2]}
    pts.update({name:np.rint(xy*256.)/256. for name,xy in models.items()})
    for j in idx:
        r=faces[hx(keys[j])]
        r['unsnapped_xy']=pts['unsnapped'][j].tolist()
        r['fixed_xy_fp64']=pts['fp64'][j].tolist()
        r['fixed_xy_screen32']=pts['screen_to_fp32'][j].tolist()
        r['planes']={name:plane(xy[j],centres[j,:,2]) for name,xy in pts.items()}
    # Minimum Euclidean movement of the sample on unquantized A and B
    # planes that places it at their intersection. This changes no input data.
    pa,pb=(faces[hx(k)]['planes']['unsnapped'] for k in (A,B))
    gap=pa['centre_z']-pb['centre_z']
    slope=np.subtract(pa['depth_per_pixel_xy'],pb['depth_per_pixel_xy'])
    off=-gap*slope/np.sum(slope*slope)
    inside=[plane(pts['unsnapped'][order[k]],centres[order[k],:,2],P+off) for k in (A,B)]
    assert min(a['minimum_signed_edge_px'] for a in inside)>0
    assert abs(inside[0]['centre_z']-inside[1]['centre_z'])<1e-17
    return faces,dict(closest_noncontributor_key=hx(keys[nearest[4]]),
        closest_noncontributor_signed_edge_px=float(signed[nearest[4]]),
        unsnapped_z_gap=gap,relative_slope_xy=slope.tolist(),depth_intersection_offset=off.tolist(),
        depth_intersection_distance_px=float(np.linalg.norm(off)),
        both_inside_at_depth_intersection=True,
        min_distance_A_B_to_edge_at_intersection_px=[a['minimum_signed_edge_px'] for a in inside],
        delta_z_at_y_minus_one_over_512=gap-float(slope[1])/512.)

def run():
    full,sub,changed=locked_window()
    read(FMSL)
    m,q,log=geometry_all()
    keys=source(m[:,0],m[:,1])
    selected_keys,qs,s=selection()
    selected=np.isin(keys,selected_keys)
    order={int(k):j for j,k in enumerate(keys)}
    # Use a single physical endpoint consistently across duplicated source vertices.
    point=q[order[A],0]
    alias=(q==point).all(2)
    models=test_models(q,alias)
    sc=screen(q)
    pix=list(csv.DictReader(io.StringIO(gzip.decompress(read(R/'pixels.csv.gz')).decode())))
    ref_all=np.array([int(r['snap_all_key_hex'],16) for r in pix],'<u4')
    ref_sub=np.array([int(r['snap_selected_key_hex'],16) for r in pix],'<u4')
    stats={}
    cases={'unsnapped':raster(q,False)}
    for name,xy in models.items():
        cases[name]=raster_fixed(xy,sc[:,:,2])
    for name,(t,p,z) in cases.items():
        stats[name]=resolve(m,keys,selected,t,p,z,changed,ref_all,ref_sub)
    assert stats['fp64']['full_source_changed_vs_snap256']==stats['fp64']['selected_source_changed_vs_snap256']==0
    for name in ('unsnapped','fp64','ndc32_separate'):
        assert stats[name]['full_minus_selected_keys']==3391 and stats[name]['mask_xor_examples']==[list(XY)]
    for name in ('screen_to_fp32','ndc32_muladd_once','only_shared_endpoint_y'):
        assert stats[name]['difference_mask_xor']==0 and stats[name]['full_key']==hx(B)
        assert stats[name]['full_source_changed_vs_snap256']==1 and stats[name]['selected_source_changed_vs_snap256']==0
    faces,geometry=detail(m,q,keys,order,models)
    target=faces[hx(A)]
    coord=target['unsnapped_xy'][0][1]
    nearest=float(np.float32(coord))
    assert nearest==674.498046875 and float(np.rint(nearest*256)/256)==674.5
    threshold=dict(screen_y=coord,nearest_f32=nearest,f32_spacing=float(np.spacing(np.float32(coord))),
                   abs_distance_to_midpoint_px=nearest-coord,occurrences=int(alias.sum()),
                   aliased_source_indices=sorted(set(m[:,6:9][alias].tolist())),
                   related_keys=[hx(k) for k in keys[alias.any(1)]],
                   unsnapped_to_grid=float(np.rint(coord*256)/256),f32_to_grid=float(np.rint(nearest*256)/256))
    bc=readback('retain','record')[I]
    original=readback('direct0','detail')[I]
    alt=readback('bc3','detail')[I]
    assert bc[0]==A and np.array_equal(original[:3],alt[:3])
    bary=bc[1:].view('<f4')
    r2proxy=dict(key=hx(bc[0]),original_depth=hx(readback('direct0','depth')[I]),
                 raw=hx(original[0]),proxy_branch=int(original[2]),bary=bary.tolist(),
                 max_abs_bc_difference={name:float(np.abs(np.subtract(plane_data['barycentric'],bary)).max())
                                        for name,plane_data in target['planes'].items()})
    neighbourhood=[]
    for y in range(XY[1]-1,XY[1]+2):
        for x in range(XY[0]-1,XY[0]+2):
            i=(y-Y0)*W+x-X0
            neighbourhood.append(dict(x=x,y=y,same_quad=(x//2==XY[0]//2 and y//2==XY[1]//2),
                CPU_unsnapped_full=pix[i]['all_key_hex'],CPU_unsnapped_selected=pix[i]['selected_key_hex'],
                full_BGRA=full[i].tolist(),select_BGRA=sub[i].tolist()))
    stats_out=dict(pixel=XY,window_linear_index0=I,byte_offset=I*4,observed_BGRA=dict(full=full[I].tolist(),
        selected=sub[I].tolist(),mask_sha256=sha(changed.astype('u1').tobytes()),changed_pixels=int(changed.sum()),
        repeat_and_B_C_D_mismatches=0),model_comparisons=stats,threshold=threshold,geometry=geometry,
        originals=faces,neighbourhood=neighbourhood,old_R2_proxy_reference=r2proxy,
        hardware_owner_or_RT_hit_identified=False)
    done('exception.json',stats_out)
if __name__=='__main__':run()
