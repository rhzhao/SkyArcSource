"""Reanalyze raw repetitions, never a quantile of averaged frames.
The original gate is a mean screen. The second explicitly includes sign cancellation,
bracketed F variation and tails; neither signifies an on-screen frame rate."""
import statistics as st,math,csv,sys,re
from collections import defaultdict
from pathlib import Path
A=Path(__file__).resolve().parents[1]/'analysis'
def field(v):return round(float(v),6)
def q(x,p):
 s=sorted(x)
 return s[math.ceil(p*len(s))-1]
def direction(names):
 """Direction must be physically reversed, not inferred from a filename."""
 assert len(names) in (1,2)
 if len(names)==1:
  a=names[0]
  assert len(a)>=5 and a==a[::-1] and a[0][0] in ('F','XF'),a
  return [['up' if i<len(a)//2 else 'down' if i>=(len(a)+1)//2 else 'pivot' for i in range(len(a))]]
 x,y=names
 assert x==y[::-1] and x!=y and x[0][0]==x[-1][0] in ('F','XF'),(x,y)
 return [['up']*len(x),['down']*len(y)]
def per(d,zone_ids):
 groups=defaultdict(list);cpu=defaultdict(list)
 for t in d['formal']:
  pose=int(t['serial'])
  if pose not in zone_ids:continue
  groups[pose].append(float(t['gpu_ms']));cpu[pose].append(float(t['cpu_ms']))
 assert set(groups)==set(zone_ids)
 assert all(len(x)==int(d['env']['SKYARC_REPS']) for x in groups.values())
 vals=[x for v in groups.values() for x in v];count=len(vals)
 cp=[x for v in cpu.values() for x in v];cv=st.median(cp)
 v=dict(reps=count,rep_avg=st.mean(vals),rep_p95=q(vals,.95),rep_p99=q(vals,.99),rep_max=max(vals),
   pose_med_max=max(st.median(z) for z in groups.values()),median_range=st.median(max(z)-min(z) for z in groups.values()),
   worst_range=max(max(z)-min(z) for z in groups.values()),median_iqr=st.median(q(z,.75)-q(z,.25) for z in groups.values()),
   cpu_p50=cv,cpu_p95=q(cp,.95),cpu_p99=q(cp,.99))
 assert 0<v['rep_p95']<=v['rep_p99']<=v['rep_max']
 return v
def receipts(data):
 """Expand all pre-warm filtered hardware durations in each run."""
 arms=[arm for b in data for arm in b]
 assert len({(d['exe_sha'],d['period'],d['seq'],d['read'],d['env']['SKYARC_REPS'],d['env']['SKYARC_WARM'],tuple(d['pts'])) for d in arms})==1
 assert not arms[0]['seq'] and not arms[0]['read']
 def key(r):
  e=r['env']
  return tuple([r['tag']]+[e.get(k) for k in ('SKYARC_XFULL','SKYARC_X_RESOLVE','MAC_DIGEST','MAC_MULTI','MAC_RULE','MAC_ANY','MAC_ALLOW','MAC_FUNC','MAC_DEFER','MAC_MATH')])
 order=direction([[key(d) for d in b] for b in data])
 records={}
 for dirs,b in zip(order,data):
  for d,o in zip(b,dirs):
   assert d['name'] not in records
   records[d['name']]=(d,o)
 return records
def augment(table,raw,blocks):
 from stats import window
 ids=receipts(blocks);ran={}
 def metrics(name,z):
  if (name,z) not in ran:
   d,o=ids[name]
   ran[name,z]=per(d,[p for p in d['poses'] if z=='all' or window(p)==z])
  return ran[name,z]
 by=defaultdict(list)
 for x in raw:by[x['run']].append(x)
 for u in table:
  n=u['run'];z=u['zone'];now=metrics(n,z);ref=by[n][0];l,r=ref['before'],ref['after']
  left,right=metrics(l,z),metrics(r,z)
  u.update(before=l,after=r,direction=ids[n][1],repetitions=now['reps'])
  u.update({k:field(v) for k,v in now.items() if k!='reps'})
  for k in ('rep_p95','rep_p99','rep_max','pose_med_max','cpu_p50','cpu_p95','cpu_p99'):
   base=left[k] if u['tag']=='FF' else (left[k]+right[k])/2
   u.update({k+'_F':field(base),k+'_drift':field(abs(left[k]-right[k])),k+'_gain':field(base-now[k])})
  u['pair_max']=field(max(x['spread'] for x in by[n] if z=='all' or x['zone']==z))
  u['cpu_change']=field(now['cpu_p50']/u['cpu_p50_F']-1)
  assert abs(u['pose_med_max']-u['max'])<=.000006
  for k in ('max','maxF'):del u[k]
def append(compact,table):
 for row in compact:
  z=row['zone'];tag=row['tag']
  data=[r for r in table if r['tag']==tag and r['zone']==z]
  ns=[r for r in table if r['tag']=='FF' and r['zone']==z];assert ns
  agree=sorted(r['direction'] for r in data)==['down','up']
  if tag!='FF' and 'e_F'!=tag:assert agree,(z,tag)
  row['directions']=int(agree)
  row['screen']=int(row['screen'] and agree and row['poses']>1)
  for k in ('rep_p95','rep_p99','rep_max','pose_med_max','rep_p95_F','rep_p99_F','rep_max_F','rep_p95_gain','rep_p99_gain','median_range','median_iqr','cpu_p50','cpu_p50_F','cpu_p95','cpu_p99'):
   row[k]=field(st.mean(r[k] for r in data))
  row['repetitions']=data[0]['repetitions']
  row['pair_max']=max(r['pair_max'] for r in data)
  row['worst_range']=max(r['worst_range'] for r in data)
  row['cpu_large']=int(max(abs(r['cpu_change']) for r in data)>.20)
  row['abs_cut']=max([row['cut']]+[x['pair_abs'] for x in data+ns])
  row['abs_screen']=int(row['screen'] and row['min_gain']>row['abs_cut'])
  for k in ('rep_p95','rep_p99'):
   noise=max(r[k+'_drift'] for r in ns+data)
   row[k+'_noise']=noise
   row[k+'_alert']=int(any(r[k+'_gain'] < -max(.10,noise) for r in data))
  row['stable']=int(row['abs_screen'] and not any(row[k] for k in ('cpu_large','rep_p95_alert','rep_p99_alert')))
def run(label,names):
 from stats import summary,pair,batch
 groups=[batch(n,0) for n in names]
 assert all(groups)
 data=[]
 for n,b in zip(names,groups):
  data+=pair(n,b)
 return summary(label,data,groups)
if __name__=='__main__':
 for name in sys.argv[1:]:
  run(name,{'r1':['t1a','t1b'],'r1x':['t1x'],'confirm1':['confirm1']}.get(name,[name+'up',name+'down']))
