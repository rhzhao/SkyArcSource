from pathlib import Path
from collections import defaultdict
import numpy as np
import os,csv,statistics as st,itertools
D=Path(os.environ['D']);par=Path(os.environ['DEL'])/'data'
def rows(file):
    with (par/(file+'.csv')).open() as f:return list(csv.DictReader(f))
def put(name,arr):
    fields=list(dict.fromkeys(k for row in arr for k in row))
    with (par/(name+'.csv')).open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows([{k:round(float(v),6) if isinstance(v,(float,np.floating)) else v for k,v in r.items()} for r in arr])
def collect(source,filter_by=None):
    groups=defaultdict(list)
    for r in source:
        if filter_by is not None and not filter_by(r):continue
        k=(r['left'],r['right'],r.get('zone','整图'))
        groups[k+(r['slot'],)].append(r)
        if r['slot']!='3':groups[k+('same-sun',)].append(r)
    return groups
def comparisons():
    for src,name in [('pixels','image-summary'),('crops','crops-summary')]:
        allrows=rows(src)
        if (par/f'matched-{src}.csv').exists():allrows.extend(rows('matched-'+src))
        out=[]
        for (l,r,z,p),gr in collect(allrows).items():
            total=sum(int(x['n']) for x in gr);mae=sum(float(x['mae'])*int(x['n']) for x in gr)/total
            mx=max(gr,key=lambda x:int(x['gt8']))
            out.append(dict(left=l,right=r,zone=z,subset=p,samples=len(gr),n=total,mae=mae,pair_zero=sum(x['changed']=='0' for x in gr),
                no_gt8=sum(x['gt8']=='0' for x in gr),gt8_sum=sum(int(x['gt8']) for x in gr),
                gt8_pct=100*sum(int(x['gt8']) for x in gr)/total,gt32_pct=100*sum(int(x['gt32']) for x in gr)/total,
                peak_max=max(int(x['peak']) for x in gr),most_gt8_id=mx['id'],most_gt8_pixels=mx['gt8']))
        put(name,out)
def motion():
    source=rows('mach')
    if (par/'matched-mach.csv').exists():
        source.extend([{**r,'mode':'matched'} for r in rows('matched-mach')])
    summary=[]
    for (v,m,i),g in itertools.groupby(source,lambda x:(x['build'],x['mode'],x['id'])):
        rs=list(g)
        r=max(rs,key=lambda r:float(r['mean_gap_ms']))
        def cost(a,b):
            t=[x for x in rs if a<=int(x['second'])<b]
            return sum(float(x['mean_gap_ms'])*int(x['frames']) for x in t)/sum(int(x['frames']) for x in t)
        before=cost(5,7);pulse=cost(7,9);after=cost(9,11)
        summary.append(dict(build=v,mode=m,id=i,before_gap_ms=before,pulse_gap_ms=pulse,after_gap_ms=after,pulse_ratio=pulse/((before+after)/2),slow_sec=r['second'],slow_mach=r['mach'],slow_mean_ms=r['mean_gap_ms']))
    put('mach-summary',summary)
def phase_slow():
    raw=rows('runs')
    if (par/'matched-runs.csv').is_file():raw.extend(rows('matched-runs'))
    res=[]
    for r in raw:
        if r['capture']!='timing': continue
        with Path(r['raw']).open() as fp:
            for i,g in itertools.groupby(csv.DictReader(fp),lambda a:a['id']):
                rs=[x for x in g if float(x['t'])>=0]
                gaps=np.diff([float(x['present_s']) for x in rs])*1e3
                gpu=np.diff([float(x['gpu_end_s']) for x in rs])*1e3
                spent=np.array([1000*(float(x['gpu_end_s'])-float(x['gpu_start_s'])) for x in rs])
                early=np.array([float(x['t'])<2 for x in rs[1:]]); pending=np.array([x['streaming']=='1' for x in rs[1:]])
                med=lambda x:np.median(x) if len(x) else ''
                res.append(dict(build=r['build'],mode=r['mode'],run=r['run'],id=i,samples=len(gaps),display_mean_ms=gaps.mean(),gpu_mean_ms=gpu.mean(),
                    gpu_span_med=med(spent),gpu_med=med(gpu),gpu_early=med(gpu[early]),gpu_later=med(gpu[~early]),
                    gpu_pending=med(gpu[pending]),gpu_ready=med(gpu[~pending]),gpu_p95=np.percentile(gpu,95,method='inverted_cdf'),
                    ready_frames=int(sum(~pending)),pending_frames=int(sum(pending)),heat_min=min(int(x['thermal']) for x in rs),
                    heat_max=max(int(x['thermal']) for x in rs)))
    put('flight-phase',res)
if __name__=='__main__':comparisons();motion();phase_slow()
