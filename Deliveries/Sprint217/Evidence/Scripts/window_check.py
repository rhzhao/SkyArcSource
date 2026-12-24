"""Verify 20 live traces offline. Keep the 8 exploratory and 12 holdout runs separate.
Recheck tie ranges, compare like time intervals and skip any inferred missing frames.
"""
import csv
from decimal import Decimal
from pathlib import Path
from statistics import mean
from bisect import bisect_right
from itertools import groupby
import hashlib
import sys
from math import isclose

def read(path):
    with path.open() as f:return list(csv.DictReader(f))

def num(x):return int(Decimal(x)*10**8)

def verify(root):
    track=root/'Nora'
    study=root/'Duo/Holdout'
    tasks=[]
    first=sorted(read(track/'Flights.csv'),key=lambda r:r['source'])
    latter=read(study/'Windows.csv')
    assert len(latter)==84 and len(first)==8
    for i,r in enumerate(first):
        tasks.append(('original',i,r,track/r['folder']/'data','-'))
    for i,r in enumerate(r for r in latter if r['scope']=='all'):
        tasks.append(('holdout',i,r,study/'Raw'/r['run']/'data',r['position']))
    series=[]
    assert len(tasks)==20
    for kind,i,r,d,position in tasks:
        frames=read(d/'flight.csv')
        tiles=read(d/'nora.csv')
        assert len(frames)==len(tiles) and all(a['id']==b['id'] and a['t']==b['t'] and b['aircraft']=='Arc07' for a,b in zip(frames,tiles))
        a=[v for v in frames if float(v['t'])>=0]
        assert all(x['quality']==x['rt']==x['fx']=='1' and x['weather']=='0' and x['interrupted']=='0' for x in a)
        assert len(a)==(int(r['frames']) if kind=='original' else int(r['n'])+1)
        p=[num(x['present_s']) for x in a]
        assert all(y>x>0 for x,y in zip(p,p[1:]))
        bins=[(bisect_right(p,t+10**8)-j-1,float(a[j]['t'])) for j,t in enumerate(p) if t+10**8<=p[-1]]
        worst=min(v for v,t in bins)
        tied=[t for v,t in bins if v==worst]
        assert worst==int(r.get('worst',r.get('worst_frames')))
        assert abs(min(tied)-float(r.get('start_t',r.get('worst_start'))))<1e-4
        name=r.get('source',r.get('run'))
        trace=dict(batch=kind,index=i,run=name,position=position,period=a[0]['period'],heat='>'.join(k for k,g in groupby(x['thermal'] for x in a)),frames=len(a),seconds=(p[-1]-p[0])/1e8,worst=worst,earliest=min(tied),latest=max(tied),ties=len(tied),from_lake=sum(11.6<=t<467/30 for t in tied))
        if kind=='holdout':
            for file,key in [('flight.csv','flight_hash'),('nora.csv','nora_hash')]:
                assert hashlib.sha256((d/file).read_bytes()).hexdigest()==r[key]
        for w,t0 in [('W2',8.6),('W4',14.3)]:
            indices=[j for j,x in enumerate(a) if t0<=float(x['t'])<t0+1]
            for offset in range(2):
                value=mean((p[j]-p[j-1])/1e5 for j in indices[offset:])
                trace[w+('_inner' if offset else '_end')]=round(value,6)
                if kind=='holdout' and offset==0:
                    check,=[v for v in latter if v['scope']==w and v['run']==name]
                    assert isclose(value,float(check['dt_ms']),abs_tol=1e-6)
        trace['W2_minus_W4']=round(trace['W2_end']-trace['W4_end'],6)
        series.append(trace)
    for key in ['original','holdout']:
        s=[r for r in series if r['batch']==key]
        print(key,len(s),sum(r['frames'] for r in s),'formal frames;',sum(r['from_lake']>0 for r in s),'runs with a worst 1s beginning at the lake;',sum(r['W2_minus_W4']>0 for r in s),'W2 slower than W4')
    return series

if __name__=='__main__':
    if not __debug__:raise RuntimeError('Use python3 without -O')
    root=Path(__file__).resolve().parent
    if root.name=='Scripts':root=root.parent.parent
    else:root=Path('/Volumes/SkyArcStorage/Deliveries/Sprint217')
    table=verify(root)
    out=root/'Evidence/Track/Twenty.csv'
    if '--save' in sys.argv:
        with out.open('x',newline='') as f:
            w=csv.DictWriter(f,fieldnames=list(table[0]));w.writeheader();w.writerows(table)
    assert read(out)==[{k:str(v) for k,v in item.items()} for item in table]
