#!/usr/bin/env python3
"""Read only phone216. Output fresh evidence in this script's directory."""
from pathlib import Path
from decimal import Decimal
from itertools import groupby
from bisect import bisect_right
import csv, json, hashlib
here=Path(__file__).resolve().parent
root=here.parents[1]
T=10**8
def read(p):
    with p.open() as f:return list(csv.DictReader(f))
def dump(name,rows):
    with (here/name).open('w') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
def tick(r):return int(Decimal(r['present_s'])*T)
def check(ok,msg):
    if not ok:raise ValueError(msg)
def metrics(groups):
    gaps=[]; windows=[]
    for g in groups:
        ts=[tick(r) for r in g]
        check(ts[0]>0 and all(x<y for x,y in zip(ts,ts[1:])),g[0])
        gaps.extend(y-x for x,y in zip(ts,ts[1:]))
        for i,x in enumerate(ts):
            if x+T>ts[-1]:break
            j=bisect_right(ts,x+T)
            windows.append((j-i-1,g[i]['present_s'],g[i]['id'],g[i]['t'],g[j-1]['t']))
    gaps.sort()
    low,stamp,idx,t,end=min(windows)
    n=len(gaps)
    pct=lambda p:gaps[(p*n+99)//100-1]/100000
    return dict(seconds=sum(gaps)/T,frames=n+len(groups),fps=n*T/sum(gaps),p95=pct(95),p99=pct(99),
       worst_1s=low,start_id=idx,start_present_s=stamp,start_local_t=t,last_local_t=end,
       pct_gt33=100*sum(x>3300000 for x in gaps)/n,pct_gt33_5=100*sum(x>3350000 for x in gaps)/n)
bursts=[]; audit=[]; evidence=[]; continuity=[]; inputs=[]
runs=sorted((root/'phone216').glob('timing-216-20261219-*'))
check(len(runs)==4,'Expected 4 runs')
for run in runs:
    tag=run.name.split('-')[-1]
    p=run/'data'/'flight.csv'; ref=p.with_name('results.csv')
    meta=json.loads((run/'run.json').read_text())
    for file in (p,ref,run/'run.json'):
        inputs.append(dict(file=str(file),sha256=hashlib.sha256(file.read_bytes()).hexdigest()))
    raw=read(p); saved=read(ref)
    check([i for i,_ in groupby(raw,key=lambda r:r['id'])]==meta['ids'],tag)
    check(len(saved)==18 and len({(r['id'],r['period']) for r in saved})==18,tag)
    period=int(raw[0]['period'])
    check(meta['ids']==[f'{i+period*14:02}' for i in range(1,15)] and period in (0,1),tag)
    keys='quality rt fx w h out_w out_h low_power interrupted weather mist_test full_mirror period'.split()
    check(all(tuple(int(r[k]) for k in keys)==(1,1,1,1536,1081,2853,2007,0,0,0,0,0,period) for r in raw),tag)
    pos=[tick(r) for r in raw if tick(r)>0]
    check(all(x<y for x,y in zip(pos,pos[1:])),tag)
    for warm in (True,False):
        rows=[r for r in raw if (float(r['t'])<0)==warm]
        zeros=[r['id']+'@'+r['t'] for r in rows if tick(r)==0]
        evidence.append(dict(run=tag,period=period,q=1,warm=warm,frames=len(rows),zeros=len(zeros),
            zero_where=' '.join(zeros),negative=sum(tick(r)<0 for r in rows),
            skipped=sum(int(r['skips']) for r in rows),bad_gpu=sum(r['status']!='4' or not float(r['gpu_end_s'])>float(r['gpu_start_s'])>0 for r in rows),
            **{f'thermal{i}':sum(int(r['thermal'])==i for r in rows) for i in range(4)}))
    legs=[list(group) for _,group in groupby(rows,key=lambda r:r['id'])]
    for g in legs:
        check(len(g)>30,tag)
        span,i=max((tick(g[i+30])-tick(g[i]),-i) for i in range(len(g)-30))
        a,b=g[-i],g[-i+30]
        bursts.append(dict(run=tag,id=a['id'],period=period,scene=a['scene'],span30_ms=span/100000,
            from_present_s=a['present_s'],to_present_s=b['present_s'],from_local_t=a['t'],to_local_t=b['t']))
    for result in saved:
        code=result['id']
        groups=[g for i,g in enumerate(legs) if code=='all' or code==g[0]['id'] or (code=='core' and i in (5,6)) or (code=='city' and g[0]['city']=='1')]
        selected=[r for g in groups for r in g]
        a=metrics(groups)
        a.update(thermal_min=min(int(r['thermal']) for r in selected),thermal_max=max(int(r['thermal']) for r in selected),
            missing=sum(tick(r)<=0 for r in selected),skipped=sum(int(r['skips']) for r in selected))
        diffs=[k for k in a.keys() & result.keys() if abs(float(result[k])-a[k])>0.00050001]
        if abs(float(result['over_33ms_pct'])-a['pct_gt33_5'])>0.00050001:diffs.append('gt33.5')
        audit.append(dict(run=tag,id=code,period=result['period'],scene=result['scene'],**a,
            **{'saved_'+k:result[k] for k in 'fps p95 p99 worst_1s over_33ms_pct'.split()},mismatch=' '.join(sorted(diffs))))
    for kind,groups in [('segmented',legs),('continuous_first5',[sum(legs[:5],[])]+legs[5:]),('include_preroll',[ [r for r in raw if tick(r)>0] ])]:
        continuity.append(dict(run=tag,kind=kind,**metrics(groups)))
dump('bursts.csv',bursts); dump('audit.csv',audit); dump('evidence.csv',evidence); dump('continuity.csv',continuity); dump('inputs.csv',inputs)
print(len(audit),'rows compared;',sum(bool(r['mismatch']) for r in audit),'mismatches')
check(not any(r['mismatch'] for r in audit),'Check audit.csv')
