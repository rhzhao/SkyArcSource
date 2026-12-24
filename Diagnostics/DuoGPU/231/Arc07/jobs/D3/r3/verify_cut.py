"""Independent small replay for the frozen 490 hardware observation. Python stdlib only.
No CPU geometry, no projections, no NumPy and no engine, test or device access.
Per-region output uses supplied CPU annotations separately from the image check."""
import csv,hashlib,io,os,sys
from collections import Counter
from pathlib import Path
J=Path(__file__).resolve().parent;D=J.parents[2]
if not __debug__:raise SystemExit('Assertions required')
W=1536;H=1081
M=D/'maclab'
def rows(p):
    with p.open() as f:return list(csv.DictReader(f))
def trace(run,mode):
    f=M/run
    cmd=rows(f/'draws.csv')
    arm=[i for i in rows(f/'routes.csv') if i['serial']=='490']
    assert list((x['rep'],x['role'],x['mode']) for x in arm)==[('0','warm',mode),('1','read',mode)]
    assert all(x['library']=='2' and x['active_draws']==x['switches']=='0' and x['pages']=='22' and
        x['shader']=='d9148967f64ce605b3cbac2dcfeda91934b2ad2a6ac4b8209141c321d0a47378' for x in arm)
    obs=[x for x in rows(f/'observed.csv') if x['serial']=='490']
    assert len(obs)==2 and obs[-1]['uploads']==obs[-1]['charged']=='0'
    assert all(x['sha']==arm[0]['shader'] and x['rt']==x['planar']=='true' and float(x['gpu_start'])<float(x['gpu_end']) and x['origin']=='F' for x in obs)
    out=[]
    for r in cmd:
        if r['serial']!='490':
            assert run.startswith('r2b-')
            continue
        assert r['rep']=='1' and r['alternate']=='0' and r['index_bytes']=='4'
        out.append(tuple(int(r[k]) for k in ('page','first_index','end_index')))
    mat=(f/'490-0001.bgra').read_bytes()
    assert len(mat)==W*H*4
    return out,mat
def digest(ordered):
    import json
    return hashlib.sha256(json.dumps(ordered,separators=(',',':')).encode()).hexdigest()
def shape(parent,child):
    it=iter(child);k=0
    for page,a,b in parent:
        assert a%3==b%3==0 and a<b
        while a<b:
            row=next(it,None)
            if not row or row[0]!=page or row[1]!=a or not a<row[2]<=b or row[2]%3:raise ValueError('bad parent coverage')
            a=row[2];k+=1
    if k!=len(child):raise ValueError('surplus')
def check_cut(parent,child):
    shape(parent,child)
    if parent[7]!=(7,0,1497126) or child!=[*parent[:7],(7,0,379401),(7,379401,1497126),*parent[8:]]:
        raise ValueError('wrong dose')
def class_of(c,t):
    if c==t and any(c):return 'same_signed'
    if any(c) and any(t):return 'different_signed'
    if any(c):return 'cut_only'
    if any(t):return 'tile_only'
    return 'neither'
def verify_images(a,b,c,t):
    if a!=b:raise ValueError('unstable F')
    if len(a)!=len(c) or len(a)!=len(t) or len(a)!=W*H*4:raise ValueError('wrong size')
    # Native packed equality skips unchanged pixels only. Signed deltas use individual bytes.
    A,C,T=[memoryview(v).cast('I') for v in (a,c,t)]
    for n in range(W*H):
        if A[n]==C[n]==T[n]:continue
        off=n*4
        delta=lambda v:tuple(v[off+k]-a[off+k] for k in range(4))
        cd,td=delta(c),delta(t)
        yield n%W,n//W,cd,td,class_of(cd,td)
def run():
    paths=M/'cut1-lock.sha256'
    for line in paths.read_text().splitlines():
        ref,p=line.split('  ',1)
        assert hashlib.sha256((D/p).read_bytes()).hexdigest()==ref
    p,a=trace('d3cut01-f1','F');q,b=trace('d3cut01-f2','F')
    u,c=trace('d3cut01-split','D3CUT');r,t=trace('r2b-tile','TILE')
    v,ref=trace('r2b-f2','F')
    assert p==q==v and a==b==ref
    assert (len(p),len(u),len(r))==(21,22,92)
    assert digest(p)=='be31118084327a0e8c19edd94b0776a77eac39a82aec4b24dec02678008cd7d0'
    assert (sum(b-a for _,a,b in p)//3)==2020203
    check_cut(p,u);shape(p,r)
    assert (7,379401,565695) in r
    report={(int(d['x']),int(d['y'])):d for d in rows(J/'cut_points.csv')}
    labels=Counter();regions=Counter();ps=[0,0,0];over2=over8=0;n=0
    for x,y,cd,td,k in verify_images(a,b,c,t):
        key=report.pop((x,y));n+=1
        for k0,d in [('cut',cd),('tile',td),('cut_minus_tile',tuple(v-w for v,w in zip(cd,td)))]:
            assert tuple(int(key[k0+s]) for s in 'BGRA')==d
        assert k==key['class'] and not cd[3] and not td[3]
        labels[k]+=1;regions[key['region'],k]+=1
        m=max(map(abs,cd));over2+=int(m>2);over8+=int(m>8)
        if m>ps[0]:ps=[m,x,y]
    assert not report and n==1146
    assert labels=={'same_signed':591,'cut_only':23,'tile_only':532} and ps==[64,1121,327]
    for row in rows(J/'cut_regions.csv'):
        for k in ('same_signed','different_signed','cut_only','tile_only'):
            assert int(row[k])==(labels[k] if row['region']=='all' else regions[row['region'],k])
    print('F / cut / TILE = 21 / 22 / 92 ordered facade draws, identical coverage 2020203 triangles')
    print('Signed BGRA differences',dict(labels),'cut peak',ps,'over2',over2,'over8',over8)
    # Faults in memory only. One valid-coverage offset shift must still fail the exact control.
    altered=u.copy();altered[7:9]=[(7,0,379404),(7,379404,1497126)]
    shape(p,altered)
    bad=[altered,u[:-1],u+[u[-1]],[*u[:7],u[8],u[7],*u[9:]],p,r]
    for seq in bad:
        try:check_cut(p,seq)
        except ValueError:pass
        else:raise RuntimeError('accepted bad split')
    for v in [(a,c,c,t),(a,b,c[:-1],t)]:
        try:next(verify_images(*v))
        except ValueError:pass
        else:raise RuntimeError('accepted mismatched input')
    assert class_of((3,-1,2,0),(-3,1,-2,0))=='different_signed'
    assert class_of((3,-1,2,0),(2,-1,3,0))=='different_signed'
    assert class_of((0,0,0,1),(0,0,0,0))=='cut_only'
    print('11 controls passed, including shifted boundary, sign, B/R swap and alpha-only')
if __name__=='__main__':run()
