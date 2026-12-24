"""Per-pixel coverage, contour, normal-source and two-read consistency checks for obs4-W 558."""
from focus5 import *
def unit(a):return a/np.linalg.norm(a)
def f32(a):return np.asarray(a,dtype='<f4')
def xyz_u(a):return tuple(f'{v:08x}'for v in f32(a).view('<u4'))
def normhyp(camera,q):
    # Conditional real-valued inverse, never a readback of local, point, or derivatives.
    o=q[2:5].view('<f4').astype('<f8');d=q[5:8].view('<f4').astype('<f8')
    p=o
    for _ in range(8):
        inc=unit(p-camera)
        n=unit(d-inc)
        p=o-0.11*n
    r=inc-2*np.dot(inc,n)*n
    return o,d,p,n,np.linalg.norm(d-r)
def distance(q,a,b):
    v=b-a;d=q-a
    return np.linalg.norm(d-v*np.clip(np.dot(d,v)/np.dot(v,v),0,1))
def quad(source):
    watch();freeze(M/'observe-repeat-lock.sha256',D,REPEAT)
    stage=A/source;run='obs4-W';s=558
    index=keyed(stage/'repeat_index.csv','serial rep')
    assert all(index[s,t]['run']==run for t in range(4))
    qc=[]
    for t in range(4):
        m={}
        for l in CAP+['mainZ','main','globals']:
            file=image(run,s,t,l)if l=='main'else data(run,s,t,l)
            assert digest(file)==index[s,t][l]
            if l=='globals':m[l]=np.fromfile(file,'<f4').reshape(48,4)
            else:m[l]=np.memmap(file,'u1'if l=='main'else'<u4','r').reshape(H,W,-1)
        qc.append(m)
    for t in range(4):
        assert np.array_equal(qc[t]['a'][:,:,0],qc[0]['a'][:,:,0])
        assert np.array_equal(qc[t]['mainZ'],qc[0]['mainZ'])
        for tag in INPUTS:assert index[s,t][tag]==index[s,0][tag]
    for t in (1,2):
        assert all(index[s,t][tag]==index[s,0][tag]for tag in CAP+PIC)
    base=qc[0]['a'][:,:,0]
    screen=np.frombuffer(zlib.decompress((stage/f'whole-{s}.z').read_bytes()),'<u4').reshape(H,W,4)
    probes=lookup('surface.csv')
    observations={xy(r):r for r in read('events.csv')if r['run']==run and int(r['serial'])==s}
    historic=set(lookup(stage/'points.csv'))
    changed={q for q,r in observations.items() if r['color']=='1'}
    trace={q for q,r in observations.items() if r['attachment']=='1'}
    assert changed<=trace and len(changed)==8 and len(trace)==37
    ids=sorted({int(probes[q]['first_index'])for q in changed})
    assert ids==[238392,238395,238440,238443]
    ids0={i:int(0x80000000|(32<<24)|(7<<19)|(i//3))for i in ids}
    target=np.isin(base,list(ids0.values()))
    yy,xx=np.nonzero(target)
    blocks=sorted({(x&~1,y&~1)for y,x in zip(yy.tolist(),xx.tolist())})
    views=g.rays();eye=qc[0]['globals'][20,:3].astype('<f8');origin=qc[0]['globals'][21,:3].astype('<f8');camera=origin+eye
    assert np.max(np.abs(camera-g.ray(views,(s,0,0))[0]))<1.e-4
    raw=surface_source({(0,7,i)for i in ids});entries={};srcpoints=[]
    for i in ids:
        verts=[]
        for k in range(3):
            v,packed,r=raw[0,7,i,k]
            assert all(a==b for a,b in zip(v[3:6],f32([0.6,-0.8,0.])))
            assert packed==(0,0,0)and v[-1]==3.5 and v[-2]==32.
            p=np.array(v[:3]);j=int(r['vertex'])
            rel=f32(p-origin);local=f32(rel-eye)
            clip=np.linalg.inv(views[s][1])@np.append(rel,1.)
            screen_center=clip[:2]/clip[3]*np.array([W/2,-H/2])+np.array([W/2,H/2])
            verts.append((j,p,screen_center))
            srcpoints.append((s,7,3,i,(i-170763)//3,i*4,k,j,*p,*rel,*local,*screen_center,*v[3:6],*packed,r['raw_le'],r['submitted_le']))
        entries[i]=verts
    pairs={};edge_rows=[]
    for i,j in zip(ids[::2],ids[1::2]):
        left,right=entries[i],entries[j]
        p,q=tuple(tuple(v[1])for v in left),tuple(tuple(v[1])for v in right)
        common={v[0]for v in left}&{v[0]for v in right}
        assert g.plane(p)==g.plane(q)and len(common)==2 and g.plane(p)[1]==0
        edges=Counter(tuple(sorted((a[0],b[0])))for f in (left,right)for a,b in zip(f,f[1:]+f[:1]))
        pt={r[0]:r[2]for r in left+right}
        world={r[0]:r[1]for r in left+right}
        inside=tuple(sorted(common));border=[k for k,v in edges.items()if v==1]
        assert len(border)==4 and edges[inside]==2
        for (u,v),n in sorted(edges.items()):
            edge_rows.append((s,7,i,j,u,v,'diagonal'if n==2 else'boundary',*pt[u],*pt[v],np.linalg.norm(pt[u]-pt[v]),np.linalg.norm(world[u]-world[v]),int(g.plane(p)==g.plane(q))))
        for k in (i,j):pairs[k]=(i,j,inside,border,pt)
    cells=[];lanes=[];seen=set();roll=defaultdict(Counter)
    for x,y in sorted(blocks,key=lambda r:(r[1],r[0])):
        z=[(s,x+i%2,y+i//2)for i in range(4)]
        keys=[int(base[b,a])for _,a,b in z];name=[dec(k)[1]for k in keys]
        matches=[k in ids0.values()for k in keys]
        within={j for j,k in zip(name,matches)if k}
        seed=next(iter(within));i,j=pairs[seed][:2]
        assert within<={i,j}
        same_group=len(within)==2
        if all(matches):group='diagonal'if same_group else'inside'
        elif same_group:group='diagonal_plus_other'
        else:group='other_edge'
        h=roll[(i,group)];h['blocks']+=1;h['target']+=sum(matches)
        def mask(k):return sum((q in k)<<m for m,q in enumerate(z))
        d=mask(changed);t=mask(trace);h['trace']+=bin(t).count('1');h['color']+=bin(d).count('1')
        h['touched_trace']+=int(t!=0);h['touched_color']+=int(d!=0)
        h['trace_without_color']+=bin(t&~d).count('1')
        cells.append((s,x,y,i,j,group,*[address(k)for k in keys],mask(historic),t,d))
        for m,q in enumerate(z):
            _,a,b=q;key=keys[m]
            if matches[m]:
                seen.add(q)
                assert key&0x7fffffff==int(screen[b,a,0])
            lanes.append((s,x,y,m,a,b,i,j,group,int(matches[m]),address(key),address(int(screen[b,a,0])),address(int(screen[b,a,2])),int(q in historic),int(q in trace),int(q in changed),int(qc[0]['mainZ'][b,a,0]),int(screen[b,a,1]),int(qc[0]['mainZ'][b,a,0])-int(screen[b,a,1])))
    assert trace<=seen and len(seen)==len(xx)
    events=[];words=[];geometry=[];hyp=[]
    for q in sorted(trace,key=lambda r:(r[2],r[1])):
        s,x,y=q;rec=probes[q];first=int(rec['first_index'])
        i,j,diagonal,outer,pt=pairs[first];pos=np.array([x+.5,y+.5])
        edge=distance(pos,*[pt[k]for k in diagonal]);outside=min(distance(pos,pt[u],pt[v])for u,v in outer)
        assert rec['sentinel']=='True'and rec['type']=='glass_32'and rec['same_snap']=='1'
        vals=[np.concatenate([r[k][y,x]for k in CAP])for r in qc]
        for rep,v in enumerate(vals):
            assert int(v[0])==ids0[first]
            words.append((s,x,y,rep,qc[rep]['main'][y,x].tobytes().hex(),*[f'{n:08x}'for n in v]))
        lhs,rhs=vals[0],vals[3]
        tags=[j for j,(a,b0)in enumerate(zip(lhs,rhs))if a!=b0]
        assert tags and set(tags)<={3,5,6,7,14}
        if q in changed:assert tags==[3,5,6,7,14]
        lo,ld,lp,ln,lr=normhyp(camera,lhs);ro,rd,rp,rn,rr=normhyp(camera,rhs)
        rgb=qc[3]['main'][y,x].astype(int)-qc[0]['main'][y,x].astype(int)
        names='ax ay az aw bx by bz bw cx cy cz cw dx dy ex'.split()
        events.append((*q,x&~1,y&~1,(y%2)*2+x%2,int(q in historic),int(q in changed),first,*rgb[[2,1,0,3]],'+'.join(names[i]for i in tags),*(int(rhs[i])-int(lhs[i])for i in (3,5,6,7,14)),*(ro-lo),*(rd-ld),hex(int(lhs[8])),hex(int(lhs[9])),hex(int(lhs[10])),g.asf(int(lhs[14])),g.asf(int(rhs[14])),g.asf(int(rhs[14]))-g.asf(int(lhs[14]))))
        p=np.array([float(rec[k])for k in ('east_m','height_m','z_m')])
        plane=np.array(g.plane(tuple(tuple(v[1])for v in entries[first])),float)
        normal=unit(plane[:3]);normal*=np.sign(np.dot(camera-p,normal))
        ideal_o=p+.11*normal;ideal_i=unit(p-camera);ideal_d=ideal_i-2*np.dot(ideal_i,normal)*normal
        geometry.append((*q,int(q in changed),first,rec['primitive0'],rec['offset_bytes'],rec['area_px2'],rec['edge_px'],edge,outside,*p,*normal,*ideal_o,*ideal_d,np.linalg.norm(lo-ideal_o),np.linalg.norm(ro-ideal_o),np.linalg.norm(ld-ideal_d),np.linalg.norm(rd-ideal_d)))
        hyp.append((*q,int(q in changed),*lp,*rp,*ln,*rn,*xyz_u(lp),*xyz_u(rp),int(xyz_u(lp)==xyz_u(rp)),np.linalg.norm(lp-p),np.linalg.norm(rp-p),*(rp-lp),lr,rr))
    table('local_vertices.csv','serial page draw0 first primitive0 byte_offset lane vertex x y z origin_relative_x origin_relative_y origin_relative_z local_x local_y local_z proj_x proj_y raw_nx raw_ny raw_nz packed_nx packed_ny packed_nz raw_bytes packed_bytes',srcpoints)
    table('edges.csv','serial page first_a first_b v0 v1 role x0 y0 x1 y1 length_px length_m coplanar',edge_rows)
    table('quad_cells.csv','serial x0 y0 first_a first_b group tl tr bl br historical_mask trace_mask color_mask',cells)
    table('quad_lanes.csv','serial x0 y0 lane x y first_a first_b group target actual cpu snap historical trace color mainZ_bits cpuZ_bits mainZ_minus_cpu_ulp',lanes)
    keys='blocks target trace color trace_without_color touched_trace touched_color'
    table('quad_counts.csv','first group '+keys,[(i,k,*(a[key]for key in keys.split()))for (i,k),a in sorted(roll.items())])
    table('quad_changes.csv','serial x y x0 y0 lane historical color first dR dG dB dA mask delta_aw_bits delta_by_bits delta_bz_bits delta_bw_bits delta_ex_bits delta_Ox_m delta_Oy_m delta_Oz_m delta_Dx delta_Dy delta_Dz city_first city_ordered relief relief0_m relief3_m relief_delta_m',events)
    table('quad_words.csv','serial x y rep bgra ax ay az aw bx by bz bw cx cy cz cw dx dy ex',words)
    table('quad_geometry.csv','serial x y color first primitive0 byte_offset area_px2 cpu_edge_px diagonal_px outer_px px py pz nx ny nz ox oy oz dx dy dz origin0_residual_m origin3_residual_m dir0_residual dir3_residual',geometry)
    table('conditional.csv','serial x y color p0x p0y p0z p3x p3y p3z n0x n0y n0z n3x n3y n3z f32_p0x f32_p0y f32_p0z f32_p3x f32_p3y f32_p3z same_f32 point0_residual_m point3_residual_m delta_px_m delta_py_m delta_pz_m direction0_residual direction3_residual',hyp)
    store('quad.sha256')
    print('complete 558 exposure',len(blocks),len(seen),len(trace),len(changed))
if __name__=='__main__':quad(sys.argv[1])
