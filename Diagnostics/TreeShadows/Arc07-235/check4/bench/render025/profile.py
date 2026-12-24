"""Extra diagnostics. A 30-sample GPU sum spans one simulation second only."""
from run import D,digest
import csv,statistics,collections,math,json,re
out=D/'metrics'
def read(p):
    with p.open() as f:return list(csv.DictReader(f))
def save(p,rows):
    if rows:
        with (out/p).open('w') as f:
            w=csv.DictWriter(f,fieldnames=rows[0].keys())
            w.writeheader(); w.writerows(rows)
def group(rows,k):
    g=collections.defaultdict(list)
    for r in rows:g[r[k]].append(r)
    return g
def p(x,q):return sorted(x)[math.ceil(q*len(x))-1]
def stats(x):
    return dict(mean=round(statistics.mean(x),5),p50=round(statistics.median(x),5),p95=p(x,.95),p99=p(x,.99),worst=max(x))
def record(rows,**kwargs):
    x=[float(r['gpu_ms']) for r in rows]
    result=dict(**kwargs,n=len(rows),**stats(x),cpu_encode_p50=round(statistics.median(float(r['encode_ms']) for r in rows),5),cpu_encode_p95=p([float(r['encode_ms']) for r in rows],.95),alloc_max=max(int(r['allocated']) for r in rows),pending=sum(r['pending']=='true' for r in rows),heat='/'.join(sorted(set(r['heat'] for r in rows))))
    return result
fixed=[]
for ok in sorted((D/'run').glob('*/ok')):
    if '-time-' not in ok.parent.name:continue
    for i,rs in group(read(ok.parent/'raw.csv'),'id').items():
        for arm,rows in group(rs,'arm').items():
            fixed.append(record(rows,job=ok.parent.name,id=i,arm=arm))
save('fixed.csv',fixed)
stream=read(D/'run/AA-stream-1/stream.csv')
raw=read(D/'run/AA-stream-1/raw.csv')
assert len(raw)==len(stream)==420
assert all(int(r['seq'])==i for i,r in enumerate(stream))
for r,s in zip(stream,raw):r['id']=s['id']
stat=[]
for i,rs in [('all',stream)]+list(group(stream,'id').items()):
    line={'id':i,'n':len(rs)}
    for k in ['disk_read_bytes','gen_worker','gen_worker_us','stale','uploads','upload_us','upload_charged_bytes','upload_failed','rejected','evicted','evicted_bytes','queue_full','pending','charged_bytes','advance_us','wait_us']:
        x=[float(r[k]) for r in rs]
        if k!='charged_bytes':line[k+'_sum']=round(sum(x),3)
        if k.endswith('_us') or k=='charged_bytes':line[k+'_max']=max(x);line[k+'_p95']=p(x,.95)
    stat.append(line)
assert stat[0]['upload_charged_bytes_sum']-stat[0]['evicted_bytes_sum']==int(stream[-1]['charged_bytes'])
save('stream.csv',stat)
import sys
revised='--initial' not in sys.argv
suite='checked_flight' if revised else 'flight'
shader='M03stable' if revised else 'M03guard'
exe='replay5' if revised else 'replay4'
prefix='' if revised else 'first_'
if '--city' in sys.argv:
    assert revised
    suite='city_flight'
    prefix='city_'
results=[]; trails=[];runs=[]
for marker in sorted((D/suite).glob('*/ok')):
    job=marker.parent
    info=json.loads((job/'inputs.json').read_text())
    assert info['source']==digest(D/'proof'/shader/'hardware.metal') and info['binary']==digest(D/exe)
    for slot,a in enumerate(info['order']):
        sub=job/f'{slot}{a}'
        rr=read(sub/'raw.csv')
        decisions=[k=='true' for k in re.findall('^SEA .* skip=(true|false)$',(sub/'log').read_text(),re.M)]
        assert len(decisions)==len(rr)
        for r,skip in zip(rr,decisions):
            assert not skip or a=='B'
            r['skip']=skip
        kwargs=dict(order=job.name,slot=slot,arm=a)
        for i,rs in [('all',rr)]+list(group(rr,'id').items()):
            if i!='all':
                ts=[int(r['ms']) for r in rs]
                assert all(32<=v-u<=34 for u,v in zip(ts,ts[1:]))
            phases={'with_warmup':rs,'measured':[r for r in rs if int(r['ms'])>=0]}
            for start,stop,name in [(0,200,'first200'),(200,500,'next300'),(500,100000,'steady')]:
                phases[name]=[r for r in rs if start<=int(r['ms'])<stop]
            for phase,rows in phases.items():
                if not rows:continue
                line=record(rows,id=i,phase=phase,**kwargs)
                line['elided']=sum(r['skip'] for r in rows)
                if len(rows)>=30 and phase in ('measured','with_warmup'):
                    x=[float(r['gpu_ms']) for r in rows]
                    cost,j=max((sum(x[j:j+30]),j) for j in range(len(x)-29))
                    line.update(max_gpu_30sum=round(cost,4),window_id=rows[j]['id'],window_ms=rows[j]['ms'])
                else:line.update(max_gpu_30sum='',window_id='',window_ms='')
                results.append(line)
        worst=sorted(rr,key=lambda r:-float(r['gpu_ms']))[:12]
        trails.extend([{**kwargs,**r} for r in worst])
save(prefix+'flight.csv',results);save(prefix+'worst.csv',trails)
for i,rs in group([r for r in results if r['phase']=='measured'],'id').items():
    ref=group(rs,'arm')
    if set(ref)!={'A','B'}:continue
    row={'id':i,'runs_per_arm':len(ref['A'])}
    for k in ('mean','p95','p99','max_gpu_30sum','alloc_max','cpu_encode_p50','elided','pending'):
        x,y=[statistics.median(float(r[k]) for r in ref[c]) for c in 'AB']
        row[k+'_A']=round(x,4);row[k+'_B']=round(y,4)
        if k=='mean':row['pct']=round(100*(x-y)/x,2)
    runs.append(row)
save(prefix+'travel.csv',runs)
