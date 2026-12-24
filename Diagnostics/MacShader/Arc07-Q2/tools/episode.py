"""Explain baseline jumps descriptively, including system load and all fixed control repeats.
No process names/args outside the compiler guard. No inference of GPU frequency or root cause."""
from persistence import read,write,P
from statistics import mean as avg, median, fmean
from math import ceil
import json,datetime as dt
def p(d,q):
 return sorted(d)[max(0,ceil(q*len(d))-1)]
def run():
 out=[]
 for k in read('baseline-span.csv'):
  batch=k['batch']
  actions=read(batch+'-individual.csv')
  allrows=[r for r in actions if r['zone']=='all']
  prev=None;levels=[]
  series=read(batch+'-continuous.csv')
  for row in allrows:
   if row['tag'] not in ('F','XF'): continue
   name=row['run']
   pfile=P.parent/'logs'/(name+'.json')
   meta=json.loads(pfile.read_text())
   assert meta['name']==name and meta['complete'] and meta['samples']>0 and not meta['overlap'] and meta['peak_heat']==0
   values=[s for s in series if s['run']==name]
   zones=[r for r in actions if r['run']==name]
   assert len(zones)==5 and len(values)==400
   groups={u:[float(v['gpu_ms'])for v in values if v['zone']==u]for u in ('old','lake','east')}
   data=[float(x['gpu_ms']) for x in values]
   start=meta['start'];end=meta['end']
   detail=dict(batch=batch,run=name,slot=row['arm_no'],tag=row['tag'],period=row['period'],start=start,end=end,guard_samples=meta['samples'],thermal=meta['peak_heat'],mean=fmean(data),p95=p(data,.95),p99=p(data,.99),cpu_ms=row['cpu'],uploads=row['uploads'],load_1m=meta.get('load_start',[''])[0],max_interval=meta.get('max_sample_interval',''),test_only_cpu=meta.get('testonly_pcpu_start',''),total=400)
   detail.update({z+'_ms':fmean(d) for z,d in groups.items()})
   if prev:
    delta=[y-x for y,x in zip(data,prev)]
    rel=[d/v*100 for d,v in zip(delta,prev)];sum_delta=sum(delta)
    detail.update(change=fmean(delta),abs_change=fmean(map(abs,delta)),median_relative=median(rel),same_direction=sum(v*sum_delta>0 for v in delta),percent_over_5=sum(abs(x)>5 for x in rel)*.25,seconds_after_last_start=(dt.datetime.fromisoformat(start)-dt.datetime.fromisoformat(last_start)).total_seconds())
   else:detail.update(change='',abs_change='',median_relative='',same_direction='',percent_over_5='',seconds_after_last_start='')
   prev=data;last_start=start;out.append(detail)
 write('baseline-time.csv',out)
 print('retaining',len(out),'baseline runs. all-region shifts exceeding 0.5ms',sum(abs(x['change'])>.5 for x in out if x['change']!=''))
if __name__=='__main__':run()
