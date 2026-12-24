"""Arc07 D3 offline. All writes are identical-or-create below one fresh job folder."""
from pathlib import Path
from collections import Counter,defaultdict
import csv,hashlib,json,os,io,struct,sys
J=Path(__file__).resolve().parent
R=J.parent/'r2';D=J.parents[2];G=D.parents[1]
L=D/'work/labmac/graphics/src/apple'
B=G/'228/F406/work/f230/graphics'
A=B/'src/apple'
M=D/'maclab'
C=D/'jobs/D1/r2/data'
S=D/'jobs/A1'
W,H=1536,1081
fixed=(211,325,490,565,610)
F='d9148967f64ce605b3cbac2dcfeda91934b2ad2a6ac4b8209141c321d0a47378'
if not __debug__ or J != Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/D3/r3'):
    raise SystemExit('root or optimization mismatch')
os.environ.update(TMPDIR=str(J),PYTHONDONTWRITEBYTECODE='1',CARGO_NET_OFFLINE='true')
def sha(raw):return hashlib.sha256(raw).hexdigest()
def csvread(raw):
    r=csv.DictReader(io.StringIO(raw.decode('utf-8-sig')))
    assert r.fieldnames and len(set(r.fieldnames))==len(r.fieldnames)
    out=list(r);assert out and all(None not in x and None not in x.values() for x in out)
    return out
def rows(p):return csvread(p.read_bytes())
def f32(v):return struct.pack('<f',float(v))
def save(name,content):
    p=J/name
    assert p.resolve().parent==J
    raw=content.encode() if isinstance(content,str) else content
    if p.exists():
        assert p.read_bytes()==raw,('old result mismatch',name)
    else:
        with p.open('xb') as f:f.write(raw)
def table(name,fields,data):
    f=io.StringIO()
    w=csv.writer(f,lineterminator='\n')
    fields=fields.split(',')
    w.writerow(fields)
    for row in data:
        assert len(row)==len(fields),(name,row)
        w.writerow(row)
    save(name,f.getvalue())
def listed(paths,name):
    # Relative to this job. External files are read-only.
    f=''.join(f'{sha(p.read_bytes())}  {os.path.relpath(p,J)}\n' for p in sorted(set(paths)))
    save(name,f)
def groups(path):
    g=defaultdict(list)
    for x in rows(path):
        d={k:int(v) for k,v in x.items()}
        g[d['serial']].append(d)
    return dict(g)
def triple(d):return tuple(d[k] for k in ('page','first_index','end_index'))
def cuts(d):return (*triple(d),d['index_bytes'])
def seqhash(g):return sha(json.dumps([triple(d) for d in g],separators=(',',':')).encode())
def hostrows(w):
    return [(int(d['serial']),int(d['rep']),int(d['page']),int(d['first_index']),int(d['end_index']),int(d['index_bytes']),int(d['alternate'])) for d in w]
def only490():
    r=groups(R/'expected_f.csv')[490]
    assert len(r)==21 and cuts(r[7])==(7,0,1497126,4)
    a,b=dict(r[7]),dict(r[7])
    a.update(end_index=379401,index_count=379401,triangles=126467,tile_last0=1)
    b.update(first_index=379401,index_count=1117725,triangles=372575,byte_offset=1517604,tile_first0=2)
    out=[dict(x,draw0=i) for i,x in enumerate([*r[:7],a,b,*r[8:]])]
    assert sum(x['triangles'] for x in out)==2020203
    return out
