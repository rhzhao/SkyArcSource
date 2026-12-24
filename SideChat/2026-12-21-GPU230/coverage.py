"""Recount submitted indices for D1 frozen draws. Not pixel or runtime evidence."""
import csv, collections, pathlib, statistics
base=pathlib.Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/jobs/D1')
def rows(name):
    with (base/name).open() as f:
        yield from csv.DictReader(f)
m=collections.defaultdict(set)
for r in rows('materials.csv'):
    m[int(r['page'])].add(int(r['material']))
assert len(m)==22 and all(len(v)>1 for v in m.values())
draws=collections.defaultdict(list)
for r in rows('parent.csv'):
    start,end=int(r['first_index']), int(r['end_index'])
    assert start%3==0 and end%3==0 and end>start
    draws[int(r['serial'])].append((int(r['page']),(end-start)//3))
fs=list(rows('whole.csv'))
assert len(fs)==len({r['serial'] for r in fs})==691  # static frame 0 and 690 poses
for r in fs:
    a=draws[int(r['serial'])]
    assert sum(n for p,n in a)==int(r['triangles']) and len(a)==int(r['draws'])
out=csv.writer(__import__('sys').stdout,lineterminator='\n')
out.writerow('window frames test draws triangles eligible_d eligible_t eligible_t_pct pages_with_excluded_value frames_with_excluded_page transitions_median transitions_max'.split())
for window,lo,hi in [('old',7.37,9.60),('east',16.30,17.30),('route',0,1000)]:
    pick=[draws[int(r['serial'])] for r in fs if lo<=float(r['t'])<hi and r['shot']=='0']
    if window=='old': assert len(pick)==65 and sum(n for a in pick for p,n in a)==414400472
    for label,exclude in [('without31',{31}),('without32_37_63',{32,37,63})]:
        bad={p for p,v in m.items() if v&exclude}
        cnt=sum(any(p in bad for p,n in a) for a in pick)
        eligible=[n for a in pick for p,n in a if p not in bad]
        transitions=[sum((p in bad)!=(q in bad) for (p,_),(q,_) in zip(a,a[1:])) for a in pick]
        total=sum(n for a in pick for p,n in a)
        out.writerow([window,len(pick),label,sum(map(len,pick)),total,len(eligible),sum(eligible),round(100*sum(eligible)/total,5),'|'.join(map(str,sorted(bad))),cnt,statistics.median(transitions),max(transitions)])
