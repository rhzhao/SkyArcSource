#!/usr/bin/env python3
"""Add whole-run and city aggregates for a complete 56-leg export."""
import runpy,collections,csv,sys
from pathlib import Path
analyze=runpy.run_path(str(Path(__file__).with_name('duo-results.py')))['analyze']
P=['白天','黄昏','落日','夜间']
for folder in sys.argv[1:]:
 d=Path(folder)
 rows=[{k:(v if k in ('id','scene') else float(v)) for k,v in r.items()} for r in csv.DictReader((d/'flight.csv').open()) if float(r['t'])>=0]
 print(d,len(rows),collections.Counter(r['thermal'] for r in rows))
 groups=collections.defaultdict(list)
 for r in rows:
  p=P[int(r['period'])]
  for label,cond in [('城市八段',r['city']),('城市含加速',r['city'] or int(r['id'])%14==0),('全航线',True),('跨音速',int(r['id'])%14==0),('林地以外',int(r['id'])%14!=8),('住宅与高楼',int(r['id'])%14 in [6,7])]:
   if cond:
    groups[label,p].append(r)
    groups[label,'合计'].append(r)
  if int(r['id'])%14==0:
   m=r['mach']
   k='M < 0.95' if m<.95 else 'M 0.95–1.05' if m<=1.05 else 'M > 1.05'
   groups[k,'合计'].append(r)
 out=[]
 for k in dict.fromkeys(a for a,b in groups):
  for p in P+['合计']:
   if (k,p) not in groups:continue
   result=analyze(groups[k,p])
   out.append(dict(group=k,period=p,**result))
   if p=='合计': print(k,*(result[i] for i in ('fps','worst_1s','p95','p99','peak_mib','over_33ms_pct','frames','missing','bad_gpu')))
 with (d/'groups.csv').open('w') as f:
  w=csv.DictWriter(f,fieldnames=list(out[0]))
  w.writeheader()
  w.writerows(out)
