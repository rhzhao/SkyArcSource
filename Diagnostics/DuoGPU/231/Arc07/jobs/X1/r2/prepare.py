"""Freeze the complete X1 source triangle cohort, no CPU depth winners or barycentrics."""
import csv
import hashlib
import json
from pathlib import Path
import struct
import sys
import zlib

import numpy as np

ROOT=Path(__file__).resolve().parent
X=ROOT.parent
D1=Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/jobs/D1')
sys.path.insert(0,str(X))
import fixture as f
import x1
from extract import PACK,project

T=43871
N=87967
G=7
MAGIC=b'X1R2-325'
VERTEX=np.dtype([('xyz','<f4',(3,)),('nt','i1',(4,)),('u','<f4'),('vw','<i2',(2,))])
def sha(data):
    return hashlib.sha256(data).hexdigest()
def checksum(data):
    h=14695981039346656037
    for b in data:
        h=((h^b)*1099511628211)&((1<<64)-1)
    return f'{h:016x}'


def original_vertices(identity):
    # p=world-origin can lose low bits of world.y. Recover the exact input
    # bytes before any floating-point subtraction from 06.z instead.
    file=PACK.read_bytes()
    assert sha(file)=='4330ae19099b2827cf46577b6de808f6793a6c3e02531fb628192cfbaef204a3'
    b=zlib.decompress(file)
    header,nf,nv,ni=struct.unpack_from('<8sIII',b)
    assert header==b'KOVIK005' and nv-ni//3==2*nf
    view=np.frombuffer(b,np.uint8)
    xyz=np.zeros((len(identity),3),dtype='<f4')
    at=20; face=0; count=0
    for pg in range(12,19):
        selected=(identity>>32)==pg
        needed=identity[selected]&0xffffffff
        first=0; coords=[]
        while first<1000000 and face<nf:
            n=b[at]; ribbon=24<=b[at+2]<=27
            assert n in (3,4)
            if len(needed): coords.extend(range(at+6,at+6+12*n,12))
            at+=6+12*n+12*ribbon
            face+=1; first+=n; count+=n
        if len(needed):
            offsets=np.asarray(coords,dtype=np.int32)[needed]
            xyz[selected]=view[offsets[:,None]+np.arange(12)].view('<f4')
    assert count==nv and face==nf
    return xyz

def build():
    frozen={'sample.npz':'714a3ac84b95cfdeb2a3a24859a4474b776170175e8324ddac58da9ddda36065',
            'fixture.py':'2641fd5fea4b9ab1b8670680a8b5f2da5fe6a7aef79a86309c8ccde1473d4df9',
            'parent.csv':'487df615ffb8325f0319de6c548534b0c6e0a158b0641925ab12da3eba0d580b'}
    for name,pin in frozen.items():
        assert sha(((D1 if name=='parent.csv' else X)/name).read_bytes())==pin
    s=f.load()
    assert x1.frozen_input(s)
    source=x1.validate(s)[1:]
    assert len(source)==T and (source[1:]>source[:-1]).all()
    # Unique original vertices, keyed by tuple (source page, original vertex ID).
    packed_id=(s['page'][1:,None].astype(np.int64)<<32)+s['vertex'][1:]
    identity,at,remap=np.unique(packed_id.reshape(-1),return_index=True,return_inverse=True)
    assert len(identity)==N
    indices=remap.reshape(T,3).astype('<u4')
    np.testing.assert_array_equal(identity[indices],packed_id)
    world=s['p'][1:]+s['origin']
    paint=s['paint'][1:]
    assert VERTEX.itemsize==24
    v=np.zeros(N,VERTEX)
    v['xyz']=original_vertices(identity)
    assert (v['xyz'][indices]-s['origin']).tobytes()==s['p'][1:].tobytes()
    lost=int(np.count_nonzero((world.reshape(-1,3)[at]!=v['xyz']).any(1)))
    values=paint.reshape(-1,4)[at]
    v['nt'][:,3]=values[:,3]
    v['u']=values[:,0]
    v['vw']=np.rint(values[:,1:3]*1024.)
    # The real F230 decoder initializes these non-window normals to (0.6,-0.8,0)
    # and SurveyVertex::quantize writes their signed bytes as zero.
    assert np.isin(v['nt'][:,3],[0,33,40,43,44]).all() and not v['nt'][:,:3].any()
    # Cross-check against the independent round-1 re-read of 06.z.
    abi=json.loads((X/'evidence/abi.json').read_text())['packed']
    for page in (14,15,16,18):
        original=abi['pages'][str(page)]
        vertices=v[identity>>32==page]
        assert len(vertices)==original['distinct_source_vertices']
        assert sha(vertices.tobytes())==original['selected_vertex_sha256']
    # Preserve relative order and original per-draw scope. Remapped starts are
    # offsets into the compact triangle/key table only, not original source IDs.
    groups=[]
    with (D1/'parent.csv').open() as fp:
        draws=[row for row in csv.DictReader(fp) if row['serial']=='325']
    assert len(draws)==36
    for j,row in enumerate(draws):
        pg,start,end=(int(row[k]) for k in ('page','first_index','end_index'))
        ids=np.flatnonzero((s['page'][1:]==pg)&(s['first'][1:]>=start)&(s['first'][1:]<end))
        if not len(ids): continue
        base=sum(g['count'] for g in groups)
        np.testing.assert_array_equal(ids,np.arange(base,base+len(ids)))
        groups.append(dict(draw=j,base=base,count=len(ids),page=pg,first_index=start,end_index=end))
    assert len(groups)==G and sum(g['count'] for g in groups)==T
    xy,w=project(v['xyz'][indices]-s['origin'])
    assert (xy-s['crop'].astype(np.float32)).tobytes()==s['xy'][1:].tobytes()
    assert w.tobytes()==s['w'][1:].tobytes()
    # float4 rows for origin, eye, right* (unscaled), up, forward, and sx/sy/near.
    cam=np.zeros((6,4),'<f4')
    cam[0,:3]=s['origin']; cam[1,:3]=s['eye']; cam[2:5,:3]=s['basis']
    sy=np.float32(1/np.tan(np.deg2rad(19.5)))
    cam[5,:3]=(sy/np.float32(2853/2007),sy,.55)
    header=struct.pack('<8s6I',MAGIC,N,T,G,128,96,24)
    ranges=b''.join(struct.pack('<4I',g['base'],g['count'],g['page'],g['draw']) for g in groups)
    parts=dict(header=header,camera=cam.tobytes(),ranges=ranges,vertices=v.tobytes(),
               indices=indices.tobytes(),keys=source.astype('<u4').tobytes())
    raw=b''.join(parts.values())
    offsets={}
    pos=0
    for key,section in parts.items():
        offsets[key]=dict(offset=pos,length=len(section),sha256=sha(section))
        pos+=len(section)
    assert pos==len(raw)
    metadata=dict(inputs=frozen,draws=groups,vertex_count=N,triangle_count=T,
                  world_vertices_losing_bits_if_recovered_by_addition=lost,
                  serialized_input='geometry, source keys, camera, compact indices and draw ranges only',
                  file_bytes=len(raw),sha256=sha(raw),fnv1a64=checksum(raw),sections=offsets)
    return raw,(json.dumps(metadata,indent=2,sort_keys=True)+'\n').encode()

if __name__=='__main__':
    assert sys.argv[1:] in ([],['--emit'])
    raw,meta=build()
    for filename,data in [('source.bin',raw),('source.json',meta)]:
        path=ROOT/filename
        if '--emit' in sys.argv:
            with path.open('xb') as fp: fp.write(data)
        assert path.read_bytes()==data,filename
        print(filename,len(data),sha(data))
