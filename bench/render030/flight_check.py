"""Build 217 Arc07, a second reading of the q2 flight records from the release archive.
Run after package_evidence.py raw tables source. Without --write it only verifies CSVs.
"""
from pathlib import Path
from statistics import mean,median
from collections import defaultdict,Counter
from math import isclose,ceil
import json, csv, sys, hashlib
here=Path(__file__).resolve().parent
E=here.parent if here.name=='Scripts' else Path('/Volumes/SkyArcStorage/Deliveries/Sprint217/Evidence')
def table(p):
    with p.open() as f:return list(csv.DictReader(f))
def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
def save(name,rows):
    p=E/'Track'/name
    if '--write' in sys.argv and not p.exists():
        with p.open('x',newline='') as f:
            w=csv.DictWriter(f,fieldnames=list(rows[0])); w.writeheader();w.writerows(rows)
    assert table(p)==[{k:str(v) for k,v in row.items()} for row in rows],p
def pct(xs,per):
    xs=sorted(xs);pos=(len(xs)-1)*per; i=int(pos)
    return xs[i]+(xs[ceil(pos)]-xs[i])*(pos-i)
def same(a,b):
    assert isclose(float(a),float(b),abs_tol=1e-6),(a,b)
def metrics(source,tag):
    nora=tag.startswith('Nora')
    hashes={v:{x.name:sha(x) for x in (E/'Programs'/v).glob('*.metal')} for v in ('AA','M03stable','MixS11')}
    assert all(len(h)==7 for h in hashes.values())
    assert hashes['AA']=={f:h for h,f in (line.split() for line in (E/'Baseline/A1.sha256').read_text().splitlines())}
    signatures={x['sha256'] for x in table(E/'Runners.csv') if x['exe']=='replay'}
    root=E/'FX03/reports'/tag
    blocks=table(root/'blocks.csv')
    idx=json.loads((root/'index.json').read_text())['inputs']
    plan=json.loads((E.parent/'Duo/Holdout/Plan.json').read_text())
    allpose=None
    rows=[]
    for spec in blocks:
        if spec['phase']!='measured':continue
        order=spec['order']
        label=spec['id']; name=spec['block']
        if nora:
            slots=name.split('|')
            packs=[]
            prev=0
            for arm,slot in zip(order,slots):
                loc=E/'Raw/Nora'/slot
                assert all(sha(loc/k)==v for k,v in idx[slot].items() if k!='log')
                x=json.loads((loc/'run.json').read_text())
                expected='A' if spec['pair']=='AXvsXA' else arm
                assert x['spec'].split(':')[:4]==[expected,'1','2','time']
                assert x['spec'].replace(':','-')==slot
                assert x['aircraft']==plan['aircraft']=='Arc07' and x['exe'] in signatures
                assert x['route']==sha(E/'Source217/graphics/src/apple/route/nora.rs')
                assert x['libs']==hashes['AA' if expected=='A' else 'M03stable']
                assert x['started']>=prev;prev=float((loc/'ok').read_text())
                data=table(loc/'raw.csv')
                assert [int(r['frame']) for r in data]==list(range(-60,630))
                assert all(r['quality']=='2' and r['lib']=='hardware' and r['period']=='1' and r['gear']=='0' and int(r['proof'])==(expected=='B') and int(r['skip'])+int(r['planar'])==1 and int(r['skip'])<=int(r['proof']) for r in data)
                poses=[tuple(r[k] for k in 'frame id t x y z cx cy cz speed agl bank throttle gear'.split()) for r in data]
                if allpose is None:allpose=poses
                assert allpose==poses
                packs.append(data[60:])
        else:
            loc=E/'Raw/Flight'/name
            assert any(Path(t['path']).name==name and sha(loc/'ok')==t['ok'] for t in idx.values())
            checks=json.loads((loc/'ok').read_text())['sha256']
            assert sha(loc/'inputs.json')==checks['inputs.json']
            cfg=json.loads((loc/'inputs.json').read_text())
            assert cfg['build']==217 and cfg['aircraft']=='Arc07' and cfg['binary'] in signatures
            assert cfg['control']==hashes['M03stable'] and cfg['sources']==hashes['MixS11' if spec['pair']=='BXvsXMixS11' else 'M03stable']
            assert cfg['sea']=='11' and cfg['order']==order and cfg['protocol']==sha(E/'Scripts/replay.rs')
            packs=[]
            for i,arm in enumerate(order):
                filename=f'{i}{arm}/raw.csv'
                assert sha(loc/filename)==checks[filename]
                data=table(loc/filename)
                assert len(data)==1110 and all(r['quality']=='2' and r['lib']=='hardware' and r['arm']==arm and r['weather']==r['vis']=='0' and r['sea']=='1' for r in data)
                packs.append([r for r in data if int(r['id'])==int(label) and int(r['ms'])>=0])
            assert len({tuple(r['ms'] for r in rr) for rr in packs})==1
        n=int(spec['n'])
        assert len(packs)==4 and all(len(g)==n for g in packs)
        def cost(i,key='gpu_ms'):return [float(g[i][key]) for g in packs]
        def armmeans(a):return [mean(t for t,c in zip(a,order) if c==arm) for arm in 'AB']
        vals=[armmeans(cost(i)) for i in range(n)]
        a,b=zip(*vals)
        same(mean(a),spec['a_ms']);same(mean(b),spec['b_ms']);same(mean(a)-mean(b),spec['gain_ms'])
        for k,ref in [('a',a),('b',b)]:
            i=max(range(n-29),key=lambda j:sum(ref[j:j+30]))
            assert i==int(spec[f'at_{k}_worst_first_i'])
            same(sum(a[i:i+30]),spec[f'at_{k}_worst_sum30_a']);same(sum(b[i:i+30]),spec[f'at_{k}_worst_sum30_b'])
        windows=[('all',0,n),('start',0,6),('entry',6,15),('steady',15,n)]
        if nora:
            windows+=[('W'+str(i),ceil(x*30),ceil(y*30)) for i,(x,y) in enumerate(plan['window_sec'],1)]+[('last73',557,630)]
        elif label=='28':windows.append(('shock',234,274))
        for key,first,end in windows:
            whole=list(range(first,end))
            p0=[i for i in whole if all(g[i]['pending'] in ('0','false') for g in packs)]
            both=[i for i in p0 if len({g[i]['skip'] for g in packs})==1]
            for mode,ii in [('all',whole),('p0',p0),('p0_same_mirror',both)]:
                if not ii:continue
                metric=dict(family=source,pair=spec['pair'],id=label,block=name,order=order,heat=spec['heat'],valid=spec['valid'],reason=spec['reason'],window=key,selection=mode,n=len(ii))
                for field in ('gpu_ms','encode_ms'):
                    sides=[[t for i in ii for arm,t in zip(order,cost(i,field)) if arm==c] for c in 'AB']
                    for op,func in [('mean',mean),('p95',lambda x:pct(x,.95)),('p99',lambda x:pct(x,.99))]:
                        x,y=map(func,sides)
                        prefix=field+'_'+op
                        metric.update({prefix+'_a':x,prefix+'_b':y,prefix+'_gain':x-y})
                metric['slower_poses']=sum(b[i]>a[i] for i in ii)
                metric['gpu_pose_gain_p50']=median(a[i]-b[i] for i in ii)
                metric['same_mirror']=sum(len({g[i]['skip'] for g in packs})==1 for i in ii)
                rows.append(metric)
    return rows

def main():
    rows=[]
    for f,tag in [('fog','fogflight_final'),('nora','Nora3')]:
        rows+=metrics(f,tag)
    save('FlightAudit.csv',rows)
    group=defaultdict(list)
    for row in rows:
        if row['valid']=='1':
            group[tuple(row[k] for k in ['family','id','window','selection','heat','pair'])].append(row)
    out=[]
    for (*scope,pair),g in sorted(group.items()):
        f,label,w,s,h=scope
        ctl='BXvsXB' if f=='fog' else 'AXvsXA'
        if pair==ctl:continue
        aa=group.get(tuple(scope+[ctl]),[])
        def orders(items):return Counter(x['order'] for x in items)
        def both(items):return len(items)>=3 and set(orders(items))=={'ABBA','BAAB'}
        stat=dict(family=f,id=label,window=w,selection=s,heat=h,control_count=len(aa),ab_count=len(g),orders='/'.join(str(orders(g)[k]) for k in ['ABBA','BAAB']),min_count=min(x['n'] for x in g),max_count=max(x['n'] for x in g))
        for key in ['gpu_ms_mean','gpu_ms_p95','gpu_ms_p99','encode_ms_mean']:
            k=key+'_gain'
            m=[median(x[k] for x in g if x['order']==o) for o in sorted(orders(g))]
            stat[key+'_orders_equal']=mean(m) if len(m)==2 else ''
            stat[key+'_control']=max((abs(x[k]) for x in aa),default='')
        ref=median(x['gpu_ms_mean_a'] for x in g)
        cutoff=max(.5,.03*ref,stat['gpu_ms_mean_control'] or 0)
        enough=both(g) and both(aa)
        stat['threshold']=cutoff
        stat['status']='insufficient' if not enough else 'descriptive' if w!='all' or s!='all' else 'review' if stat['gpu_ms_mean_orders_equal']>cutoff and all(x['gpu_ms_mean_gain']>0 for x in g) else 'hold'
        out.append(stat)
        if s=='all' and w=='all':print(f,label,h,len(aa),len(g),*(round(stat[k],3) if stat[k]!='' else 'NA' for k in ['gpu_ms_mean_orders_equal','threshold','gpu_ms_p99_orders_equal','encode_ms_mean_orders_equal']),stat['status'])
    save('FlightStrata.csv',out)
if __name__=='__main__':main()
