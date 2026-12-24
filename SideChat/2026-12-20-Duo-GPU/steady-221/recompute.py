"""Recompute four fixed starting offsets from the frozen Duo flight records, offline."""
import csv
import hashlib
import json
from bisect import bisect_right
from collections import defaultdict
from decimal import Decimal
from pathlib import Path
from statistics import mean
import sys

root = Path(sys.argv[1])
dest = Path(sys.argv[2])
ticks = 100_000_000
cutoffs = [0, 0.5, 1, 2]
def read(p):
    with p.open(newline='', encoding='utf-8-sig') as f:
        return list(csv.DictReader(f))
def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
def save(name, items):
    with (dest / name).open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(items[0]))
        w.writeheader()
        for row in items:
            w.writerow({k:round(v, 7) if isinstance(v,float) else v for k,v in row.items()})
def pct(ds, p):
    i, j = divmod(p*(len(ds)-1), 100)
    return (ds[i]*(100-j) + ds[min(i+1,len(ds)-1)]*j) / 10_000_000
def score(points, cut):
    b = [(t,stamp,u,z) for t,stamp,u,z in points if t>=cut]
    v = [r[1] for r in b]
    d = sorted(y-x for x,y in zip(v,v[1:]))
    assert d[0]>0
    starts = [(bisect_right(v,stamp+ticks)-i-1,i) for i,stamp in enumerate(v) if stamp+ticks<=v[-1]]
    low, k = min(starts)
    tied = [i for n,i in starts if n==low]
    return dict(skip_s=cut,skip_frames=len(points)-len(b),retained=len(v),fps=len(d)*ticks/(v[-1]-v[0]),
                worst=low,first_worst_s=b[k][0],ties=len(tied),last_worst_s=b[tied[-1]][0],
                p95_ms=pct(d,95),p99_ms=pct(d,99),max_ms=d[-1]/100000,
                uploaded_frames=sum(u>0 for t,s,u,z in b),upload_count=sum(u for t,s,u,z in b),
                charged_mib=sum(z for t,s,u,z in b)/1048576)
index={r['run']:r for r in read(root/'timing/frame-index.csv')}
ref={r['run']:r for r in read(root/'slow/exposures.csv')}
runs=read(root/'runs.csv')
assert len(runs)==len(index)==len(ref)==len(set(r['run'] for r in runs))
offsets=[]
groups=defaultdict(list)
count=0
for r in runs:
    key=r['run']
    files=root/r['frames_path']
    assert files == root/'timing'/index[key]['files']
    for fn in ['flight.csv','nora.csv']:
        assert sha(files/fn)==index[key][fn]
    flight=read(files/'flight.csv')
    nora=read(files/'nora.csv')
    count+=len(flight)
    assert len(flight)==len(nora)==int(index[key]['rows'])
    pts=[]
    for i,(a,b) in enumerate(zip(flight,nora),1):
        assert a['t']==b['t'] and int(b['serial'])==i
        t=float(a['t'])
        if 0<=t<21:
            s=int(Decimal(a['present_s'])*ticks)
            assert s>0 and (not pts or (s>pts[-1][1] and t>=pts[-1][0]))
            pts.append((t,s,int(b['uploads']),int(b['charged_bytes'])))
    assert int(r['all_frames'])==len(pts)
    ok=not r['block_issues'] and r['valid_flight']=='True'
    assert ok == (ref[key]['usable_block']=='True')
    for cut in cutoffs:
        x=score(pts,cut)
        refkey={0:'minimum',0.5:'after_500',1:'after_1000',2:'after_2000'}[cut]
        assert int(ref[key][refkey])==x['worst'],(key,cut,ref[key][refkey],x['worst'])
        if cut in (0,0.5):
            p='all_' if cut==0 else 'steady_'
            for k in ['fps','worst','p95_ms','p99_ms','longest_ms','frames']:
                y=x[{'longest_ms':'max_ms','frames':'retained'}.get(k,k)]
                assert abs(float(r[p+k])-y)<0.000006,(key,k,r[p+k],y)
        row={k:r[k] for k in ['build','block','stage','order','p','q','slot','arm','letter','candidate','run','heat','power','block_issues','drift','lock','dimensions','resources','model','gpu','os']}
        row.update(usable=ok,**x)
        offsets.append(row)
        if ok:
            groups[cut,r['block']].append(row)
print(len(runs),count,len(offsets),len(groups))

metrics=('fps','worst','p95_ms','p99_ms','max_ms')
def effect(rows,metric):
    a,b=(mean(x[metric] for x in rows if x['letter']==label) for label in 'AB')
    return a,b,(a-b if metric.endswith('_ms') else b-a)
comparisons=[]
control={r['block']:r['matched'].split('|') for r in read(root/'results/sensitivity.csv')
         if r['scope']=='first' and r['candidate']=='F' and r['metric']=='all_fps'}
paired=read(root/'results/sensitivity.csv')
for (cut,block),rows in groups.items():
    assert len(rows)==4 and ''.join(r['letter'] for r in rows)==rows[0]['order']
    if block not in control: continue
    aa=[groups[cut,k] for k in control[block]]
    assert {a[0]['order'] for a in aa}=={'ABBA','BAAB'}
    assert all(r['arm']=='A' for a in aa for r in a)
    assert all((r['letter'],r['arm']) in [('A','A'),('B','F')] for r in rows)
    for k in ['build','lock','dimensions','p','q','heat','power','model','resources','gpu','os']:
        assert len(set(r[k] for r in rows+sum(aa,[])))==1
    y={k:rows[0][k] for k in ('block','build','stage','p','q','order','skip_s','drift')}
    y.update(aa='|'.join(control[block]))
    for key in metrics:
        a,f,gain=effect(rows,key)
        noise=max(abs(effect(z,key)[2]) for z in aa)
        if cut==0:
            match=[z for z in paired if z['scope']=='first' and z['block']==block and z['metric']=='all_'+key.replace('max_ms','longest_ms')]
            if match:
                assert abs(float(match[0]['gain'])-gain)<1e-5 and abs(float(match[0]['N'])-noise)<1e-5
        y.update({key+'_A':a,key+'_F':f,key+'_gain':gain,key+'_N':noise,
                  key+'_state':'better' if gain-noise>1e-8 else 'worse' if gain+noise< -1e-8 else 'within'})
    comparisons.append(y)
    if block.startswith('balF') or cut==1:
        print(block,cut,' '.join('%s %.3f/%.3f (%+.3f vs %.3f)'%(k,y[k+'_A'],y[k+'_F'],y[k+'_gain'],y[k+'_N']) for k in ('fps','worst','p99_ms','max_ms')))
slices={'day-confirm-A':['balF1','balF2','balF1r'],'day-confirm-F':['balF1','balF2','balF1r'],
        'dusk-deepen-A':['fDr','fDreverse'],'dusk-deepen-F':['fDr','fDreverse'],
        'native-day-A':['natB2','natB1r'],'native-dusk-A':['natD1','natD2'],'native-dusk-repeat-A':['natD1r','natD2r']}
overview=[]
for group,blocks in slices.items():
    for cut in cutoffs:
        rows=[x for b in blocks for x in groups[cut,b] if x['arm']==group[-1]]
        assert len(set(r['p'] for r in rows))==len(set(r['q'] for r in rows))==len(set(r['build'] for r in rows))==1
        output=dict(group=group,blocks='|'.join(blocks),arm=group[-1],n=len(rows),p=rows[0]['p'],q=rows[0]['q'],skip_s=cut)
        output.update({k:mean(x[k] for x in rows) for k in metrics+('skip_frames','uploaded_frames','charged_mib')})
        overview.append(output)
assert len(comparisons)==36
dest.mkdir(parents=True,exist_ok=True)
save('offsets.csv',offsets)
save('pairs.csv',comparisons)
save('overview.csv',overview)
print('Verified full/0.5s scores and all four worst windows. Archive valid flights',sum(r['usable'] for r in offsets if r['skip_s']==1))
