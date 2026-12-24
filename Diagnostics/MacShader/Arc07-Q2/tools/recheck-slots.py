"""Reconcile slot transitions for binding and effective draws independently.
Reads only the archived files, never the running host, counts after warm-up.
The legacy binary F-versus-other counter is a separate instrument."""
import csv,sys,hashlib,itertools,statistics,collections,json
from pathlib import Path
M=Path(__file__).resolve().parents[1]; A=M/'analysis'
def rows(p):
 with p.open() as h:return list(csv.DictReader(h))
def key(q):return tuple(q[k] for k in ('role','serial','rep'))
def transition(c):
 return sum(x!=y for x,y in zip(c,c[1:]))
def check(r):
 n=r['run'];root=M/'runs'/n
 if not (root/'multi.csv').is_file():return
 log=json.loads((M/'logs'/(n+'.json')).read_text())
 if 'MAC_MULTI' not in log['env']:return
 assert log['complete'] and not log['overlap'] and log['period']==int(r['period'])
 for name in ('multi.csv','routes.csv','draws.csv','multi-plan.tsv'):
  assert hashlib.sha256((root/name).read_bytes()).hexdigest()==log['files'][name]
 pages=rows(root/'multi.csv');draws=rows(root/'draws.csv')
 by=collections.defaultdict(list)
 for d in draws:by[key(d)].append(d)
 metrics=[]
 routes=rows(root/'routes.csv')
 assert len(routes)*22==len(pages)
 assert not (by.keys()-{key(t) for t in routes})
 for ix,route in enumerate(routes):
  q=pages[22*ix:22*(ix+1)]
  assert all(key(row)==key(route) for row in q)
  assert [int(x['page']) for x in q]==list(range(1,23))
  acts=by[key(route)]
  assert [int(t['page']) for t in acts]==[int(v['page']) for v in q for _ in range(int(v['draws']))]
  assert [int(d['alternate']) for d in acts]==[int(q[int(d['page'])-1]['slot']!='0') for d in acts]
  bound=[v['slot'] for v in q if int(v['bound'])]
  drawn=[q[int(t['page'])-1]['slot'] for t in acts]
  ps,ds=transition(bound),transition(drawn)
  assert ps==sum(int(a['bind_switch']) for a in q)
  assert ds==sum(int(a['draw_switch']) for a in q)
  bp,bd=transition([a!='0' for a in bound]),transition([a!='0' for a in drawn])
  assert (bp,bd,len(bound))==tuple(int(route[h]) for h in ('page_switches','drawn_switches','facade_binds'))
  assert ps>=bp and ds>=bd
  if route['role']!='warm':
   metrics.append((len(bound),ps,ds,bp,bd,int(ps>bp),int(ds>bd)))
 assert len(metrics)==int(r['n'])
 avg=lambda i:round(statistics.mean(z[i] for z in metrics),5)
 return dict(run=n,tag=r['tag'],period=r['period'],n=len(metrics),read=r['read'],defer=log['env'].get('MAC_DEFER','0'),mean_bindings=avg(0),slot_switch=avg(1),draw_switch=avg(2),bool_switch=avg(3),bool_draw=avg(4),switch_hidden_frames=sum(v[5] for v in metrics),draw_hidden_frames=sum(v[6] for v in metrics))
def go():
 ts={}
 for name in sys.argv[1:]:
  for r in rows(A/(name+'-audit.csv')):
   res=check(r)
   if res:assert ts.setdefault(res['run'],res)==res
 assert ts
 with (A/'per-slot-comparison.csv').open('w',newline='') as h:
  w=csv.DictWriter(h,fieldnames=list(next(iter(ts.values()))));w.writeheader();w.writerows(ts.values())
 print(len(ts),'runs',sum(q['n'] for q in ts.values()),'formal frames, reduced counts compared to binary:',sum(q['switch_hidden_frames'] for q in ts.values()),sum(q['draw_hidden_frames'] for q in ts.values()))
if __name__=='__main__':go()
