"""Read-only reanalysis of pre-registered holdout, paired by fresh run within each block.
Uses interval endpoint by simulation t, retaining all real presented formal frames.
"""
from package_217 import *
from decimal import Decimal
from statistics import mean,median
from math import ceil
root=P/'holdout'
def read(f):
 with f.open() as h:return list(csv.DictReader(h))
def ints(x):return int(Decimal(x)*10**8)
def measure(f,ident,period):
 run=json.loads((f/'run.json').read_text()); meta=json.loads((f/'metrics.json').read_text())
 assert all(obj['build']==217 and obj['period']==period and obj['mode']=='nora' for obj in (run,meta))
 assert run['run']==f.name and 'Duo aircraft=Arc07' in (f/'launch.log').read_text()
 flight,nora=[read(f/'data'/name) for name in ('flight.csv','nora.csv')]
 assert len(flight)==len(nora)
 base=[]
 for j,(a,b) in enumerate(zip(flight,nora)):
  assert a['t']==b['t'] and a['id']==b['id'] and int(b['serial'])==j+1
  if float(a['t'])<0:continue
  assert all(int(a[k])==v for k,v in dict(period=period,status=4,w=1536,h=1081,out_w=2853,out_h=2007,rt=1,fx=1,quality=1,weather=0,skips=0,interrupted=0,mist_test=0,full_mirror=0,low_power=0).items())
  assert b['aircraft']=='Arc07' and float(b['gear'])==0
  p,start,end=map(ints,[a['present_s'],a['gpu_start_s'],a['gpu_end_s']])
  assert 0<start<end<=p
  row=dict(t=float(a['t']),p=p,start=start,end=end,heat=int(a['thermal']),encode=float(a['encode_ms']),wait=float(a['drawable_ms']),uploads=int(b['uploads']),stream=int(a['streaming']),charge=int(b['charged_bytes']),mirror=int(b['planar']))
  if base:
   prev=base[-1]
   assert row['t']>prev['t'] and p>prev['p'] and start>prev['start'] and end>prev['end']
   row.update(dt=(p-prev['p'])/1e5,gpu=(end-prev['end'])/1e5,gap=max(0,start-prev['end'])/1e5)
  base.append(row)
 assert len(base)==meta['all']['frames']
 worst=meta['all']['worst_second']
 from bisect import bisect_right
 stamps=[x['p'] for x in base]
 # (p,p+1s] across any two adjacent landmarks.
 low=min((bisect_right(stamps,p+10**8)-i-1,i) for i,p in enumerate(stamps) if p+10**8<=stamps[-1])
 assert low[0]==worst['frames'] and abs(base[low[1]]['t']-worst['start_t'])<1e-4,(low,worst)
 rows=[]
 for name,(l,h) in [('all',(0,21))]+[(f'W{i+1}',v) for i,v in enumerate(plan['window_sec'])]:
  fr=[x for x in base if l<=x['t']<h]
  pack=[x for x in fr if 'dt' in x]
  dt=sorted(x['dt'] for x in pack)
  stat=lambda k:round(mean(x[k] for x in pack),6)
  rows.append(dict(**ident,scope=name,t0=l,t1=h,n=len(dt),heat='>'.join(str(v['heat']) for i,v in enumerate(fr) if i==0 or v['heat']!=fr[i-1]['heat']),dt_ms=stat('dt'),p95_ms=dt[ceil(len(dt)*.95)-1],p99_ms=dt[ceil(len(dt)*.99)-1],gpu_completion_ms=stat('gpu'),encode_ms=stat('encode'),wait_ms=stat('wait'),gap_ms=stat('gap'),gap_count=sum(x['gap']>0 for x in pack),uploads=sum(x['uploads'] for x in fr),charged=sum(x['charge'] for x in fr),stream=sum(x['stream'] for x in fr),planar=sum(x['mirror'] for x in fr),fps=meta['all']['fps'] if name=='all' else '',worst_frames=low[0] if name=='all' else '',worst_start=worst['start_t'] if name=='all' else '',flight_hash=digest(f/'data/flight.csv'),nora_hash=digest(f/'data/nora.csv')))
 return rows
def main():
 global plan
 plan=json.loads((root/'Plan.json').read_text())
 assert plan['order']==[1,0,0,1] and plan['runs_per_period_block']==3
 collected=read(root/'runs.csv')
 assert len({r['name'] for r in collected})==len(collected)
 rows=[];paired=[]
 for n,r in enumerate(collected):
  i,j=divmod(n,3)
  assert int(r['block'])==i and int(r['slot'])==j and int(r['period'])==plan['order'][i]
  if n:assert float(r['start'])-float(collected[n-1]['end'])>=int(r['planned_pause'])-.1
  assert float(r['end'])>float(r['start'])>(root/'Plan.json').stat().st_mtime
  rows+=measure(root/r['name'],dict(block=i,position=j,period=plan['order'][i],run=r['name']),plan['order'][i])
 for i in range(len(collected)//3):
  for scope in ['all']+[f'W{i}' for i in range(1,7)]:
   a,b,c=[r for r in rows if r['block']==i and r['scope']==scope]
   paired.append(dict(block=i,period=a['period'],scope=scope,heat='/'.join(r['heat'] for r in [a,b,c]),dt1=a['dt_ms'],dt2=b['dt_ms'],dt3=c['dt_ms'],**{k:round(c[k]-a[k],5) for k in ('dt_ms','p95_ms','p99_ms','gpu_completion_ms','wait_ms','encode_ms','gap_ms','uploads','stream')}))
 if 'final' in sys.argv:
  assert len(rows)==84 and len(paired)==28
  dest=R/'Duo/Holdout'
  for name in ['runs.csv','Plan.json']:cp(root/name,dest/name)
  for x in collected:
   for name in ('run.json','metrics.json','data/flight.csv','data/nora.csv'):
    cp(root/x['name']/name,dest/'Raw'/x['name']/name)
  save_csv(dest/'Windows.csv',rows);save_csv(dest/'Contrasts.csv',paired)
  cp(Path(__file__),dest/Path(__file__).name)
 print('verified',len(collected),'runs')
 for scope in ('all','W2','W3','W4','W5','W6'):
  delta=[r['dt_ms'] for r in paired if r['scope']==scope]
  if delta:print(scope,delta,'mean',round(mean(delta),3))
if __name__=='__main__':main()
