"""Locked read-only helpers, no shell, project import or GPU calls."""
import csv, json, io, hashlib, sys, os, struct, zlib
from collections import Counter, defaultdict
from pathlib import Path
import numpy as np
if not __debug__ or not sys.dont_write_bytecode: raise RuntimeError("Run python3 -B without -O")
R=Path(__file__).resolve().parent
X=R.parent
D=R.parents[2]
M=D/'maclab'
O=D.parents[1]/'228/F406'
G=O/'work/f230/graphics'
T=D/'tools/watch2'
PIN='925866cf4d0b69d267e65b5ddc30cc0a4b1cb0d97e98ac9430b005eb6b52f359'
MSL='416d9094273ccb24aaeee73feb69a2784395daf49591ce83b0a522adc4239cd7'
FMSL='d9148967f64ce605b3cbac2dcfeda91934b2ad2a6ac4b8209141c321d0a47378'
W,H=1536,1081
P=W*H
SMOKE=(322,558,610)
FULL=(211,296,314,317,318,322,325,333,490,523,524,530,534,545,550,558,565,575,610)
SH=19
MASK=(1<<SH)-1
HIGH=1<<31
USE=1<<30
SID=USE-1
GEO=0xffffff
L,MAT=0x7fffffff,127
ARCH=[14,15,16,18]
F=np.float32
U=np.uint32
inputs={}
outputs={}
def sha(raw):return hashlib.sha256(raw).hexdigest()
def read(path,expected=None):
    raw=path.read_bytes()
    sig=sha(raw)
    if expected:assert sig==expected,(path.name,sig)
    name=os.path.relpath(path,R)
    assert inputs.setdefault(name,sig)==sig
    return raw
def csvrows(path,pin=None):
    return list(csv.DictReader(io.StringIO(read(path,pin).decode())))
def asjson(path):return json.loads(read(path))
def put(name,data):
    p=R/name
    assert p.parent==R
    if isinstance(data,str):data=data.encode()
    if '--emit' in sys.argv and not p.exists():
        with p.open('xb') as out:out.write(data)
    assert p.read_bytes()==data,name
    outputs[name]=dict(bytes=len(data),sha256=sha(data))
def publish(name,data,head=None):
    if head is None:head=list(data[0])
    b=io.StringIO()
    w=csv.DictWriter(b,fieldnames=head,lineterminator='\n')
    w.writeheader()
    w.writerows(data)
    put(name,b.getvalue())
def finish(name,data):
    d=dict(input_files=inputs,artifacts=outputs,results=data)
    put(name,json.dumps(d,indent=2,sort_keys=True,allow_nan=False)+'\n')
    print(name,outputs[name]['sha256'])
def base_lock():
    for line in read(M/'watch2-lock.sha256',PIN).decode().splitlines():
        h,path=line.split('  ',1)
        read(D/path,h)
def count(x):return int(np.count_nonzero(x))
def hx(x):return f'{int(x):08x}'
def fhex(x):return struct.unpack('<f',struct.pack('<I',int(x)))[0]
def xyz(idx):return int(idx)%W,int(idx)//W
def vkey(pg,t):return (int(pg)<<24)|(int(t)+1)
def search_key(k):
    pg=(int(k)>>SH)&31
    t=int(k)&MASK
    return pg,t
def fixed(group='obs02-W'):
    data=read(M/group/'fixed.txt')
    vals={v.split('=')[0]:v.split('=')[1].split(':') for v in data.decode().splitlines()}
    city,terrain=[int(vals[k][0].split(',')[0]) for k in ('city','terrain')]
    assert city==3720158 and terrain==1318380 and int(vals['surfaces'][0])==16*city
    pages={}
    for pg in range(1,23):
        a,h,b,hi,n,s,k,v,fac,i=vals['page'+str(pg)]
        assert fac=='true' and s==k=='0'
        width=2 if i=='0' else 4
        assert (int(n)%3==0 and int(a)==int(v)*24 and int(b)==int(n)*width)
        pages[pg]=dict(vertices=int(v),triangles=int(n)//3,width=width,vertex_sha=h,index_sha=hi)
    return pages,city,terrain
BATCHES={'smoke':(('obs02-W','obs03-C'),SMOKE,1),
         'formal':(('obs1-F','obs2-W','obs3-C'),FULL,4)}
LOCKS={'formal':('observe-lock.sha256','e9f22b3b0223b57752b920a8725c3a74a8e08a2c73c9de84dafba48c78c3aa5e')}
def check_batch(name):
    base_lock()
    if name in LOCKS:
        fn,checksum=LOCKS[name]
        for line in read(M/fn,checksum).decode().splitlines():
            h,p=line.split('  ',1)
            read(D/p,h)
    return BATCHES[name]
def batch_arg():
    assert len(sys.argv)==3 and sys.argv[1] in BATCHES and sys.argv[2] in ['--emit','--check','--trial']
    return sys.argv[1]
def fpath(group,sn,rep,tag):
    stem=f'{sn}-{rep:04d}'
    root=M/group
    if tag in ('main','planar','post'):
        return (root if tag=='post' else root/tag)/(stem+'.bgra')
    return root/'data'/(stem+'-'+tag+'.bin')
SAVED=('globals','rev','tiles','traffic','fine','cloud','shadow','leaves')
ZDATA=('mainZ','planarZ')
IMAGE=('main','post','planar')
AUX=('a','b','c','d','e')
NWORD=dict(a=4,b=4,c=4,d=2,e=1)
FIELDS='key bound start_x start_y start_z dir_x dir_y dir_z first ordered terrain first_depth ordered_depth exposure terrain_d'.split()
BATCHES['repeat']=(('obs4-W',),FULL,4)
LOCKS['repeat']=('observe-repeat-lock.sha256','e536a42608d8e3639e02f32fef40da3793afc266f2888badf948c97318c96b18')
