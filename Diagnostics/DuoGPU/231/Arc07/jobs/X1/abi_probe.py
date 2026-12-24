"""Independently reconstruct page indices, 24-byte vertex fetches and draw-local IDs.

The stage only processes the original 06.z pack and legacy D1 text tables, in memory.
No Metal execution, actual application buffers or entry-point binding are assumed.
"""
from array import array
from collections import Counter,defaultdict
import csv,hashlib,json,math,struct,sys,zlib
import numpy as np
import fixture as f
import x1,extract,build_msl as m
D=m.A/'jobs/D1'

def digest(data):
    return hashlib.sha256(data).hexdigest()

def rows(name,expected):
    p=D/(name+'.csv')
    assert m.digest(p)==expected
    with p.open() as fp:
        return list(csv.DictReader(fp))

def draw_keys(s,meta):
    # D1 gives both element and byte addresses. Check offsets in the registered order.
    parent=rows('parent','487df615ffb8325f0319de6c548534b0c6e0a158b0641925ab12da3eba0d580b')
    anchor=rows('anchor','a1347dc547f0f7b26ee48c1c41a7b735425abcf5aa5fc162b015576bbb401f30')
    parent=[r for r in parent if r['serial']=='325']
    anchor=[r for r in anchor if r['serial']=='325' and r['mode']=='Mono' and r['policy']=='parent']
    assert len(parent)==len(anchor)==36
    constants=bytearray()
    ids=[]; bad=[]; byte_offset_bad=[]
    submitted=0
    stats=[]
    for draw,(r,a) in enumerate(zip(parent,anchor)):
        page,lo,hi=map(int,[r['page'],r['first_index'],r['end_index']])
        off,width=map(int,[a['offset_bytes'],a['index_bytes']])
        assert int(a['page'])==page and int(a['first_index'])==lo and int(a['count_indices'])==hi-lo
        assert off==lo*width and lo%3==hi%3==0 and hi>lo
        selected=meta.get(str(page))
        submitted+=(hi-lo)//3
        raw=struct.pack('<4I',page if selected else 0,lo//3,(hi-lo)//3,selected['words'] if selected else 0)
        constants.extend(raw)
        tag,start,count,words=struct.unpack('<4I',raw)
        if not tag:
            continue
        assert width==selected['index_bytes']==4 and hi<=selected['triangles']*3
        flags=np.fromfile(m.M/f'page-{page}.bits',dtype='<u4')
        assert len(flags)==words and digest(flags.tobytes())==selected['sha256']
        local=np.arange(count,dtype=np.uint32)
        t=start+local
        ok=(flags[t>>5]>>(t&31))&1
        prim=local[ok!=0]
        ids.append((page<<24)|(start+prim+1))
        # Two wrong ID encodings, only the key changes. Membership stays correct.
        bad.append((page<<24)|(prim+1))
        byte_offset_bad.append((page<<24)|(off//3+prim+1))
        stats.append(dict(draw_index=draw,page=page,first_triangle=start,triangle_count=count,
                          mask_words=words,matched=int(len(prim))))
    key=np.concatenate(ids)
    np.testing.assert_array_equal(key,x1.source_ids(s)[1:])
    visible=f.reference(s)['id']
    used=visible[visible!=0]-1
    negatives={}
    for name,variant in [('draw_local_without_first',bad),('bytes_as_elements',byte_offset_bad)]:
        k=np.concatenate(variant)
        changed=k[used]!=key[used]
        alias=changed&np.isin(k[used],key)
        assert changed.any()
        bad_key=k[used]
        limits=np.zeros(256,dtype=np.uint32)
        for page,row in meta.items(): limits[int(page)]=row['triangles']
        in_range=(bad_key&0xffffff)<=limits[bad_key>>24]
        y,x=np.nonzero(visible)
        example=[]
        for i in np.flatnonzero(alias)[:4]:
            actual=used[i]+1
            other=np.searchsorted(key,bad_key[i])+1
            assert key[other-1]==bad_key[i] and other!=actual
            example.append(dict(x=int(x[i]+s['crop'][0]),y=int(y[i]+s['crop'][1]),
                                page=int(s['page'][actual]),first=int(s['first'][actual]),
                                wrong_first=int(s['first'][other]),actual_tag=int(s['tag'][actual]),
                                wrong_tag=int(s['tag'][other])))
        negatives[name]=dict(changed_visible=int(changed.sum()),aliases_to_another_source=int(alias.sum()),
                             outside_selection=int((changed&~alias).sum()),
                             still_inside_page=int((changed&in_range).sum()),wrong_examples=example)
    assert submitted==6341445
    return dict(draws=len(anchor),submitted=submitted,constants_bytes=len(constants),
                constants_sha256=digest(constants),active_pages=stats,negative_controls=negatives)

def packed_fetch(s,meta):
    assert sys.byteorder=='little' and array('I').itemsize==4
    tiles=rows('tiles','105a13d8c6d7cd3d569ebbb281abba852d717ec7de36eaac543f31fc01fba894')
    tags=rows('materials','bf52e8275ee581b03f71d0ab23842fd5d90df2d7353fe7a3c53cd0451ff67511')
    page_list=rows('pages','5fe20ae70513a7d65f61edda38daf13e2beadb222c71adef9246b66a577cb473')
    page_list=[r for r in page_list if r['mode']=='Mono' and r['layer']=='6']
    assert m.digest(extract.PACK)=='4330ae19099b2827cf46577b6de808f6793a6c3e02531fb628192cfbaef204a3'
    blob=zlib.decompress(extract.PACK.read_bytes())
    magic,nf,nv,ni=struct.unpack_from('<8sIII',blob)
    assert magic==b'KOVIK005'
    at=20
    observed=0; vertices=0; indices=0
    out={k:s[k] for k in ('crop','origin','eye','page','first')}
    for k in ('paint','p','tag','xy','w'):
        out[k]=np.zeros_like(s[k])
    V=np.dtype([('xyz','<f4',(3,)),('normal_material','i1',(4,)),('u','<f4'),('vw','<i2',(2,))])
    assert V.itemsize==24 and [V.fields[n][1] for n in V.names]==[0,12,16,20]
    color=(np.arange(256,dtype=np.float32)/255.)**2
    quantized=np.array([int(float(v)*1024.+.5) for v in color],dtype='<i2')
    arrays=np.frombuffer(blob,np.uint8)
    pages={}
    for page_row in page_list:
        pg=int(page_row['page'])
        selected=meta.get(str(pg))
        bins=defaultdict(lambda:array('I'))
        materials=Counter()
        vertex=0
        src=array('I'); faces=array('I'); coords=array('I')
        page_face=0
        # Split by the original million-vertex rule, independently of D1 page lengths.
        while vertex<1_000_000 and observed<nf:
            n,detail,k,_,_,_,x,_,z=struct.unpack_from('<6B3f',blob,at)
            assert 3<=n<=4 and detail<4
            group=bins[detail,math.floor(x/448.),math.floor(z/448.)]
            group.extend((vertex,vertex+1,vertex+2))
            if n==4:
                group.extend((vertex,vertex+2,vertex+3))
            materials[k]+=n-2
            page_face+=1
            if selected:
                src.extend([at]*n)
                faces.extend([page_face]*n)
                coords.extend(range(at+6,at+6+12*n,12))
            vertex+=n; observed+=1
            at+=6+12*n+(12 if 24<=k<=27 else 0)
        assert vertex==int(page_row['vertices'])
        assert dict(materials)=={int(t['material']):int(t['triangles']) for t in tags if int(t['page'])==pg}
        expected=[t for t in tiles if int(t['page'])==pg]
        assert len(bins)==len(expected)==int(page_row['tiles'])
        addresses=array('I')
        for (key,ids),r in zip(sorted(bins.items()),expected):
            assert len(addresses)==int(r['first_index'])
            assert float(r['reach'])==[math.inf,2500.,5000.,10000.][key[0]]
            addresses.extend(ids)
            assert len(addresses)==int(r['end_index'])
        assert len(addresses)==int(page_row['triangles'])*3
        indices+=len(addresses); vertices+=vertex
        stats=dict(vertex_count=vertex,triangle_count=len(addresses)//3,verified_tiles=len(bins),
                   verified_materials=len(materials),index_sha256=digest(addresses.tobytes()))
        pages[pg]=stats
        if not selected:
            continue
        page_index=np.flatnonzero(s['page']==pg)
        first=s['first'][page_index]
        iv=np.frombuffer(addresses,dtype='<u4')[first[:,None]+np.arange(3)]
        np.testing.assert_array_equal(iv,s['vertex'][page_index])
        np.testing.assert_array_equal(np.frombuffer(faces,dtype='<u4')[iv],np.tile(s['face'][page_index,None],(1,3)))
        unique=np.unique(iv)
        meta_at=np.frombuffer(src,dtype='<u4')[unique]
        xyz_at=np.frombuffer(coords,dtype='<u4')[unique]
        records=np.zeros(vertex,dtype=V)
        records['xyz'][unique]=arrays[xyz_at[:,None]+np.arange(12)].view('<f4')
        material=arrays[meta_at+2]
        assert np.isin(material,extract.ALLOW).all()
        records['normal_material'][unique,3]=material
        records['u'][unique]=color[arrays[meta_at+3]]
        records['vw'][unique]=quantized[arrays[meta_at[:,None]+np.array([4,5])]]
        # No unselected vertex may be fetched. Decode exactly the nominated offsets.
        v=records[iv]
        assert not v['normal_material'][:,:,:3].any()
        p=v['xyz']-out['origin']
        xy,w=extract.project(p)
        paint=out['paint']
        paint[page_index,:,0]=v['u']
        paint[page_index,:,1:3]=v['vw'].astype(np.float32)/1024.
        paint[page_index,:,3]=v['normal_material'][:,:,3]
        out['tag'][page_index]=v['normal_material'][:,0,3]
        out['p'][page_index]=p
        out['xy'][page_index]=xy-out['crop'].astype(np.float32)
        out['w'][page_index]=w
        stats.update(matched_triangles=len(iv),distinct_source_vertices=len(unique),
                     selected_vertex_sha256=digest(records[unique].tobytes()))
    assert observed==nf and vertices==nv and indices==ni
    for name in ('p','paint','tag','xy','w'):
        assert out[name].tobytes()==s[name].tobytes(),name
    cap=x1.capture(s)
    result,attrs=x1.resolve(out,cap)
    ref=f.reference(s)
    a=f.attrs(s,ref['vis'][ref['vis']>=0])
    for name in result:
        assert result[name].tobytes()==ref[name].tobytes(),name
    for name in attrs:
        assert attrs[name].tobytes()==a[name].tobytes(),name
    return dict(pages=pages,page_count=len(pages),faces=nf,vertices=nv,indices=ni,
                decoded_crop_triangles=int(sum(r.get('matched_triangles',0) for r in pages.values())),
                distinct_packed_vertices=int(sum(r.get('distinct_source_vertices',0) for r in pages.values())),
                verified_tiles=sum(r['verified_tiles'] for r in pages.values()),
                rgba_sha256=digest(result['rgba'].tobytes()),mismatches=0)

if __name__=='__main__':
    s=f.load()
    assert x1.frozen_input(s)
    meta=json.loads((m.M/'sources.json').read_text())['masks']
    print(json.dumps(dict(draws=draw_keys(s,meta),packed=packed_fetch(s,meta)),indent=2,sort_keys=True))
