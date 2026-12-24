"""X1 R6. CPU-only, no dependency on any other reduction."""
import sys,os,io,struct,hashlib,csv,json,math,zlib,itertools
from collections import defaultdict,Counter
from pathlib import Path
if not __debug__ or not sys.dont_write_bytecode:raise RuntimeError('requires python3 -B')
R=Path(__file__).resolve().parent
D=R.parents[2]
M=D/'maclab'
T=D/'tools/norm6'
X=R.parent
R5=X/'r5'
R4=X/'r4'
W,H=1536,1081
P=W*H
SM=768*541
SER=(211,296,314,317,318,322,325,333,490,523,524,530,534,545,550,558,565,575,610)
GROUPS=('n62-N','n64-N')
REPS=range(4)
FRAMES=[(g,r) for g in GROUPS for r in REPS]
PAIRS=[(i,j) for i,j in itertools.combinations(range(4),2)]+[(i+4,j+4) for i,j in itertools.combinations(range(4),2)]+[(i,i+4) for i in range(4)]
FF='d9148967f64ce605b3cbac2dcfeda91934b2ad2a6ac4b8209141c321d0a47378'
NF='e7d52e52aae3c51d2998e56f353fec8865b87b0b3ecc95bad13e83dc6b1eb19d'
LOCK='8047168795854c696db6945175d0a153c803b42215ee87c075ac419e7258e90d'
SAVED='globals rev tiles traffic fine cloud shadow leaves'.split()
DEPTH=['mainZ','planarZ']
AUX=dict(a=4,b=4,c=4,d=2,e=1)
IMAGES=['main','planar']
TAGS=SAVED+DEPTH+list(AUX)
NAMES='key px py pz dx_x dx_y dx_z dy_x dy_y dy_z nx ny nz fp paint_w'.split()
NS='geom tag branch local dx dy normal footprint paint aux main derivative main_and_derivative main_and_aux no_key_main'.split()
assert len(NAMES)==sum(AUX.values())==15
GEO=0xffffff
HI=1<<31
TRI=(1<<19)-1
TARGET={79464,79465,79480,79481}
def sha(b):return hashlib.sha256(b).hexdigest()
def read(p,pin=None):
    a=p.read_bytes()
    if pin:assert sha(a)==pin,p
    return a
def rows(p,pin=None):
    return list(csv.DictReader(io.StringIO(read(p,pin).decode())))
def put(name,b):
    f=R/name
    assert f.parent==R and not f.is_symlink()
    if isinstance(b,str):b=b.encode()
    if '--emit' in sys.argv and not f.exists():
        with f.open('xb') as w:w.write(b)
    assert f.read_bytes()==b,name
    print(name,len(b),sha(b),flush=True)
def save(name,items,fields=None):
    buf=io.StringIO()
    w=csv.DictWriter(buf,fieldnames=fields or list(items[0]),lineterminator='\n')
    w.writeheader()
    w.writerows(items)
    put(name,buf.getvalue())
def savej(name,o):
    put(name,json.dumps(o,allow_nan=False,sort_keys=True,indent=2,ensure_ascii=False)+'\n')
def fname(g,s,r,t):
    stem=f'{s}-{r:04d}'
    p=M/g
    if t in IMAGES:return p/t/(stem+'.bgra')
    return p/'data'/(stem+'-'+t+'.bin')
def focus():
    a=rows(R5/'neighbours558.csv','5c95a821c30652d68ff581340de8debbb471b6ad617d06e488645b1ac83ad1a9')
    b=rows(R4/'same-changed.csv','2be6903369afaa79c444506bab9d863016660f969ba1e7f4124ed15c0e03a993')
    old={int(x['y'])*W+int(x['x']):x for x in a}
    six={int(x['y'])*W+int(x['x']) for x in b if int(x['serial'])==558}
    assert len(old)==258 and len(six)==6 and six<=set(old)
    assert Counter(x['case'] for x in a)=={'neither':221,'both':8,'aux_only':29}
    return old,six
def pages():
    data=rows(R5/'pages.csv','0d8430049724752a641e3d64bd27da14708975e402183b293b236804dd2ec558')
    assert len(data)==22 and [int(i['page']) for i in data]==list(range(1,23))
    return {int(i['page']):i for i in data}
def hist(s,k):
    x,y=k%W,k//W
    return dict(serial=s,x=x,y=y)
def hex8(x):return f'{int(x):08x}'
def hx(a):return ' '.join(map(hex8,a))
def f(w):return struct.unpack('<f',struct.pack('<I',w))[0]
def bits(x):return struct.unpack('<I',struct.pack('<f',x))[0]
def fl(x):return f(bits(x))
def color(w):return struct.unpack('<4B',struct.pack('<I',w))
def signed(u,v):return tuple(b-a for a,b in zip(color(u),color(v)))
def test_valid(v):
    assert len(v)==15
    k=v[0]
    if not k:
        assert not any(v)
        return
    assert 1<=((k>>19)&31)<=22
    assert all(math.isfinite(f(w)) for w in v[1:])
    mat=round(f(v[14]))
    assert (k>>24)&127==(mat if 0<=mat<127 else 127)
    assert f(v[13])>=fl(.01)
def delta(a,b,c0,c1):
    if a is None or b is None or len(a)!=15 or len(b)!=15:
        raise ValueError('No complete pair of N words')
    mask=a[0]^b[0]
    dif=[int(u!=v) for u,v in zip(a,b)]
    der=any(dif[4:10])
    main=c0!=c1
    d=dict(zip(NS,map(int,[bool(mask&GEO),bool(mask&0x7f000000),bool(mask&HI),
        any(dif[1:4]),any(dif[4:7]),any(dif[7:10]),any(dif[10:13]),
        dif[13],dif[14],any(dif),main,der,main and der,main and any(dif),main and a[0]==b[0]==0])))
    d.update({'word_'+n:x for n,x in zip(NAMES,dif)})
    return d
def mode():
    assert len(sys.argv)==2 and sys.argv[1] in ('--emit','--check') and Path(os.environ['TMPDIR']).resolve()==R/'tmp'
