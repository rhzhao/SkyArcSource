"""Evidence checks for the final comparison. Requires all eight completed slots."""
from run import D,digest
import csv, json, re, statistics as st, hashlib
from pathlib import Path
def read(f):
    with f.open() as h:return list(csv.DictReader(h))
def require_log(root):
    log=(root/'log').read_text()
    assert 'hardware RT • 5038538 triangles' in log and 'Apple M5 Pro 2853x2007' in log and '1 passed' in log
    return log
import sys
city='--city' in sys.argv
suite='city_flight' if city else 'checked_flight'
rows=[]
for job,n in [('Checked-photo-2',56),('Checked-motion-2',64),('Checked-weather-2',14),('SEA-motion-2-clear',32),('SEA-weather-2-clear',14)]:
    root=D/'run'/job
    log=require_log(root)
    raw=read(root/'raw.csv')
    diff=read(root/'diff.csv')
    source=json.loads((root/'inputs.json').read_text())
    assert source['binary']==digest(D/'replay5')
    hits=re.findall(r'^SEA (\d+) (\d+) ([AB]) (\d) skip=(true|false)$',log,re.M)
    assert len(hits)==len(raw)==len(diff)==4*n
    assert set(r['pair'] for r in diff)=={'AA','AB','AB2','BB'}
    assert all(int(r['gt8'])==0 and int(r['alpha'])==0 for r in diff)
    assert len(re.findall(r'^211 clear elided mirror\nSEA .* B [12] skip=true$',log,re.M))==log.count('skip=true')==log.count('211 clear elided mirror')
    for r,(i,ms,arm,slot,skip) in zip(raw,hits):
        assert (i,ms,arm,slot)==tuple(r[k] for k in ('id','ms','arm','slot'))
        assert (skip=='true')==(arm=='B' and i in ('10','24','38','52') and int(r['vis'])<2)
    if 'weather' in job:
        for i in ('10','24'):
            for arm in ('A','B'):assert digest(root/arm/(i+'-02000-0.png'))==digest(root/arm/(i+'-02000-6.png'))
    print(job,n,'pairs',log.count('211 clear elided mirror'),'clears')
for order in ['ABBA','BAAB']:
    base=D/suite/order
    assert (base/'ok').exists()
    spec=json.loads((base/'inputs.json').read_text())
    assert spec['binary']==digest(D/'replay5') and spec['source']==digest(D/'proof/M03stable/hardware.metal')
    for slot,a in enumerate(order):
        root=base/f'{slot}{a}'
        log=require_log(root)
        data=read(root/'raw.csv')
        assert len(data)==(480 if city else 1890) and log.count('211 clear elided mirror')==0
        hits=re.findall(r'^SEA (\d+) (-?\d+) ([AB]) (\d) skip=(true|false)$',log,re.M)
        assert len(hits)==len(data)
        assert all(r['lib']=='hardware' and r['quality']=='2' and r['arm']==a and r['heat']=='0' and float(r['gpu_ms'])>0 and float(r['encode_ms'])>0 and int(r['serial'])==i+1 for i,r in enumerate(data))
        for r,(i,t,c,sl,elide) in zip(data,hits):
            assert (i,t,c,sl)==tuple(r[k] for k in ('id','ms','arm','slot'))
            assert elide=='false' or (a=='B' and i in ['10','24'])
        measured=[r for r in data if int(r['ms'])>=0]
        assert len(measured)==(360 if city else 1410)
        assert sum(x[4]=='true' and int(x[1])>=0 for x in hits)==(300 if not city and a=='B' else 0)
        seq=[tuple(r[k] for k in ('id','ms','weather','vis','serial')) for r in data]
        if not rows:reference=seq
        assert seq==reference
        rows.append((order,slot,a))
        print(order,slot,a,len(data),len(measured),'worst measured',max(measured,key=lambda r:float(r['gpu_ms']))['gpu_ms'])
stats=read(D/'metrics'/('city_flight.csv' if city else 'flight.csv'))
assert {r['id'] for r in stats}==({'all','20','21'} if city else {'all','09','10','11','23','24','25','27','28'})
def med(rs,k):return st.median(float(r[k]) for r in rs)
for phase in ['first200','next300','steady','measured','with_warmup']:
    pool=[r for r in stats if r['id']=='all' and r['phase']==phase]
    assert len(pool)==8
    print(phase,pool[0]['n'])
    for arm in 'AB':
        p=[r for r in pool if r['arm']==arm]
        print(arm,*[round(med(p,k),4) for k in ['mean','p95','p99','worst','cpu_encode_p50','cpu_encode_p95','pending']],max(int(r['alloc_max']) for r in p))
print('checked',len(rows))
