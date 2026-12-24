"""Read KOVIK005 faces again, rebuild the exact F source tuples; CPU only."""
from auditlib import *

def filter325(p):
    return [r for r in rows(p) if r['serial']=='325']

def verify_draws(origin,eye,vp):
    fhash=sha(check_f().encode())
    for f in ('world.rs','world/kovik.rs','world/survey.rs','world/reflection.rs','apple/geometry.rs','apple/scene.rs','apple/pipeline.rs'):
        read(G/'src'/f)
    pages={int(r['page']):r for r in rows(O/'jobs/D1/pages.csv','5fe20ae70513a7d65f61edda38daf13e2beadb222c71adef9246b66a577cb473') if r['mode']=='Mono'}
    assert len(pages)==22
    allruns=[]
    for k in ('r2b-f','r2b-f2','r2b-f3'):
        root=MAC/k
        route,=[r for r in filter325(root/'routes.csv') if r['rep']=='1']
        assert [route[h] for h in ('mode','library','shader','pages','role')]==['F','2',fhash,'22','read']
        obs,=[r for r in filter325(root/'observed.csv') if r['rep']=='1']
        assert obs['rt']==obs['planar']=='true' and obs['sha']==fhash and obs['origin']=='F'
        assert np.array([obs[h] for h in ('px','py','pz','eye_x','eye_y','eye_z')],'<f4').tobytes()==np.r_[origin,eye].tobytes()
        capture=filter325(root/'draws.csv')
        assert len(capture)==36 and all(r['rep']=='1' and r['alternate']=='0' for r in capture)
        allruns.append([tuple(int(r[h]) for h in ('page','first_index','end_index','index_bytes')) for r in capture])
    assert allruns[0]==allruns[1]==allruns[2]
    commands=allruns[0]
    legacy=[r for r in rows(O/'jobs/D1/parent.csv','487df615ffb8325f0319de6c548534b0c6e0a158b0641925ab12da3eba0d580b') if r['serial']=='325']
    d1=filter325(D1/'325-F.csv')
    d2=filter325(D2/'draws.csv')
    assert len(legacy)==len(d1)==len(d2)==36
    vr,=filter325(D2/'views.csv')
    assert ''.join('%08x'%word for word in vp.view('<u4'))==vr['vp_f32_hex']
    assert np.array([vr[k] for k in ('px','py','pz','eye_x','eye_y','eye_z')],'<f4').tobytes()==np.r_[origin,eye].tobytes()
    for j,(p,a,b,w) in enumerate(commands):
        assert w==int(pages[p]['width'])==(2 if int(pages[p]['vertices'])<=65536 else 4)
        assert a%3==b%3==0 and 0<=a<b<=int(pages[p]['triangles'])*3
        assert not j or p>commands[j-1][0] or (p==commands[j-1][0] and a>=commands[j-1][2])
        assert tuple(int(legacy[j][k]) for k in ('page','first_index','end_index'))==(p,a,b)
        assert tuple(int(d1[j][k]) for k in ('page','first_index','end_index','index_bytes','byte_offset','index_count','draw0','f_draw0'))==(p,a,b,w,w*a,b-a,j,j)
        assert tuple(int(d2[j][k]) for k in ('page','first','end','index_bytes','draw'))==(p,a,b,w,j)
    assert sum((b-a)//3 for _,a,b,_ in commands)==6341445
    return pages,commands

def decode(s,pages):
    # Source page boundaries come from the million-vertex flush in append_city.
    # Both triangle slots are derived from face heads. The stable sort keeps
    # their source order inside each (detail, x/448, z/448) bucket.
    data=zlib.decompress(read(PACK,'4330ae19099b2827cf46577b6de808f6793a6c3e02531fb628192cfbaef204a3'))
    magic,nf,nv,ni=struct.unpack_from('<8sIII',data)
    assert magic==b'KOVIK005'
    b=np.frombuffer(data,'u1')
    packed=json.loads(read(X/'evidence/abi.json'))['packed']['pages']
    layer6=[p for p in pages if pages[p]['layer']=='6']
    assert layer6==list(range(12,19))
    ident=np.unique(((s['page'][1:,None].astype('i8')<<32)+s['vertex'][1:]).reshape(-1))
    assert len(ident)==N
    records=np.zeros(N,U)
    records['page']=ident>>32
    records['index']=ident&0xffffffff
    fetched=np.zeros(N,bool)
    ix=np.zeros((T,3),'<u4')
    faces=np.zeros((T,5),'<u4')
    colour=np.arange(256,dtype='<f4')/np.float32(255.)
    colour*=colour
    packed_short=np.floor(np.float64(colour)*1024.+.5).astype('<i2')
    at,seen,nverts,nidx=20,0,0,0
    summary={}
    for p in layer6:
        starts=[]
        count=0
        while count<1000000 and seen<nf:
            n=data[at]
            assert n in (3,4) and data[at+1]<4
            starts.append(at)
            at+=6+12*n+12*int(24<=data[at+2]<=27)
            count+=n
            seen+=1
        assert count==int(pages[p]['vertices'])
        starts=np.array(starts,'<i4')
        size,detail,tag=(b[starts+k] for k in range(3))
        v0=np.cumsum(size,dtype='<i4')-size
        pos=b[starts[:,None]+6+np.arange(12)].view('<f4')
        cell=np.floor(pos[:,[0,2]]/np.float32(448.)).astype('<i4')
        order=np.lexsort((cell[:,1],cell[:,0],detail))
        per_face=(size-2).astype('<i4')
        # fi[t] points to the original source face for a clustered triangle.
        fi=np.repeat(order,per_face[order])
        lo=np.empty_like(v0)
        lo[order]=np.cumsum(per_face[order],dtype='<i4')-per_face[order]
        side=np.arange(len(fi),dtype='<i4')-lo[fi]
        assert (side>=0).all() and (side<per_face[fi]).all()
        vb=v0[fi]
        idx=np.stack((vb,vb+1+side,vb+2+side),axis=1).astype('<u4')
        assert len(idx)==int(pages[p]['triangles']) and idx.max()+1==count
        assert sha(idx.tobytes())==packed[str(p)]['index_sha256']
        nverts+=count
        nidx+=3*len(idx)
        out=summary[p]=dict(original_indices_sha256=sha(idx.tobytes()),vertex_count=count,triangles=len(fi),original_faces=len(starts))
        select=np.flatnonzero(s['page'][1:]==p)
        if not len(select):continue
        tri=s['first'][select+1]//3
        f=fi[tri]
        assert (s['first'][select+1]%3==0).all()
        assert np.array_equal(f+1,s['face'][select+1]) and np.array_equal(tag[f],s['tag'][select+1])
        assert np.array_equal(idx[tri],s['vertex'][select+1])
        ix[select]=idx[tri]
        faces[select]=np.stack((lo[f]*3,side[tri],size[f],starts[f],f+1+seen-len(starts)),1)
        # Repack only vertices actually addressed, from the original bytes.
        # For this cohort, a source face has one constant non-ribbon paint.
        original,where=np.unique(idx[tri].reshape(-1),return_index=True)
        vf=f[where//3]
        slot=original.astype('i8')-v0[vf]
        assert (slot>=0).all() and (slot<size[vf]).all()
        dst=np.flatnonzero(records['page']==p)
        assert np.array_equal(records['index'][dst],original)
        assert np.isin(tag[vf],[0,33,40,43]).all()
        hdr=starts[vf]
        v=np.zeros(len(vf),V)
        v['xyz']=b[hdr[:,None]+6+12*slot[:,None]+np.arange(12)].view('<f4')
        v['nt'][:,3]=tag[vf]
        v['u']=colour[b[hdr+3]]
        v['vw']=packed_short[b[hdr[:,None]+np.array([4,5])]]
        assert sha(v.tobytes())==packed[str(p)]['selected_vertex_sha256']
        records['vertex'][dst]=v
        fetched[dst]=True
        out.update(selected_triangles=len(f),selected_faces=len(np.unique(f)),selected_vertices=len(dst),
                   selected_vertices_sha256=sha(v.tobytes()),selected_indices_sha256=sha(idx[tri].tobytes()))
    # Three separately counted arrays follow the face stream (not more faces).
    extra={}
    for name,width in [('shells',12),('lamps',4),('trees',9)]:
        n,=struct.unpack_from('<I',data,at)
        extra[name]=n
        at+=4+n*width*4
    assert (seen,nverts,nidx)==(nf,nv,ni) and fetched.all() and at==len(data)
    assert np.array_equal(ix,s['vertex'][1:]) and np.array_equal(faces[:,0]+3*faces[:,1],s['first'][1:])
    assert np.count_nonzero(faces[:,1])==21823
    return ix,records,faces,summary,extra

def bind(s,idx,records,faces,pages,commands,tri,tri_meta):
    raw=read(X/'r2/source.bin','4aa49b24335d55346c427129b9fc1f403388426d75973678bfe8bb13c63d7c4e')
    spec=json.loads(read(X/'r2/source.json'))
    assert spec['sha256']==sha(raw)
    def section(name):
        x=spec['sections'][name]
        r=raw[x['offset']:x['offset']+x['length']]
        assert sha(r)==x['sha256']
        return r
    src=source(s['page'][1:],s['first'][1:])
    assert np.all(src[1:]>src[:-1]) and src.tobytes()==section('keys')
    compact=np.frombuffer(section('indices'),'<u4').reshape(T,3)
    assert np.array_equal(np.unique(compact),np.arange(N))
    v=records['vertex']
    assert v.tobytes()==section('vertices')
    assert np.array_equal(records['index'][compact],idx)
    assert np.all(records['page'][compact]==s['page'][1:,None])
    xyz=v['xyz'][compact]
    assert xyz.tobytes()==tri[:,:,:3].tobytes() and (xyz-s['origin']).tobytes()==s['p'][1:].tobytes()
    paint=s['paint'][1:]
    assert v['u'][compact].tobytes()==paint[:,:,0].tobytes()
    assert (v['vw'][compact].astype('<f4')/np.float32(1024)).tobytes()==paint[:,:,1:3].tobytes()
    assert v['nt'][compact][:,:,3].astype('<f4').tobytes()==paint[:,:,3].tobytes()
    assert not v['nt'][:,:3].any()
    reconstructed=(v['xyz']-s['origin'])+s['origin']
    lost=(reconstructed.view('<u4')!=v['xyz'].copy().view('<u4')).any(axis=1)
    assert lost.sum()==72753
    fetch=v[compact].tobytes()
    # Full original order is recoverable by (original draw0, original primitive_id).
    out=np.zeros((T,8),'<u4')
    out[:,0],out[:,1],out[:,2:5],out[:,7]=s['page'][1:],s['first'][1:],idx,s['tag'][1:]
    width=np.zeros(T,dtype='<u4')
    drawrows=[]
    ranges=[]
    for j,(p,a,b,w) in enumerate(commands):
        select=np.flatnonzero((out[:,0]==p)&(out[:,1]>=a)&(out[:,1]+3<=b))
        assert not width[select].any()
        width[select]=w
        out[select,5]=j
        out[select,6]=(out[select,1]-a)//3
        if len(select):
            assert np.all(np.diff(select)==1) and w==4
            ranges.append((int(select[0]),len(select),p,j))
        drawrows.append((325,j,p,int(pages[p]['layer']),int(pages[p]['vertices']),a,b,w,a*w,b-a,(b-a)//3,
                         len(select),len(np.unique(s['face'][select+1])),int(select[0]+1) if len(select) else '',
                         int(select[-1]+1) if len(select) else '',sha(idx[select].tobytes()) if len(select) else '',
                         sha(v[compact[select]].tobytes()) if len(select) else ''))
    assert (width==4).all() and np.array(ranges,'<u4').tobytes()==section('ranges')
    d1=np.loadtxt(io.BytesIO(read(D1/'selected.csv')),delimiter=',',skiprows=1,dtype='<u4')
    assert np.array_equal(out[:,[0,1,2,3,4,7]],d1)
    cmd=np.asarray(commands,'<u4')[out[:,5]]
    assert np.array_equal(cmd[:,0],out[:,0]) and np.array_equal(cmd[:,1]+3*out[:,6],out[:,1])
    assert np.array_equal(source(cmd[:,0],cmd[:,1]+3*out[:,6]),src)
    negatives={}
    for name,bad in [('omitted_draw_first',3*out[:,6]),('byte_offset_as_index',cmd[:,1]*width+3*out[:,6])]:
        keys=source(cmd[:,0],bad)
        changed=keys!=src
        assert changed.any()
        negatives[name]=dict(changed=int(changed.sum()),aliases_to_another_selected=int((changed&np.isin(keys,src)).sum()))
    swap=v[compact[:,[0,2,1]]].copy().view('V72').reshape(-1)
    changed=swap!=np.frombuffer(fetch,'V72')
    assert changed.any()
    negatives['exchange_v1_v2']=dict(index_order_changed=int((idx[:,1]!=idx[:,2]).sum()),packed_fetch_changed=int(changed.sum()))
    def each():
        for i,row in enumerate(out):
            p,first,i0,i1,i2,draw,prim,tag=map(int,row)
            flo,slot,size,offset,layerface=map(int,faces[i])
            _,a,b,w=commands[draw]
            yield (i+1,f'{src[i]:08x}',p,int(s['face'][i+1]),layerface,offset,size,flo,slot,first,w,first*w,draw,
                   a,b,a*w,prim,tag,i0,i1,i2,*compact[i].tolist(),sha(fetch[72*i:72*i+72]))
    put('faces.bin',out.tobytes())
    put('vertices.bin',records.tobytes())
    put('faces.csv.gz',csvdata('tid1 key_hex page face1 layer_face1 face_offset_uncompressed arity face_first_index half0 first_index index_bytes first_byte draw0 draw_first_index draw_end_index draw_first_byte primitive_id tag i0 i1 i2 compact0 compact1 compact2 sha256_3x24',each(),True))
    put('draws.csv',csvdata('serial draw0 page layer page_vertex_count first_index end_index index_bytes byte_offset index_count triangles selected_triangles selected_faces first_tid1 last_tid1 selected_indices_sha256 selected_fetch_3x24_sha256',drawrows))
    put('camera.f32',np.r_[tri_meta[0],tri_meta[1],tri_meta[2]].astype('<f4').tobytes())
    k=np.flatnonzero(lost)[0]
    differences=dict(page=int(records['page'][k]),index=int(records['index'][k]),
                    original_hex=[f'{x:08x}' for x in v['xyz'][k].view('<u4')],
                    recovered_hex=[f'{x:08x}' for x in reconstructed[k].view('<u4')])
    return dict(selected_draws=len(ranges),source_keys_sha256=sha(src.tobytes()),source_triangles=T,unique_vertices=N,
                original_faces=int((faces[:,1]==0).sum()),quads=int(faces[:,1].sum()),triangular_faces=int((faces[:,2]==3).sum()),
                selected_vertices_sha256=sha(v.tobytes()),selected_fetch_3x24_sha256=sha(fetch),selected_indices_sha256=sha(idx.tobytes()),
                original_mat_counts={int(k):int(n) for k,n in zip(*np.unique(out[:,7],return_counts=True))},
                original_24B_mismatches=0,xyz_versus_D1_mismatches=0,sample_vs_source_mismatches=0,
                world_restore_from_proxy_mismatches=int(lost.sum()),world_restore_example=differences,negative_controls=negatives)

if __name__=='__main__':
    s=sample()
    tri,*tri_meta=geometry()
    pages,commands=verify_draws(*tri_meta)
    ix,records,faces,summary,extra=decode(s,pages)
    stats=bind(s,ix,records,faces,pages,commands,tri,tri_meta)
    stats.update(layer6=summary,unrelated_tail=extra,draws=len(commands),
                 submitted_triangles=sum((b-a)//3 for _,a,b,w in commands),
                 submitted_bytes=sum((b-a)*w for _,a,b,w in commands),
                 repeats=['r2b-f','r2b-f2','r2b-f3'],camera_f32=list(map(float,np.concatenate(tri_meta))))
    done('proof.json',stats)
