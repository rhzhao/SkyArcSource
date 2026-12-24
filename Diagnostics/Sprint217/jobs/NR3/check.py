from pathlib import Path
import csv,json,struct,statistics as st,collections
O=Path(__file__).resolve().parent
D=O.parents[1]/'run'
def read(p):
    with p.open() as f:return list(csv.DictReader(f))
def dump(name,data):
    with (O/name).open('w') as f:
        w=csv.DictWriter(f,fieldnames=data[0]);w.writeheader();w.writerows(data)
med=st.median
def pct(a,p):return st.quantiles(a,n=100,method='inclusive')[p-1]
def key(r):return tuple(r[x] for x in 'id ms weather vis lib quality'.split())
blocks=[];rows=[];controls=collections.defaultdict(list)
ref=json.loads((D/'BBXvsXBB-time-2-cal/inputs.json').read_text())
def fetch(p):
    j=json.loads((p/'inputs.json').read_text())
    assert (p/'ok').exists() and all(j[k]==ref[k] for k in ('base','binary','control','left_sea','right_sea'))
    log=(p/'log').read_text()
    assert all(s in log for s in ['1 passed','Apple M5 Pro 2853x2007','hardware RT • 5038538 triangles'])
    rr=read(p/'raw.csv')
    assert all(r['quality']=='2' and r['sea']=='1' and int(r['serial'])==i+1 for i,r in enumerate(rr))
    return j['sources'],rr
def enough(b):return len(b)>=3 and len(set(a['order'] for a in b))==2
for tag in ['cal','clean','repeat3']+[f'S{i:02}' for i in range(1,14)]:
    ctrl=not tag.startswith('S')
    p=D/('BBXvsXBB-time-2-'+tag if ctrl else 'BBXvsXMix'+tag+'-time-2-screen')
    src,t=fetch(p)
    if ctrl:assert src==ref['control']
    else:
        q=D/p.name.replace('-time-','-photo-')
        src2,ph=fetch(q);diff=read(q/'diff.csv')
        assert src==src2 and set(map(key,t))==set(map(key,ph))==set(map(key,diff))
    for k in dict.fromkeys(map(key,t)):
        cam=k[0]
        part=[r for r in t if key(r)==k]
        assert len(part)==128
        ok=[]
        for rep in range(4):
            rr=part[rep*32:rep*32+32]
            order=['ABBA','BAAB'][rep%2]
            assert all((int(r['rep']),int(r['slot']),int(r['frame']),r['arm'])==(rep,i//8,i%8+3,order[i//8]) for i,r in enumerate(rr))
            times=[float(r['gpu_ms']) for r in rr]
            assert min(times)>0
            s=[med(times[i:i+8]) for i in range(0,32,8)]
            dr=max(abs(s[i]-s[3-i])/min(s[i],s[3-i]) for i in (0,1))
            h=','.join(sorted(set(r['heat'] for r in rr)))
            a,b=[med(v for v,c in zip(s,order) if c==x) for x in 'AB']
            block=dict(job=p.name,id=cam,rep=rep,order=order,heat=h,drift=dr,valid=dr<.1 and h in '0123' and len(h)==1,base=a,mix=b,gain=a-b)
            blocks.append(block)
            if block['valid']:ok.append(block)
        assert len(set(r['heat'] for r in part))==1
        h=part[0]['heat']
        if ctrl:controls[k,h]+=ok;continue
        pics=[r for r in diff if key(r)==k]
        assert [r['pair'] for r in pics]==['AA','BB','AB','AB2']
        assert ''.join(r['arm'] for r in ph if key(r)==k)=='ABBA'
        for sub in ['A','B']+['repeat'+r['pair'] for r in pics[:2] if int(r['n'])]:
            with (q/sub/(cam+'.png')).open('rb') as f:
                buf=f.read(24);assert buf[:8]==b'\x89PNG\r\n\x1a\n' and struct.unpack('>II',buf[16:])==(2853,2007)
        bb=controls[k,h];noise=max((abs(x['gain']) for x in bb),default=None)
        gain=med(x['gain'] for x in ok) if ok else None
        a=med(x['base'] for x in ok) if ok else None
        verdict='short' if not enough(ok) else 'noBB' if not enough(bb) else 'noise'
        if verdict=='noise' and abs(gain)>max(.5,.03*a,noise) and all(gain*x['gain']>0 for x in ok):verdict='gain' if gain>0 else 'loss'
        tail={}
        if ok:
            for arm in 'AB':
                ts=[float(r['gpu_ms']) for r in part if r['arm']==arm and int(r['rep']) in [x['rep'] for x in ok]]
                for j in [95,99]:tail[f'p{j}{arm}']=pct(ts,j)
        rows.append(dict(tag=tag,id=cam,ms=k[1],weather=k[2],vis=k[3],lib=k[4],heat=h,n=len(ok),nbb=len(bb),noise=noise,base=a,gain=gain,pct=100*gain/a if a else None,pos=sum(x['gain']>0 for x in ok),verdict=verdict,**tail,**{r['pair']:r['n'] for r in pics},peak=max(int(r['peak']) for r in pics)))
dump('blocks.csv',blocks);dump('screen.csv',rows)
print(collections.Counter(x['verdict'] for x in rows))
for r in rows:print(*(round(v,3) if isinstance(v,float) else v for k,v in r.items() if k in ('tag','id','n','nbb','noise','gain','pct','pos','verdict','peak')))
