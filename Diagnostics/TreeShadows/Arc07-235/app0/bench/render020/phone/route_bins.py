"""Separate local pose time from the physical presentation clock on production traces.

The first two seconds are allowed to differ from the rest. Keep the frame
counts and transition intervals separate, and do not infer hardware clocks.
"""
import csv
from collections import defaultdict
from itertools import groupby
from math import floor
from pathlib import Path
import sys

from durability import expect, quantile, read, review, write


def inspect(folder):
    data = review(folder)[0]
    groups = {r['id']:r for r in data}
    traces = read(Path(data[0]['source']))
    bins, phases = [], []
    for key, batch in groupby(traces,lambda r:r['id']):
        ref=groups[key]
        rows=list(batch)
        t=[float(r['t']) for r in rows]
        expect(all(a<b for a,b in zip(t,t[1:])),(ref['run'],key))
        display=[float(r['present_s']) for r in rows]
        gpu=[float(r['gpu_end_s']) for r in rows]
        def report(indices,label):
            # A sample belongs to the ending pose. The rate uses strictly
            # internal contiguous intervals. The previous gap is disclosed.
            g=[(display[i]-display[i-1])*1e3 for i in indices[1:] if min(display[i-1:i+1])>0]
            h=[(gpu[i]-gpu[i-1])*1e3 for i in indices[1:]]
            n=indices[0]
            prev=(display[n]-display[n-1])*1e3 if n and min(display[n-1:n+1])>0 else None
            def values(k):
                return [float(rows[i][k]) for i in indices]
            count=len(indices)
            expect(all(v>0 for v in g+h), (key,label))
            return dict(run=ref['run'],mode=ref['mode'],id=key,period=ref['period'],scene=ref['scene'],
                        bin=label,begin=t[n],end=t[indices[-1]],frames=count,prev_gap_ms=prev,
                        gaps=len(g),missing=sum(display[i]<=0 for i in indices),
                        fps=1000*len(g)/sum(g) if g else None,
                        gap_p95=quantile(g,.95) if g else None,
                        gap_max=max(g,default=None),gpu_med=quantile(h,.50) if h else None,
                        gpu_max=max(h,default=None),gpu_p95=quantile(h,.95) if h else None,
                        draw_p95=quantile(values('drawable_ms'),.95),
                        encode_p95=quantile(values('encode_ms'),.95),
                        hud_p95=quantile(values('hud_ms'),.95),
                        streaming=sum(int(rows[i]['streaming']) for i in indices),
                        streaming_fraction=sum(values('streaming'))/count,
                        thermal_min=int(min(values('thermal'))),thermal_max=int(max(values('thermal'))),
                        skipped=int(sum(values('skips'))),gt50=sum(x>50 for x in g),gt100=sum(x>100 for x in g),
                        mach_min=min(values('mach')),mach_max=max(values('mach')),
                        mach_cross=min(values('mach'))<=1.0<=max(values('mach')),
                        x_first=rows[n]['x'],y_first=rows[n]['y'],z_first=rows[n]['z'])
        for kind, label, out in [
                (lambda x:floor(x),lambda x:str(x),bins),
                (lambda x:0 if x<0 else 1 if x<2 else 2,
                 lambda x:['warmup','first2','later'][x],phases)]:
            for bucket, ii in groupby(range(len(t)),lambda i:kind(t[i])):
                out.append(report(list(ii),label(bucket)))
    return bins,phases


def main(folder, sources):
    results=[inspect(p) for p in sources]
    expect(len({g[0][0]['run'] for g in results})==len(sources),'same flight twice')
    folder.mkdir(parents=True,exist_ok=False)
    for i,f in enumerate(('second','phase')):
        rows=[r for group in results for r in group[i]]
        write(folder/(f+'.csv'),rows)
        print(f,len(rows))


if __name__=='__main__':
    expect(len(sys.argv)>2,'route_bins.py OUTPUT [FOLDER ...]')
    main(Path(sys.argv[1]),list(map(Path,sys.argv[2:])))
