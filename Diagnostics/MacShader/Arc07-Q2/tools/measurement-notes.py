"""Descriptive analysis of existing data. No new performance screen. CPU wall time through encode only."""
from pathlib import Path
from statistics import median, fmean
import collections,json,math
from persistence import P,read,write
def analyze():
 records=[];refdata=collections.defaultdict(list); byrun=collections.defaultdict(list); uploads=None
 indexed={r['name']:r for r in read('run-verification.csv')}
 check={r['name']:r for r in read('all-trials.csv') if r['status']=='complete'}
 assert set(indexed)==set(check)
 for field in ['flags','unproven','issues','blocked']:
  counts=collections.Counter()
  for r in indexed.values():
   counts.update((r['role'],str(x)[:55]) for x in json.loads(r[field]))
  print(field,counts.most_common(8))
 for v in read('baseline-span.csv'):
  bat=v['batch']
  for d in read(bat+'-continuous.csv'):
   key=d['run']
   verify=indexed[key]
   assert (verify['seq'],verify['read'],check[key]['thermal'],d['heat'],d['heat_before'])==('1','0','0','0','0')
   assert (verify['tag'],verify['period'],verify['batch'])==(d['tag'],d['period'],bat)
   i=int(d['serial']);u=int(d['upload']);z=int(d['charge'])
   cpu=float(d['cpu_ms']);gpu=float(d['gpu_ms'])
   assert cpu>0 and gpu>0
   if verify['role']=='reference': refdata[i].append((cpu,gpu,u,z))
   byrun[key].append((i,cpu,gpu,u,z))
   if (bat in ('repa0','repa1','seqwide0','seqwide1','seqa0','seqa1') and i==581):
    records.append(dict(batch=bat,run=key,tag=d['tag'],role=verify['role'],serial=i,uploads=u,charged=z,encode_ms=cpu,gpu_ms=gpu))
 def pct(x,q):return sorted(x)[math.ceil(len(x)*q)-1]
 details=[]; lasts=[]
 for key,items in byrun.items():
  assert [i[0] for i in items]==list(range(211,611))
  assert len(items)==400
  upload=[(d[0],d[3],d[4])for d in items if d[3]]
  assert len(upload)==29 and sum(u[1]for u in upload)==47 and sum(u[2]for u in upload)==37054888
  if uploads is None:uploads=upload
  assert uploads==upload
  top=max(items,key=lambda x:x[1])
  row=indexed[key]
  lasts.append(dict(batch=row['batch'],run=key,role=row['role'],tag=row['tag'],period=row['period'],peak_pose=top[0],peak_encode_ms=top[1],gpu_here=top[2],uploads=top[3],bytes=top[4],p95_encode=pct([d[1]for d in items],.95),p99_encode=pct([d[1]for d in items],.99),enc_gt_16_67=sum(d[1]>1000/60 for d in items)))
 assert len(byrun)==344
 assert set(refdata)==set(range(211,611))
 for i,items in sorted(refdata.items()):
  assert len(items)==202 and len({q[2:] for q in items})==1
  cpu,gpu,u,z=zip(*items)
  details.append(dict(pose=i,N=len(items),uploads=u[0],charged=z[0],cpu_med=median(cpu),cpu_p95=pct(cpu,.95),cpu_min=min(cpu),cpu_max=max(cpu),gpu_med=median(gpu),gpu_p95=pct(gpu,.95),encode_over16_67=sum(d>1000/60 for d in cpu)))
 print('5 largest medians at 202 F runs, ordered by CPU encode, descriptive only')
 for q in sorted(details,key=lambda q:-q['cpu_med'])[:5]:print(q)
 print('Max pose, 344 arms',collections.Counter(x['peak_pose']for x in lasts).most_common(5))
 print('Min/median/max CPU max all arms', min(x['peak_encode_ms']for x in lasts),median(x['peak_encode_ms']for x in lasts),max(x['peak_encode_ms']for x in lasts))
 print('CPU ms p99 over 344',median(x['p99_encode']for x in lasts),'mean of pose medians',fmean(x['cpu_med']for x in details),'median of pose medians',median(x['cpu_med']for x in details))
 write('mac-encode-by-pose.csv',details);write('mac-encode-by-run.csv',lasts);write('mac-581.csv',records)
if __name__=='__main__': analyze()
