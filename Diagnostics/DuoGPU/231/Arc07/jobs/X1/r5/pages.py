"""Decode all eight KOVIK005 source streams and re-create the immutable page order."""
from base import *
V=np.dtype([('p','<f4',(3,)),('nt','i1',(4,)),('u','<f4'),('vw','<i2',(2,))])
assert V.itemsize==24

def iround(x):
    rounded=np.floor(np.abs(x.astype('f8'))+.5)*np.sign(x)
    return rounded

def pack(b,starts,size,tag,base,nv):
    attr=b[starts[:,None]+np.arange(3,6)]
    rgb=attr.astype('<f4')/F(255.)
    rgb*=rgb
    feat=np.repeat(np.arange(len(size),dtype='<i4'),size)
    off=starts[feat]+6+12*(np.arange(nv,dtype='<i4')-base[feat])
    out=np.zeros(nv,dtype=V)
    out['p']=b[off[:,None]+np.arange(12,dtype='<i4')].view('<f4')
    out['nt'][:,3]=tag[feat]
    out['u']=rgb[feat,0]
    values=rgb[:,1:]
    out['vw']=iround(values*F(1024.))[feat]
    strips=(tag>=24)&(tag<=27)
    left=starts[strips]+6+size[strips].astype('<i4')*12
    trio=b[left[:,None]+np.arange(12,dtype='<i4')].view('<f4')
    for j in range(4):
        ok=size[strips]>j
        ix=base[strips][ok]+j
        out['u'][ix]=trio[ok,int(j>1)]
        f=trio[ok,2]
        vals=np.stack((f*F((-.5,.5,.5,-.5)[j]),f),1)
        out['vw'][ix]=np.clip(iround(vals*F(1024.)),-32768,32767)
    window=(tag>=54)&(tag<=60)
    ix=base[window]
    if len(ix):
        p=out['p']
        cross=np.cross(p[ix+1]-p[ix],p[ix+2]-p[ix])
        s=cross*cross
        mag=np.sqrt((s[:,0]+s[:,1])+s[:,2])
        ok=(mag>0)&np.isfinite(mag)
        normals=iround((cross[ok]*(F(1)/mag[ok])[:,None])*F(127.))
        for j in range(4):
            sel=size[window][ok]>j
            out['nt'][ix[ok][sel]+j,:3]=normals[sel]
    return out

def source_pages(pages):
    prior=asjson(X/'r4/cohort.json')['input_hashes']
    for f in ('world.rs','world/kovik.rs','world/survey.rs','apple/geometry.rs'):
        path=G/'src'/f
        read(path,prior[os.path.relpath(path,R)])
    pg=0
    for layer,a in enumerate((150,150,152,152,150,152,150,154),1):
        p=G/f'assets/atlas{a}/{layer:02}.z'
        data=zlib.decompress(read(p,prior[os.path.relpath(p,R)]))
        magic,nf,nv,ni=struct.unpack_from('<8sIII',data)
        assert magic==b'KOVIK005'
        b=np.frombuffer(data,'u1')
        at=20;seen=y=z=0
        while seen<nf:
            pg+=1
            starts=[]
            countv=0
            while countv<1000000 and seen<nf:
                n=data[at]
                assert n in (3,4) and data[at+1]<4 and data[at+2]<127
                starts.append(at)
                at+=6+12*n+12*int(24<=data[at+2]<=27)
                countv+=n
                seen+=1
            starts=np.array(starts,'<i4')
            size,detail,tag=(b[starts+k] for k in range(3))
            v0=np.cumsum(size,dtype='<i4')-size
            pos=b[starts[:,None]+6+np.arange(12,dtype='<i4')].view('<f4')
            cell=np.floor(pos[:,[0,2]]/F(448.)).astype('<i4')
            order=np.lexsort((cell[:,1],cell[:,0],detail))
            fi=np.repeat(order,size[order]-2)
            p0=v0[fi]
            side=np.r_[np.int32(0),(p0[1:]==p0[:-1]).astype('<i4')]
            idx=np.stack((p0,p0+1+side,p0+2+side),axis=1).astype('<u2' if countv<=65536 else '<u4')
            reference=pages[pg]
            assert len(idx)==reference['triangles'] and countv==reference['vertices']
            assert reference['width']==idx.dtype.itemsize and sha(idx)==reference['index_sha']
            y+=countv;z+=idx.size
            yield pg,layer,b,starts,fi,tag,size,v0,idx
        assert (y,z)==(nv,ni)
    assert pg==22
def entry():
    base_lock()
    pages,_,_=fixed()
    alltags=bytearray()
    lines=[]
    for pg,layer,b,starts,fi,tag,size,v0,idx in source_pages(pages):
        ref=pages[pg]
        orig=pack(b,starts,size,tag,v0,ref['vertices'])
        hv=sha(orig)
        tags=tag[fi]
        assert np.all(orig['nt'][idx,3]==tags[:,None])
        row=dict(page=pg,layer=layer,tag_byte_offset=len(alltags),**ref,rebuilt_vertex_sha=hv,
                 same_vertex=int(hv==ref['vertex_sha']),tag_sha=sha(tags),faces=len(starts),
                 windows=count((tag>=54)&(tag<=60)),ribbons=count((tag>=24)&(tag<=27)))
        lines.append(row)
        alltags.extend(tags.tobytes())
        print(pg,row['same_vertex'],row['windows'],row['ribbons'],flush=True)
        del orig
    print('indices',len(lines),'vertices',sum(r['same_vertex'] for r in lines))
    if '--trial' in sys.argv:return
    assert len(lines)==sum(r["same_vertex"] for r in lines)==22
    publish('pages.csv',lines)
    put('tags.z',zlib.compress(bytes(alltags),6))
    finish('geometry.json',dict(pages=len(lines),triangles=len(alltags),vertices=sum(r['vertices'] for r in lines),
                  indices_verified=len(lines),vertices_verified=sum(r['same_vertex'] for r in lines),tag_digest=sha(alltags)))
if __name__=='__main__':entry()
