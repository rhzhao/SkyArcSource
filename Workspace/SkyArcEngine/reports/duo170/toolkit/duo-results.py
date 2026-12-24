#!/usr/bin/env python3
"""Reduce optical presentation callbacks from an explicitly launched Duo test."""
import argparse
import collections
import csv
import math
from pathlib import Path
import statistics as st

PERIODS = ['白天','黄昏','落日','夜间']

def percentile(values, p):
    v = sorted(values)
    return v[math.ceil(p * len(v))-1]

def analyze(rows):
    # Segments have different warmup lengths. Never count the gap across a cut,
    # and don't take the arithmetic mean of FPS over frames or over segments.
    groups = collections.defaultdict(list)
    for row in rows:
        groups[row['id']].append(row)
    gaps, lows = [], []
    for batch in groups.values():
        times=sorted({r['present_s'] for r in batch if r['present_s'] > 0})
        if len(times) < 2:
            raise ValueError('No presentation timestamps for ' + batch[0]['id'])
        gaps.extend(1000*(b-a) for a,b in zip(times,times[1:]))
        # Frame count in (t,t+1], including windows beginning just at a long gap.
        j=0
        for i,t in enumerate(times):
            if t+1>times[-1]: break
            while j<len(times) and times[j]<=t+1: j+=1
            lows.append(j-i-1)
    gpu=[1000*(r['gpu_end_s']-r['gpu_start_s']) for r in rows if r['status']==4 and r['gpu_end_s']>r['gpu_start_s']>0]
    avg=1000*len(gaps)/sum(gaps)
    hud=[r['hud_ms'] for r in rows if r['hud_ms']>0]
    result=dict(seconds=sum(gaps)/1000, frames=len(gaps)+len(groups), fps=avg,
        worst_1s=min(lows), p50=percentile(gaps,.5),p95=percentile(gaps,.95),p99=percentile(gaps,.99),
        longest=max(gaps),over_33ms_pct=100*sum(d>33.5 for d in gaps)/len(gaps),
        gpu_med=st.median(gpu),gpu_p95=percentile(gpu,.95),
        cpu_p95=percentile([r['cpu_ms'] for r in rows],.95),
        encode_p95=percentile([r['encode_ms'] for r in rows],.95),
        hud_p95=percentile(hud,.95) if hud else 0,drawable_p95=percentile([r['drawable_ms'] for r in rows],.95),
        thermal_min=int(min(r['thermal'] for r in rows)),thermal_max=int(max(r['thermal'] for r in rows)),
        peak_mib=max(r['allocated_bytes'] for r in rows)/1048576,
        streaming_pct=st.mean(r['streaming'] for r in rows)*100, skipped=int(sum(r['skips'] for r in rows)),
        missing=sum(r['present_s']<=0 for r in rows),bad_gpu=len(rows)-len(gpu))
    return {k:round(v,3) for k,v in result.items()}

def reduce_run(path):
    with open(path,encoding='utf-8') as f:
        allrows=[{k:(v if k in ('id','scene') else float(v)) for k,v in r.items()} for r in csv.DictReader(f)]
    if not allrows: raise ValueError('No frames')
    settings=collections.Counter(tuple(int(r[k]) for k in ('quality','rt','fx','w','h','out_w','out_h','low_power','interrupted')) for r in allrows)
    print(path, len(allrows),settings)
    if any(r['interrupted'] for r in allrows): raise ValueError('foreground interruption')
    rows=[r for r in allrows if r['t']>=0]
    batches=collections.defaultdict(list)
    for r in rows:
        per=PERIODS[int(r['period'])]
        batches[(r['id'],per,r['scene'])].append(r)
        batches[('all',per,'全航线')].append(r)
        if r['city']:
            batches[('city',per,'城市')].append(r)
            batches[('city','合计','城市')].append(r)
        if (int(r['id'])-1)%14 in (5,6):
            batches[('core',per,'住宅与高楼')].append(r)
    results=[dict(id=i,period=p,scene=s,**analyze(b)) for (i,p,s),b in sorted(batches.items())]
    dest=path.with_name('results.csv')
    with open(dest,'w',encoding='utf-8',newline='') as f:
        out=csv.DictWriter(f,fieldnames=list(results[0]))
        out.writeheader()
        out.writerows(results)
    for row in results:
        if row['id'] in ('city','all','core'):
            print(*(str(row[k]) for k in 'id period fps worst_1s p95 p99 gpu_med gpu_p95 hud_p95 encode_p95 drawable_p95 thermal_max missing bad_gpu'.split()))
    return results

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('csv',type=Path,nargs='+')
    for run in parser.parse_args().csv: reduce_run(run)
