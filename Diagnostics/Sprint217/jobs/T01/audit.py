from pathlib import Path
import json, csv, hashlib
from collections import defaultdict
from statistics import median as med
J=Path(__file__).resolve().parent
D=J.parents[1]
ids=['27','23','24','10']
def rows(p):return list(csv.DictReader(p.open()))
def save(name,items):
    with (J/name).open('w') as f:
        w=csv.DictWriter(f,fieldnames=list(items[0]))
        w.writeheader()
        w.writerows(items)
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def pct(xs,p):
    xs=sorted(xs)
    k=p*(len(xs)-1)
    i=int(k)
    return xs[i]+(k-i)*(xs[i+1]-xs[i])
lib='hardware.metal'
a,b=[sha(p/lib) for p in (D/'baseline',D/'proof/M03stable')]
exe=json.loads((D/'run/AA-time-2-cal/inputs.json').read_text())['binary']
arms={(a,0):'A',(a,1):'SEA',(b,0):'M03stable',(b,1):'B'}
inventory=[]
for p in sorted((D/'run').glob('*-time-2-*')):
    if not (p/'ok').exists():continue
    x=json.loads((p/'inputs.json').read_text())
    l=arms.get((x['control'][lib],x['left_sea']),'other')
    r=arms.get((x['sources'][lib],x['right_sea']),'other')
    inventory.append(dict(run=p.name,left=l,right=r,same_binary=int(exe==x['binary']),raw=sha(p/'raw.csv')))
save('inventory.csv',inventory)
groups=defaultdict(list)
blocks=[]
meta={}
for run in inventory:
    tag=run['left']+run['right']
    if tag not in ('AA','AB','BB'):continue
    p=D/'run'/run['run']
    batch=p.name.split('-')[-1]
    if batch not in ['cal','clean','repeat3']:continue
    log=(p/'log').read_text()
    assert run['same_binary'] and 'M5 Pro 2853x2007' in log and 'hardware RT • 5038538' in log
    raw=rows(p/'raw.csv')
    for id in ids:
        for rep in range(4):
            t=[f for f in raw if f['id']==id and int(f['rep'])==rep]
            order=['ABBA','BAAB'][rep%2]
            assert len(t)==32
            for i,f in enumerate(t):
                assert f['arm']==order[i//8] and int(f['frame'])==3+i%8 and int(f['slot'])==i//8
                assert int(f['serial'])==i+int(t[0]['serial']) and f['pending']=='false'
                assert int(f['sea'])==(tag['AB'.index(f['arm'])]=='B')
                assert (f['weather'],f['vis'],f['quality'],f['lib'])==('0','0','2','hardware')
                assert meta.setdefault(id,f['ms'])==f['ms']
            heat=sorted({f['heat'] for f in t})
            s=[med(float(f['gpu_ms']) for f in t[i:i+8]) for i in range(0,32,8)]
            d,e=[abs(s[j]-s[i])/min(s[i],s[j]) for i,j in [(0,3),(1,2)]]
            A,B=[med(v for v,c in zip(s,order) if c==arm) for arm in 'AB']
            ok=len(heat)==1 and max(d,e)<.10
            z=dict(batch=batch,tag=tag,id=id,ms=t[0]['ms'],rep=rep,order=order,heat='/'.join(heat),outer=d,inner=e,ok=int(ok),A=A,B=B,gain=A-B)
            blocks.append(z)
            if ok:
                for key in (batch,'all'):
                    groups[key,tag,id,z['heat']].append((z,t))
save('blocks.csv',blocks)
assert {z['heat'] for z in blocks}=={'1'}
result=[]
for batch in ('cal','clean','repeat3','all'):
    for id in ids:
        def select(tag):return groups[batch,tag,id,'1']
        def count(tag):
            return '/'.join(str(sum(z['order']==o for z,t in select(tag))) for o in ('ABBA','BAAB'))
        def agg(xs,fn=med):return fn(xs) if xs else None
        def noise(tag):return agg([abs(z['gain']) for z,t in select(tag)],max)
        t=select('AB')
        z=dict(batch=batch,id=id,AA=count('AA'),BB=count('BB'),AB=count('AB'),noise=noise('AA'),bbnoise=noise('BB'))
        for o in ('ABBA','BAAB','both'):
            z[o]=agg([q['gain'] for q,f in t if o=='both' or q['order']==o])
        z['min']=agg([q['gain'] for q,f in t],min)
        base=agg([q['A'] for q,f in t])
        z['gate']=max(.5,.03*base,z['noise']) if base and z['noise']!=None else None
        for arm in 'AB':
            data=[f for q,tt in t for f in tt if f['arm']==arm]
            z['skip'+arm]=sum(int(f['skip']) for f in data)
            for k in ('gpu_ms','encode_ms'):
                x=[float(f[k]) for f in data]
                for u in (50,95,99):
                    z[k+str(u)+arm]=pct(x,u/100) if x else None
        result.append({k:round(v,5) if isinstance(v,float) else v for k,v in z.items()})
save('summary.csv',result)
p=D/'run/Checked-stages-2-base'
frames={(f['id'],f['serial']):f for f in rows(p/'raw.csv')}
st=defaultdict(dict)
for q in rows(p/'stages.csv'):
    if q['id'] in ids:st[q['id'],q['repeat']][q['stage']]=q
out=[]
for key,v in st.items():
    f=frames[key]
    s=v['Survey and flight']
    m=v.get('Planar reflection')
    assert not int(f["skip"]) or m is None
    def interval(q,stage):
        x=float(q[stage+'_start_ms'])
        return x,x+float(q[stage+'_ms'])
    overlap=0
    if m:
        x,y=interval(m,'f')
        u,w=interval(s,'v')
        overlap=max(0,min(y,w)-max(x,u))
    out.append(dict(id=key[0],serial=key[1],arm=f['arm'],skip=f['skip'],main_f=s['f_ms'],mirror_f=m and m['f_ms'],overlap=round(overlap,6)))
save('overlap.csv',out)
for id in ids:
    for arm in 'AB':
        data=[r for r in out if r['id']==id and r['arm']==arm]
        assert len(data)==8
        print(id,arm,'mirror',sum(bool(r['mirror_f']) for r in data),'median overlap',med(r['overlap'] for r in data),'median main_f',med(float(r['main_f']) for r in data))
for run in inventory:
    if run['left']!=run['right'] and run['right']=='B':
        print(run['run'],sum(not z['ok'] for z in blocks if z['batch']==run['run'].split('-')[-1] and z['tag']=='AB'),'drops')
for c in ['cal1','cal2']:
    check=0
    for r in rows(D/c/'blocks.csv'):
        if r['id'] in ids and r['quality']=='2' and r['job'] in [x['run'] for x in inventory if x['right']!='other']:
            z=next(z for z in blocks if z['id']==r['id'] and z['rep']==int(r['rep']) and z['tag']==r['left']+r['right'] and z['batch']==r['job'].split('-')[-1])
            assert abs(z['gain']-float(r['gain']))<1e-6 and z['ok']==int(r['valid'])
            check+=1
    print(c,check,'matched')
