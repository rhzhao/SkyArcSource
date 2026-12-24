"""Measure the four uninterrupted 01–05 sweeps across number boundaries.

Read verified delivery.py timing folders. Apple trial.rs resets the session
between shots. It does not do that within 01..05, 15..19, 29..33, 43..47.
Report these windows separately without ever joining separate shots.
"""
from bisect import bisect_right
from itertools import groupby
from math import isfinite
from pathlib import Path
import statistics
import sys

from durability import expect, quantile, read, review, write


def slowest(times, cut=None):
    # Match delivery.py: open left, closed right, full observed seconds.
    # For a crossing window the start precedes the first new presentation.
    windows = [(bisect_right(times, start + 1.) - i - 1, i)
               for i, start in enumerate(times) if start + 1. <= times[-1]
               and (cut is None or start < cut <= start + 1.)]
    expect(windows, ('no complete window', cut))
    return min(windows)


def profile(rows, ref, name, cut=None):
    pts = [float(r['present_s']) for r in rows]
    g = [float(r['gpu_end_s']) for r in rows]
    gaps = [1000*(b-a) for a,b in zip(pts,pts[1:])]
    expect(pts[0] > 0 and all(isfinite(d) and d > 0 for d in gaps), name)
    expect(all(b>a for a,b in zip(g,g[1:])), 'non-monotonic GPU completion')
    n, i = slowest(pts, pts[cut] if cut is not None else None)
    # The trailing frame after the one-second endpoint does not belong to it.
    active = rows[i+1:i+n+1]
    expect(n>0 and pts[i+n]<=pts[i]+1, name)
    gpu = [(g[j]-g[j-1])*1000 for j in range(i+1,i+n+1)]
    return dict(run=ref['run'], period=ref['period'], kind=name,
                scope=rows[0]['id']+'-'+rows[-1]['id'],
                boundary=rows[cut]['id'] if cut is not None else '',
                prior_gap_ms=gaps[cut-1] if cut is not None else '',
                worst_1s=n, from_id=rows[i]['id'], from_t=rows[i]['t'],
                last_id=rows[i+n]['id'], last_t=rows[i+n]['t'],
                stream=sum(int(r['streaming']) for r in active),
                gpu_med_ms=statistics.median(gpu), gpu_max_ms=max(gpu),
                encode_p95_ms=quantile([float(r['encode_ms']) for r in active],.95),
                heat_low=min(int(r['thermal']) for r in active),
                heat_high=max(int(r['thermal']) for r in active),
                source=ref['source'], sha256=ref['sha256'])


def analyze(folder):
    runs=review(folder)[0]
    expect(len(runs)==56 and runs[0]['mode']=='timing' and runs[0]['build']==192, folder)
    by_id={k:list(v) for k,v in groupby(read(Path(runs[0]['source'])),lambda r:r['id'])}
    out=[]
    for p in range(4):
        sweep=runs[p*14:p*14+5]
        groups=[by_id[r['id']] for r in sweep]
        expect([any(float(r['t'])<0 for r in g) for g in groups]==[True,False,False,False,False],p)
        groups[0]=[r for r in groups[0] if float(r['t'])>=0.]
        for k,(s,g) in enumerate(zip(sweep,groups)):
            expect(len(g)==s['frames'] and s['city']==str(int(k>0)),s['id'])
        line=[r for g in groups for r in g]
        v=profile(line,sweep[0],'continuous')
        expect(v['worst_1s']<=min(x['worst_1s'] for x in sweep),p)
        out.append(v)
        out.append(profile(line[len(groups[0]):],sweep[1],'continuous-city'))
        for g,h in zip(groups,groups[1:]):
            out.append(profile(g+h,sweep[0],'crossing',len(g)))
    return out


if __name__=='__main__':
    target, *paths=map(Path,sys.argv[1:])
    groups=[analyze(path) for path in paths]
    expect(groups and len({g[0]['run'] for g in groups})==len(paths),'invalid or repeated data')
    write(target,[line for g in groups for line in g])
    for g in groups:
        print(g[0]['run'],'city / 4 cross-boundary windows per period')
        for i in range(0,len(g),6):
            print(g[i]['period'],*[x['worst_1s'] for x in g[i+1:i+6]])
