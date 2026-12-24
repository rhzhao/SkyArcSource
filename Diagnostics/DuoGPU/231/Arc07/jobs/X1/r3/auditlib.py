"""Shared routines for Arc07 X1 R3. Generation is opt-in, checking is read-only."""
from pathlib import Path
import csv, gzip, hashlib, io, json, os, struct, sys, zlib
import numpy as np
if not __debug__:
    raise RuntimeError('Do not use python -O')
R=Path(__file__).resolve().parent
X=R.parent
D=R.parents[2]
O=D.parents[1]/'228/F406'
G=O/'work/f230/graphics'
D1=D/'jobs/D1/r2/data'
D2=D/'jobs/D2/r2'
MAC=D/'maclab'
FMSL=G/'src/apple/bench219/F/daylight.metal'
PACK=G/'assets/atlas152/06.z'
T,N=43871,87967
V=np.dtype([('xyz','<f4',(3,)),('nt','i1',(4,)),('u','<f4'),('vw','<i2',(2,))])
U=np.dtype([('page','<u4'),('index','<u4'),('vertex',V)])
assert V.itemsize==24 and U.itemsize==32
assert [V.fields[n][1] for n in V.names]==[0,12,16,20]
W,H=128,96
X0,Y0=704,640
NS=W*H
mode=sys.argv[1:]
inputs={}
outputs={}
def sha(data):
    return hashlib.sha256(data).hexdigest()
def read(p,pin=None):
    data=p.read_bytes()
    val=sha(data)
    if pin:
        assert pin==val,p.name
    name=os.path.relpath(p,R)
    inputs[name]=val
    return data
def rows(p,pin=None):
    return list(csv.DictReader(io.StringIO(read(p,pin).decode('utf-8'))))
def put(name,buf):
    assert Path(name).name==name and mode in ([],['--check'],['--emit'])
    p=R/name
    if isinstance(buf,str):buf=buf.encode('utf-8')
    if mode==['--emit'] and not p.exists():
        with p.open('xb') as fp:fp.write(buf)
    assert p.read_bytes()==buf,name
    outputs[name]=dict(bytes=len(buf),sha256=sha(buf))
def csvdata(head,it,gz=False):
    out=io.StringIO()
    w=csv.writer(out,lineterminator='\n')
    w.writerow(head.split())
    w.writerows(it)
    buf=out.getvalue().encode('ascii')
    if not gz:return buf
    buf2=io.BytesIO()
    with gzip.GzipFile(filename='',mode='wb',fileobj=buf2,mtime=0,compresslevel=4) as fp:fp.write(buf)
    return buf2.getvalue()
def done(name,stats):
    report=dict(data=stats,inputs=inputs,outputs=outputs)
    put(name,json.dumps(report,sort_keys=True,indent=2,allow_nan=False)+'\n')
    print('verified',name,outputs[name]['sha256'])
def sample():
    raw=read(X/'sample.npz','714a3ac84b95cfdeb2a3a24859a4474b776170175e8324ddac58da9ddda36065')
    with np.load(io.BytesIO(raw),allow_pickle=False) as data:
        s={k:data[k] for k in data.files}
    assert tuple(s['crop'])==(X0,Y0) and len(s['first'])==T+1
    return s
def source(page,first):
    pg=np.asarray(page,dtype='<u4')
    start=np.asarray(first,dtype='<u4')
    assert (start%3==0).all() and (start//3<0xffffff).all() and (pg<256).all()
    return np.where(pg!=0,(pg<<24)|(start//3+1),0).astype('<u4')
def geometry():
    q=np.frombuffer(read(D1/'sample-vp.f32'),'<f4')
    tri=q[22:].reshape(T,4,10)[:,:3]
    origin,eye,vp=q[:3],q[3:6],q[6:22]
    assert (tri[:,:,:3]-origin).tobytes()==tri[:,:,3:6].tobytes()
    return tri,origin,eye,vp
def check_f():
    raw=read(FMSL,'d9148967f64ce605b3cbac2dcfeda91934b2ad2a6ac4b8209141c321d0a47378')
    return raw.decode()
def readback(arm,kind):
    a=read(MAC/'x1r2-01'/f'{arm}.{kind}.raw')
    return np.frombuffer(a,'<u4').reshape((NS,) if kind=='depth' else (NS,4))
def triplet(pixels):
    return [[int(i%W+X0),int(i//W+Y0)] for i in np.flatnonzero(pixels)[:3]]
