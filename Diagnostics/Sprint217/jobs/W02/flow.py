#!/usr/bin/env python3
"""Replay archived submission rows only, with no device IO."""
import csv,json,hashlib
from pathlib import Path
from itertools import groupby
from statistics import median
from math import floor
from collections import defaultdict
out=Path(__file__).resolve().parent
root=out.parents[1]/'phone216'
runs=sorted(root.glob('timing-216-*/data/flight.csv'))
assert len(runs)==4
tables=defaultdict(list)
metrics=['encode','drawable','gap','cpu']
def pct(a,q):
    if not a:return ''
    a=sorted(a); x=(len(a)-1)*q; i=floor(x)
    return a[i]+(x-i)*(a[min(i+1,len(a)-1)]-a[i])
def stats(key,data,ref):
    r=dict(key,n=len(data),on=sum(int(x['stream']) for x in data),
           thermal='/'.join(sorted(set(x['thermal'] for x in data))))
    for k in metrics:
        a=[x[k] for x in data if x[k]!='']
        r[k+'N']=len(a)
        for q in (50,95,99,100):r[k+str(q)]=round(pct(a,q/100),5) if a else ''
        r[k+'Tail']=sum(v>=ref[k] for v in a)
    tables['phases'].append(r)
def phase(t):
    return 'pre' if t<0 else 'early' if t<.2 else 'entry' if t<.5 else 'stable'
def compare(key,rows):
    # Bracket the event with quiet submissions in the same leg, thermal level and phase.
    for state in ('01','11','10'):
        tested=[x for x in rows if x['state']==state]
        pairs=[]
        for x in tested:
            q=[y for y in rows if y['state']=='00' and y['thermal']==x['thermal'] and abs(y['t']-x['t'])<=.25]
            lo=[y for y in q if y['t']<x['t']]
            hi=[y for y in q if y['t']>x['t']]
            if lo and hi:
                a,b=lo[-1],hi[0]
                z=dict(key,state=state,line=x['line'],t=x['t'],thermal=x['thermal'],before=a['line'],after=b['line'])
                for k in metrics:
                    z[k]=round(x[k]-(a[k]+b[k])/2,5) if '' not in (a[k],x[k],b[k]) else ''
                pairs.append(z);tables['matched'].append(z)
        r=dict(key,state=state,total=len(tested),paired=len(pairs))
        for k in metrics:
            v=[x[k] for x in pairs if x[k]!='']
            r[k+'N']=len(v);r[k+'Delta']=round(pct(v,.5),5) if v else '';r[k+'Higher']=sum(d>0 for d in v)
        tables['deltas'].append(r)
for p in runs:
    run=p.parents[1].name; config=json.loads((p.parents[1]/'run.json').read_text())
    assert config['run']==run and config['build']==216 and config['mode']=='timing'
    rows=list(csv.DictReader(p.open())); groups=[(i,list(g)) for i,g in groupby(rows,lambda x:x['id'])]
    assert [k for k,_ in groups]==config['ids']
    tables['inputs'].append(dict(run=run,path=str(p),sha256=hashlib.sha256(p.read_bytes()).hexdigest(),rows=len(rows),zero=sum(float(x['present_s'])<=0 for x in rows)))
    line=1
    for id_,g in groups:
        leg=(int(id_)-1)%14
        mode='start' if leg==0 else 'continuous' if leg<5 else 'reset'
        assert (float(g[0]['t'])<0)==(mode!='continuous')
        common=dict(run=run,id=id_,mode=mode,scene=g[0]['scene'],period=g[0]['period'],quality=g[0]['quality'])
        frames=[];prev=None
        for x in g:
            line+=1
            assert [x[k] for k in 'quality rt fx w h out_w out_h status interrupted weather full_mirror mist_test'.split()]==list('111')+['1536','1081','2853','2007','4','0','0','0','0']
            assert int(x['period'])==(int(id_)-1)//14
            t=float(x['t']);s=x['streaming'];present=float(x['present_s'])
            assert not prev or t>prev['t']
            paired=prev and prev['present']>0 and present>prev['present'] and not int(x['skips'])
            f=dict(common,line=line,t=t,phase=phase(t),thermal=x['thermal'],stream=s,state=(prev['stream'] if prev and not int(x['skips']) else '?')+s,
                   encode=float(x['encode_ms']),drawable=float(x['drawable_ms']),gap=round((present-prev['present'])*1000,5) if paired else '',
                   cpu=float(x['cpu_ms']),present=present,skips=x['skips'],mach=x['mach'],x=x['x'],y=x['y'],z=x['z'],bank=x['bank'],yaw=x['yaw'],pitch=x['pitch'],
                   gpu=round((float(x['gpu_end_s'])-float(x['gpu_start_s']))*1000,5),alloc=x['allocated_bytes'])
            frames.append(f);prev=f
        tables['frames'].extend(frames)
        parts={k:[x for x in frames if x['phase']==k] for k in ('pre','early','entry','stable')}
        assert sum(map(len,parts.values()))==len(frames)
        parts.update(formal=[x for x in frames if x['t']>=0],all=frames)
        if leg==13:parts['shock']=[x for x in frames if 7.8<=x['t']<=9.1]
        for ph,data in parts.items():
            key=dict(common,phase=ph)
            ref={k:pct([x[k] for x in data if x[k]!=''],.95) for k in metrics}
            for state in ['any','0','1','00','01','11','10']:
                sub=[x for x in data if state in ('any',x['stream'],x['state'])]
                stats(dict(key,state=state),sub,ref)
            if ph in ('pre','early','entry','stable','shock'):compare(key,data)
            for k in metrics:
                a=[x for x in data if x[k]!='']
                if a:
                    f=max(a,key=lambda x:x[k])
                    tables['peaks'].append(dict(f,scope=ph,metric=k))
        st=parts['stable']
        for metric in metrics:
            cut=pct([x[metric] for x in st if x[metric]!=''],.95)
            for lag in range(4):
                valid=[(st[j-lag],st[j]) for j in range(lag,len(st)) if st[j][metric]!='' and st[j]['thermal']==st[j-lag]['thermal'] and not any(int(x['skips']) for x in st[j-lag:j+1])]
                for state in ('00','01','11','10'):
                    series=[y[metric] for x,y in valid if x['state']==state]
                    tables['lag'].append(dict(common,metric=metric,lag=lag,state=state,n=len(series),tails=sum(v>=cut for v in series),p95=round(pct(series,.95),5) if series else ''))
            peak=max(range(len(st)),key=lambda j:st[j][metric] or -1)
            for j in range(max(0,peak-4),min(peak+5,len(st))):
                tables['context'].append(dict(st[j],metric=metric,offset=j-peak))
        if leg==13:
            a=parts['formal']
            for k in metrics:
                windows=[a[j:j+30] for j in range(len(a)-29)]
                b=max((w for w in windows if all(x[k]!='' for x in w)),key=lambda w:sum(x[k] for x in w))
                tables['worst30'].append(dict(common,metric=k,first=b[0]['line'],last=b[-1]['line'],t0=b[0]['t'],t1=b[-1]['t'],on=sum(x['stream']=='1' for x in b),clear=sum(x['state']=='10' for x in b),mean=round(sum(x[k] for x in b)/30,5)))
    assert line-1==len(rows)
for file,data in tables.items():
    with (out/(file+'.csv')).open('w',newline='') as fh:
        w=csv.DictWriter(fh,fieldnames=data[0]);w.writeheader();w.writerows(data)
    print(file,len(data))
