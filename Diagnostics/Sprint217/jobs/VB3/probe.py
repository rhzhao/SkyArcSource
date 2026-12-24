"""Read run records and small RGB neighborhoods only. No rendering, exports or full-image diffs."""
from pathlib import Path
import csv, hashlib, json, math, os, re, struct
from PIL import Image
out = Path(__file__).resolve().parent
os.environ['TMPDIR'] = str(out)
D = out.parents[1]
stock = D/'stock'
P = stock/'run/Checked-photo-2-base'
FX = D/'jobs/FX12'
def rows(p):
    with p.open(newline='') as fh:
        return list(csv.DictReader(fh))
def emit(name, records):
    with (out/name).open('w',newline='') as fh:
        wr=csv.DictWriter(fh, fieldnames=list(records[0]))
        wr.writeheader()
        wr.writerows(records)
def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
def fields(r,keys):
    return tuple(r[k] for k in keys.split())
def checksums(p):
    return {f:s for s,f in (r.split() for r in p.read_text().splitlines())}
def header(p):
    with p.open('rb') as fp:
        b=fp.read(26)
    assert b[:8]==b'\x89PNG\r\n\x1a\n' and b[12:16]==b'IHDR'
    assert struct.unpack('>IIBB',b[16:26])==(2853,2007,8,6),p
def total(data, keys):
    return [sum(int(r[k]) for r in data) for k in keys.split()]
def region(p,x,y,n):
    with Image.open(p) as im:
        assert im.mode=='RGBA'
        return list(im.crop((x-n,y-n,x+n+1,y+n+1)).getdata())
def delta(u,v):
    return tuple(u[c]-v[c] for c in range(3))
def mag(v):
    return max(map(abs,v))
def xy(i,x,y,n):
    return (x-n+i%(n*2+1),y-n+i//(n*2+1))

m=json.loads((P/'inputs.json').read_text())
assert m['aircraft']=='Arc07' and m['left_sea']==0 and m['right_sea']==1
assert m['base']=='AA' and m['control']==checksums(stock/'A1.sha256') and m['sources']==checksums(stock/'proof/M03stable/SHA256SUMS')
for k,path in [('control','AA'),('sources','M03stable')]:
    assert len(m[k])==7 and all(digest(stock/'proof'/path/name)==s for name,s in m[k].items())
assert (P/'ok').is_file() and 'test result: ok' in (P/'log').read_text()
raw,diff=rows(P/'raw.csv'),rows(P/'diff.csv')
assert len(raw)==len(diff)==224
legs = re.findall(r'leg\("([^"]+)", [\d.]+, ([\d.]+), (?:true|false)\)', (stock/'frozen/graphics/src/apple/route.rs').read_text())
assert len(legs)==14
assert (stock/'frozen/graphics/src/apple/route.rs').read_bytes()==(stock/'lab/graphics/src/apple/route.rs').read_bytes()
ids=[f'{i:02}' for i in range(1,57)]
assert m['spec']=='Checked:photo:2:'+','.join(str(int(i)) for i in ids)+':base'
for k in ('A','B','repeatAA','repeatBB'):
    expected=ids if len(k)==1 else [r['id'] for r in diff if r['pair']==k[-2:] and (int(r['n']) or int(r['alpha']))]
    files=sorted((P/k).glob('*.png'))
    assert [p.stem for p in files]==expected
    for p in files: header(p)
    print(k,len(files),expected if len(k)>1 else '')
static=[]
for i,id in enumerate(ids):
    r,d=raw[4*i:4*i+4],diff[4*i:4*i+4]
    leg,sec=legs[i%14]
    assert all(fields(t,'id ms weather vis lib quality')==(id,str(round(float(sec)*1000)),'0','0','hardware','2') for t in r+d)
    assert [t['pair'] for t in d]==['AA','BB','AB','AB2']
    for j,t in enumerate(r):
        assert fields(t,'slot arm rep frame serial pending sea')==(str(j),'ABBA'[j],'0','0',str(4*i+j+1),'false',str(int(j in (1,2))))
        assert t['skip']==str(int(id in ('10','24','38','52') and j in (1,2)))
    record=dict(id=id,period=i//14,leg=leg,ms=r[0]['ms'],weather=0,vis=0,B_skip=r[1]['skip'])
    record.update({t['pair']+'_'+k:t[k] for t in d for k in ('n','gt8','gt32','peak','x','y','alpha')})
    static.append(record)
assert (P/'log').read_text().count('211 clear elided mirror')==8
emit('static.csv',static)
for pair in ('AA','BB','AB','AB2'):
    subset=[t for t in diff if t['pair']==pair]
    print(pair,'nonzero',sum(int(r['n'])>0 for r in subset),'px,>8,>32,alpha',total(subset,'n gt8 gt32 alpha'),'max',max(int(t['peak']) for t in subset),'period px',[sum(int(t['n']) for t in subset[j:j+14]) for j in (0,14,28,42)])
print('AB both identical',[s['id'] for s in static if s['AB_n']==s['AB2_n']=='0'])
for id,x,y in [('12',865,1862),('21',1010,695),('45',792,671)]:
    radius=64
    a,b= [region(P/arm/(id+'.png'),x,y,radius) for arm in ('A','B')]
    c=region(P/('repeatBB' if id=='12' else 'repeatAA')/(id+'.png'),x,y,radius)
    a2,b2=(a,c) if id=='12' else (c,b)
    print(id,'center A,B,A2,B2',*[u[len(u)//2] for u in (a,b,a2,b2)])
    for label,u,v in [('AA',a2,a),('BB',b2,b),('AB',b,a),('AB2',b2,a2)]:
        changes={xy(i,x,y,radius):mag(delta(j,k)) for i,(j,k) in enumerate(zip(u,v)) if j!=k}
        if changes:
            print(id,label,len(changes),'max',max(changes.values()),'>8',sum(n>8 for n in changes.values()),'bbox',[(min(c),max(c)) for c in zip(*changes)])
    print(id,'all locally matched against other arm after self drift',sum(v!=u for u,v in zip(a,b) if id=='12') if id=='12' else sum(v!=u for u,v in zip(a2,b2)))
