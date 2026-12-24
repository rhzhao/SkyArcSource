"""Exploratory follow-through on X1 samples only: reconstruct original face adjacency.
Uses frozen asset records and initial extraction, no loading of additional N frame data.
"""
from solve import *
import numpy as np

def compressed(path):
    h=hashlib.sha256()
    z=zlib.decompressobj()
    with path.open('rb') as f:
        while True:
            b=f.read(32768)
            if not b:break
            h.update(b)
            yield z.decompress(b)
        yield z.flush()
    assert z.eof and not z.unused_data
    yield h.hexdigest()

def source(addresses):
    # Asset order from original KOVIK005 stream, sorted by detail and 448 m cells.
    sig='456d6a5d5403ea84d327045696d9b34fff63d26ef1b4bdf42e744f6adcba3e96'
    inputs=json.loads(read(R5/'geometry.json',sig))['input_files']
    kovik=next(k for k in inputs if k.endswith('/world/kovik.rs'))
    read(R5/kovik,inputs[kovik])
    read((R5/kovik).with_name('reflection.rs'),'754dacb51f17d06412d4821de140a04c144479b34ab26572480baf2104b75ca4')
    ps=pages()
    ids={(a>>19)&31 for a in addresses}
    layers=sorted({int(ps[p]['layer']) for p in ids})
    assert layers==[4,6]
    out={}
    for layer in layers:
        ref=next(k for k in inputs if k.endswith(f'/atlas152/{layer:02d}.z'))
        stream=compressed(R5/ref)
        tail=b''
        def take(n):
            nonlocal tail
            buf=bytearray()
            while len(buf)<n:
                if not tail:tail=next(stream)
                size=min(n-len(buf),len(tail))
                buf.extend(tail[:size])
                tail=tail[size:]
            return buf
        magic,nf,nv,ni=struct.unpack('<8sIII',take(20))
        assert magic==b'KOVIK005'
        face,vertex,index=0,0,0
        for p,q in ps.items():
            if int(q['layer'])!=layer:continue
            count,verts,ribbons,ntri=[int(q[x]) for x in ['faces','vertices','ribbons','triangles']]
            raw=take(6*count+12*verts+12*ribbons)
            if p in ids:
                reconstruct(p,q,face,raw,addresses,out)
            del raw
            face+=count
            vertex+=verts
            index+=3*ntri
        assert (nf,nv,ni)==(face,vertex,index)
        # append_city: shell [12xf32], lamp [4xf32], tree [9xf32].
        for size in (48,16,36):
            count=struct.unpack('<I',take(4))[0]
            take(size*count)
        assert not tail
        remain=list(stream)
        assert remain[-1]==inputs[ref] and not any(remain[:-1])
    assert addresses==set(out)
    return out

def reconstruct(p,q,start,raw,addresses,out):
    n=int(q['faces'])
    starts=np.empty(n,dtype='<i4')
    i=0
    for j in range(n):
        starts[j]=i
        i+=6+12*raw[i]+12*int(24<=raw[i+2]<=27)
    assert i==len(raw)
    arr=np.frombuffer(raw,dtype='u1')
    size,detail,tag=(arr[starts+k] for k in range(3))
    assert np.all((size==3)|(size==4))
    v0=np.cumsum(size,dtype='<i4')-size
    def coord(off):
        return arr[starts[:,None]+off+np.arange(4,dtype='i4')].view('<f4').ravel()
    cx,cz=[np.floor(coord(k)/np.float32(448)).astype('<i4') for k in (6,14)]
    order=np.lexsort((cz,cx,detail))
    fi=np.repeat(order,size[order]-2)
    assert len(fi)==int(q['triangles']) and sha(tag[fi])==q['tag_sha']
    first=v0[fi]
    ix=np.empty((len(first),3),'<u4' if q['width']=='4' else '<u2')
    ix[:,0]=first
    ix[:,1]=first+1
    ix[1:,1]+=(first[:-1]==first[1:])
    ix[:,2]=ix[:,1]+1
    assert sha(ix)==q['index_sha']
    for k in sorted(a for a in addresses if (a>>19)&31==p):
        tri=k&TRI
        j=int(fi[tri])
        count=int(size[j])
        mat=int(tag[j])
        b=int(starts[j])+6
        coords=[tuple(struct.unpack_from('<3f',raw,b+12*t)) for t in range(count)]
        tris=[coords[int(t)-int(v0[j])] for t in ix[tri]]
        plane=cross(tuple(v-u for u,v in zip(tris[0],tris[1])),tuple(v-u for u,v in zip(tris[0],tris[2])))
        out[k]=dict(geo=hex8(k),layer=int(q['layer']),page=p,tri0=tri,face1_page=j+1,face1_layer=start+j+1,
                    arity=count,tag=mat,indices=textjoin(ix[tri]),normal_source='packed' if 54<=mat<=60 else 'sentinel',
                    positions_words=hx(words([z for v in tris for z in v])),plane_normal=vec(plane))
def address_list():
    data,sites,union=load()
    addresses={v[0]&GEO for d in data.values() for v in d.values() if v[0]}
    return data,source(addresses)
def identity(frame,k):return frame[k][0]&GEO
def same_face(a,b):return a['page']==b['page'] and a['face1_page']==b['face1_page']
def state_words(frame,k):return tuple(frame[k][0:15])
def analyse():
    mode()
    for line in read(R/'initial.sha256').decode().splitlines():
        h,p=line.split('  ',1)
        read(R/p,h)
    lock=read(M/'normal6-result-lock.sha256','5b7f7ddbbfe4e9d38915ba09727e917c78f30adf5039a53c7176ebc2c9e8d2ef').decode()
    for g in GROUPS:
        platform_path=M/g/'platform.txt'
        platform=read(platform_path)
        assert sha(platform)+'  '+str(platform_path.relative_to(D)) in lock
        assert platform.startswith(b'Apple M5 Pro\nArc07\n') and b'actual=F' in platform
    data,lookup=address_list()
    save('source_faces.csv',list(lookup.values()))
    old,six=focus()
    source_samples=rows(R/'samples.csv')
    for x in source_samples:
        w=int(x['key'],16)
        if not w:continue
        q=lookup[w&GEO]
        assert ((w>>24)&127)==q['tag']
    p=rows(R/'selected.csv')
    axes=[]
    events=[]
    controls=[]
    repeats=[]
    for x in p:
        g=x['comparison']
        if g=='cross':continue
        i=0 if g==GROUPS[0] else 4
        s=int(x['serial'])
        a,b=int(x['x']),int(x['y'])
        k=W*b+a
        frames=[data[s,i+j] for j in REPS]
        words_at=[state_words(fr,k) for fr in frames]
        key=words_at[0][0]
        assert len({(w[:4],w[14]) for w in words_at})==1
        assert len({fr[k][16] for fr in frames})==1
        assert len({fr[k][15] for fr in frames})==1+int(x['main'])
        ad=dict(group=g,serial=s,x=a,y=b,key=hex8(key),tag=(key>>24)&127 if key else None)
        if s==558 and k in old:
            assert not int(x['aux']) and not int(x['main'])
            assert (int(old[k]['key'],16)&0x7fffffff)==key&0x7fffffff
            q=lookup[key&GEO]
            assert str(q['face1_page'])==old[k]['same_face']
            controls.append(dict(**ad,face=q['face1_page'],w_case=old[k]['case'],f_six=int(k in six),
                                 canonical=hx(words_at[0]),bgra=textjoin(color(frames[0][k][15])),
                                 raw_equal=len(set(words_at))==1,primary_equal=len({fr[k][15] for fr in frames})==1))
        if not int(x['derivative']) and not int(x['main']):continue
        d=Counter(tuple(fr[k][:16]) for fr in frames)
        assert sorted(d.values())==[1,3]
        singleton=next(t for t in REPS if d[tuple(frames[t][k][:16])]==1)
        typical=next(t for t in REPS if t!=singleton)
        r,t=frames[typical],frames[singleton]
        u,v=r[k],t[k]
        derivative=int(x['derivative'])
        assert bool(key)==bool(derivative) and int(x['normal'])==int(x['footprint'])==derivative
        fields=delta(u[:15],v[:15],u[15],v[15])
        assert fields['derivative']==derivative and fields['main']==int(x['main'])
        modes=[]
        for ax,partner,pos in [('x',b*W+(a^1),4),('y',(b^1)*W+a,7)]:
            if not int(x['d'+ax]):continue
            r0,r1=u[pos:pos+3],v[pos:pos+3]
            assert r0!=r1
            assert len({fr[partner][:4] for fr in frames})==1
            comp=lookup[identity(r,partner)]
            base=lookup[identity(r,k)]
            ty,pairdiff=pairvec(r,k,ax=='y')
            assert ty=='other' and pairdiff==pairvec(t,k,ax=='y')[1]
            match0=words(pairdiff)==r0
            match1=words(pairdiff)==r1
            relation='same_face' if same_face(base,comp) else 'distinct_faces'
            label='usual' if match0 else ('exception' if match1 else 'neither')
            modes.append(relation)
            axes.append(dict(**ad,axis=ax,odd=singleton,main=int(x['main']),page=base['page'],tri=base['tri0'],face=base['face1_page'],
                    peer_x=partner%W,peer_y=partner//W,peer_key=hex8(r[partner][0]),peer_tag=comp['tag'],
                    peer_page=comp['page'],peer_tri=comp['tri0'],peer_face=comp['face1_page'],
                    relation=relation,visible_matches=label,usual=hx(r0),exception=hx(r1),visible_delta=hx(words(pairdiff)),
                    max_abs=distance(floats(r0),floats(r1)),max_ulp=steps(floats(r0),floats(r1))))
        row=dict(**ad,odd=singleton,representative=typical,axes=len(modes),relations=' '.join(modes),
                 usual_words=hx(u[:15]),odd_words=hx(v[:15]),main=fields['main'],
                 usual_bgra=textjoin(color(u[15])),odd_bgra=textjoin(color(v[15])),odd_minus_usual=textjoin(signed(u[15],v[15])),
                 normal_deg=angle(floats(u[10:13]),floats(v[10:13])),fp_delta=f(v[13])-f(u[13]))
        events.append(row)
        if row['main']:repeats.append(row)
    save('changed_axes.csv',axes)
    save('exceptions.csv',events)
    save('main_changes.csv',repeats)
    save('unchanged558.csv',controls)
    def counts(seq,cols):
        return dict(sorted(Counter('/'.join(str(x[c]) for c in cols.split()) for x in seq).items()))
    savej('source_checks.json',dict(
        addresses=len(lookup),events=len(events),axes=len(axes),
        type_match=counts(axes,'relation visible_matches'),axis=counts(axes,'axis relation'),relation_main=counts(axes,'relation main'),
        site=counts(events,'group axes main'),tags=counts([e for e in events if e['axes']],'tag main'),
        role_reps=counts(events,'group odd'),quad_relations=counts(events,'relations main'),stable=len(controls)))
if __name__=='__main__':analyse()
