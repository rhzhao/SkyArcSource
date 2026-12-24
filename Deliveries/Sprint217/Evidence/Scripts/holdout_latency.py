"""Secondary, post-hoc analysis. No estimates of frequency, power, or causal attribution."""
import csv
import json
from decimal import Decimal
from pathlib import Path
from statistics import mean
from itertools import groupby
def read(p):
    with p.open() as f:return list(csv.DictReader(f))
def tick(x):return int(Decimal(x)*10**8)
def load(f):
    data=f/'data'
    rows=read(data/'flight.csv');tiles=read(data/'nora.csv')
    assert len(rows)==len(tiles)
    records=[]
    for a,b in zip(rows,tiles):
        assert a['t']==b['t'] and a['id']==b['id']
        if float(a['t'])<0: continue
        p,s,e=[tick(a[key]) for key in ('present_s','gpu_start_s','gpu_end_s')]
        assert p>=e>s>0
        records.append(dict(t=float(a['t']),p=p,s=s,e=e,wait=float(a['drawable_ms']),enc=float(a['encode_ms']),u=int(b['uploads']),stream=int(a['streaming']),bytes=int(b['charged_bytes']),heat=a['thermal']))
    return records

def measure(rows,lo,hi,kind):
    pack=[]
    uploads=[r['t'] for r in rows if r['u']]
    for a,b in zip(rows,rows[1:]):
        if not lo<=b['t']<hi:continue
        if kind=='no_upload_100ms' and any(a['t']-.1<=t<=b['t']+.1 for t in uploads):continue
        if kind=='quiet' and (a['u'] or b['u'] or a['stream'] or b['stream']):continue
        dt=b['p']-a['p']
        gpu=b['e']-a['e']
        lag=b['p']-b['e']
        gap=max(0,b['s']-a['e'])
        lag_delta=lag-(a['p']-a['e'])
        assert dt==gpu+lag_delta
        pack.append(dict(dt=dt/1e5,gpu=gpu/1e5,lag=lag/1e5,lag_delta=lag_delta/1e5,encode=b['enc'],wait=b['wait'],gap=gap/1e5))
    assert pack
    return {'n':len(pack),**{k:mean(q[k] for q in pack) for k in pack[0]}}

def main(root,save):
    hold=root/'Duo/Holdout'
    lookup={(r['run'],r['scope']):r for r in read(hold/'Windows.csv')}
    windows=json.loads((hold/'Plan.json').read_text())['window_sec']
    series=[]
    contrasts=[]
    for b,group in groupby(read(hold/'runs.csv'),key=lambda r:r['block']):
        names=[r['name'] for r in group];assert len(names)==3
        runs=[load(hold/'Raw'/name) for name in names]
        for w,(lo,hi) in enumerate(windows,1):
            scope='W'+str(w)
            for kind in ('all','no_upload_100ms','quiet'):
                part=[]
                for i,r in enumerate(runs):
                    metrics=measure(r,lo,hi,kind)
                    gold=lookup[names[i],scope]
                    if kind=='all':
                        for k,v in [('gpu','gpu_completion_ms'),('dt','dt_ms'),('wait','wait_ms'),('encode','encode_ms')]:
                            assert abs(metrics[k]-float(gold[v]))<1e-6
                    part.append(metrics)
                    series.append(dict(block=b,run=names[i],position=i,period=gold['period'],scope=scope,filter=kind,heat=gold['heat'],**metrics))
                contrasts.append(dict(block=b,scope=scope,filter=kind,n0=part[0]['n'],n2=part[2]['n'],**{k:part[2][k]-part[0][k] for k in part[0] if k!='n'}))
    for fname,rows in [('HoldoutLatency',series),('HoldoutLatencyDiff',contrasts)]:
        file=root/'Evidence/Track'/(fname+'.csv')
        if save:
            with file.open('x',newline='') as f:
                writer=csv.DictWriter(f,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)
        assert read(file)==[{k:str(v) for k,v in item.items()} for item in rows]
    for w in ['W2','W4']:
        for kind in ['all','no_upload_100ms','quiet']:
            sub=[r for r in contrasts if r['scope']==w and r['filter']==kind]
            print(w,kind,min(min(r['n0'],r['n2']) for r in sub),[round(r['dt'],3) for r in sub],{k:round(mean(r[k] for r in sub),3) for k in ['dt','gpu','lag','lag_delta','encode','wait','gap']})
if __name__=='__main__':
    import sys
    path=Path(__file__).resolve().parent
    root=path.parent.parent if path.name=='Scripts' else Path('/Volumes/SkyArcStorage/Deliveries/Sprint217')
    main(root,'--save' in sys.argv)
