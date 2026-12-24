"""Order repeated trouble spots by observed excess time above the target budget.

Group by flight path across the four periods, do not double count slow seconds
or infer possible gains by adding overlapping pass timings.
"""
import csv
from collections import defaultdict
import json
from pathlib import Path
import sys
from durability import expect, read, review, write


def costs(folder):
    checked=review(folder)[0]
    expect(len(checked)==56 and all(r['mode']=='timing' and r['build']==192 for r in checked),folder)
    by_leg=defaultdict(list)
    for row in read(Path(checked[0]['source'])):
        if float(row['t'])>=0:
            by_leg[row['id']].append(row)
    report=[]
    for leg in checked:
        k=leg['id']
        rows=by_leg[k]
        neighbors=list(zip(rows,rows[1:]))
        gaps=[(float(b['present_s'])-float(a['present_s']))*1000 for a,b in neighbors]
        expect(len(gaps)==leg['frames']-1,k)
        def deficit(hz):
            return [max(g-1000/hz,0) for g in gaps]
        excess=deficit(45)
        flagged=sum(q for q,(a,b) in zip(excess,neighbors) if '1' in (a['streaming'],b['streaming']))
        beginning=sum(q for q,(a,b) in zip(excess,neighbors) if float(b['t'])<2)
        report.append(dict(run=leg['run'],id=k,path=(int(k)-1)%14+1,scene=leg['scene'],city=leg['city'],
                          heat_lo=leg['heat_min'],heat_hi=leg['heat_max'],frames=leg['frames'],
                          fps=leg['fps'],worst_1s=leg['worst_1s'],duration_ms=sum(gaps),
                          excess45_ms=sum(excess), excess30_ms=sum(deficit(30)),
                          excess45_first2_ms=beginning,excess45_stream_overlap_ms=flagged))
    return report


def summarize(records):
    by_path=defaultdict(list)
    for row in records:
        by_path[row['path']].append(row)
    totals=[]
    for k,legs in by_path.items():
        expect(len(set((r['id'],r['run']) for r in legs))==len(legs) and
               len({r['city'] for r in legs})==1 and len({r['scene'] for r in legs})==1,k)
        def field(name):
            return sum(r[name] for r in legs)
        w=field('excess45_ms')
        slowest=min(legs,key=lambda r:r['worst_1s'])
        totals.append(dict(path=k,ids=' '.join(sorted(set(r['id'] for r in legs))),
                       scene=legs[0]['scene'],city=legs[0]['city'],legs=len(legs),
                       below45=sum(r['fps']<45 for r in legs),
                       worst_below30=sum(r['worst_1s']<30 for r in legs),
                       lowest=slowest['worst_1s'],slowest_id=slowest['id'],
                       fps=1000*sum(r['frames']-1 for r in legs)/field('duration_ms'),
                       spent_s=field('duration_ms')/1000,
                       excess45_s=w/1000,excess30_s=field('excess30_ms')/1000,
                       fraction_first2=field('excess45_first2_ms')/w if w else None,
                       fraction_stream_overlap=field('excess45_stream_overlap_ms')/w if w else None))
    return sorted(totals,key=lambda x:-x['excess45_s'])


if __name__=='__main__':
    root=Path(sys.argv[1])
    data=[r for p in map(Path,sys.argv[2:]) for r in costs(p)]
    expect(len(data)>=56,'missing input')
    ordered=summarize(data)
    root.mkdir(parents=True,exist_ok=False)
    write(root/'legs.csv',data)
    write(root/'priority.csv',ordered)
    for r in ordered:
        print(r['ids'], r['scene'],r['city'],r['worst_below30'],
              *[round(r[v],2) if r[v] is not None else None
                for v in ('fps','excess45_s','excess30_s','fraction_first2','fraction_stream_overlap')])
