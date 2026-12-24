"""Summarize raw planning results and paired command-sink blocks."""
from pathlib import Path
from collections import defaultdict
import csv, math, statistics as st
def read(p):
    with Path(p+'.csv').open() as f: return list(csv.DictReader(f))
def p95(x):return sorted(x)[math.ceil(len(x)*.95)-1]
frames=defaultdict(list)
for r in read('frames'):
    frames[(r['mode'],r['policy'])].append(r)
cpu=defaultdict(list)
for r in read('cpu'):
    cpu[(r['mode'],r['policy'])].append(r)
sums=[]
for (mode,policy), rows in frames.items():
    def group(name,mask):
        a=[r for r in rows if mask(r)]
        if not a:return
        def vals(k):return [int(r[k]) for r in a]
        def s(k):return sum(vals(k))
        t=s('triangles')
        cov=[100*int(r['hinted_triangles'])/int(r['triangles'])for r in a if int(r['triangles'])]
        sums.append(dict(mode=mode,policy=policy,group=name,n=len(a),empty=len(a)-len(cov),triangles=t,covered=s('hinted_triangles'),coverage_pct=round(100*s('hinted_triangles')/t,5),min_pct=round(min(cov),5),max_pct=round(max(cov),5),parents_med=st.median(vals('parents')),draws_med=st.median(vals('draws')),extra_draws_med=st.median(vals('extra_draws')),extra_draws_max=max(vals('extra_draws')),extra_pso_med=st.median(vals('extra_pso')),extra_pso_max=max(vals('extra_pso')),records=a[0]['hint_records'],bytes=a[0]['bytes']))
    group('static',lambda r:r['serial']=='0')
    group('dome_8.8',lambda r:r['serial']=='325')
    if len(rows)==691:
        group('town',lambda r:7.37<=float(r['t'])<9.6 and r['shot']=='0')
        group('route',lambda r:float(r['t'])>=0 and r['shot']=='0')
    for r in rows:
        if int(r['draws'])!=int(r['parents'])+int(r['extra_draws']):raise ValueError('mismatch')
        if policy=='bounded' and int(r['extra_draws'])>32:raise ValueError('budget')
        if policy in ['parent','page'] and int(r['extra_draws'])!=0:raise ValueError('split')
stats=[]
for (mode,policy), rows in cpu.items():
    def med(k):return round(st.median([float(r[k])for r in rows]),3)
    stats.append(dict(mode=mode,policy=policy,blocks=len(rows),base_ns=med('paired_baseline_ns_per_frame'),candidate_ns=med('policy_ns_per_frame'),delta_ns=med('extra_ns_per_frame'),delta_p95_ns=p95([float(r['extra_ns_per_frame'])for r in rows]),payload=rows[0]['bank_payload_bytes'],headers=rows[0]['bank_headers_bytes'],scratch=rows[0]['work_scratch_capacity_bytes']))
for fname,rows in [('summary',sums),('cost',stats)]:
    with Path(fname+'.csv').open('w') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
print('frames',sum(map(len,frames.values())), 'paired CPU blocks',sum(map(len,cpu.values())))
print('pages',sum(1 for r in read('pages') if r['mode']=='Mono'),'tiles',len(read('tiles')))
whole=read('whole')
cost=read('whole-cpu')
with Path('whole-summary.txt').open('w') as f:
    for label,mask in [
        ('static',lambda r:r['serial']=='0'),
        ('dome',lambda r:r['serial']=='325'),
        ('town',lambda r:7.37<=float(r['t'])<9.60 and r['shot']=='0'),
        ('route',lambda r:float(r['t'])>=0 and r['shot']=='0')]:
        a=[r for r in whole if mask(r)]
        def total(k):return sum(int(r[k])for r in a)
        def pct(k):return total(k)/total('triangles')*100
        print(label,len(a),total('triangles'),total('six'),total('nine'),pct('six'),pct('nine'),pct('six')+pct('nine'),total('extra_draws'),total('extra_pso'),file=f)
    for k in ('baseline_ns','candidate_ns','delta_ns'):
        x=[float(r[k]) for r in cost]
        print(k,len(x),st.median(x),p95(x),file=f)
