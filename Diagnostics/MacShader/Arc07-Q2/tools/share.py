"""Page routing census. Shares are of submitted main-view facade index triangles, not visible pixels."""
import csv,sys,statistics as st,collections,json
from pathlib import Path
A=Path(__file__).resolve().parents[1]/'analysis'
def rows(path):
 with path.open() as f:
  yield from csv.DictReader(f)
def put(p,data):
 with p.open('w',newline='') as f:
  wr=csv.DictWriter(f,fieldnames=data[0].keys());wr.writeheader();wr.writerows(data)
def census(name):
 rc=next(p for p in rows(A/(name+'-audit.csv')) if p['tag']=='a_R2C')
 host=A.parent/'runs'/rc['run']
 obs=[x for x in rows(host/'observed.csv') if x['role']!='warm']
 lookup={(int(t['serial']),int(t['rep'])):t for t in obs}
 assert len(lookup)==len(obs)
 allpages=collections.defaultdict(dict)
 slots={}
 for q in rows(host/'multi.csv'):
  if q['role']=='warm':continue
  k=int(q['serial']),int(q['rep'])
  page=int(q['page']); kind=q['name']
  assert page not in allpages[k] and slots.setdefault(page,kind)==kind
  assert q['uniform']=='1' and q['bound']=='1'
  assert kind in ('h','o','g','F') and int(q['indices'])%3==0
  allpages[k][page]=q
 assert allpages.keys()==lookup.keys()
 alt=(6,22)
 samples=[]
 for (s,rep),obs in lookup.items():
  meta=allpages[(s,rep)]
  assert set(meta)==set(range(1,23))
  tri=collections.Counter();draws=collections.Counter()
  for i,q in meta.items():
   tri[slots[i]]+=int(q['indices'])//3
   draws[slots[i]]+=int(q['draws'])
  zone=('old' if s<=348 else 'lake' if s<=523 else 'east' if s<=600 else 'tail')
  rec=dict(run=rc['run'],frame=s,t=obs['t'],rep=rep,zone=zone,total=sum(tri.values()),draws=sum(draws.values()),bindings=sum(int(q['bound']) for q in meta.values()),sw=sum(int(q['bind_switch']) for q in meta.values()),used_sw=sum(int(q['draw_switch']) for q in meta.values()))
  assert (rec['sw'],rec['bindings'])==alt
  for name2 in ['h','o','g','F']:
   rec[name2]=tri[name2];rec['calls_'+name2]=draws[name2]
  samples.append(rec)
 put(A/(name+'-census.csv'),samples)
 out=[]
 for z in ['all','old','lake','east','tail']:
  vals=[r for r in samples if z=='all' or r['zone']==z]
  if not vals:continue
  tot=lambda k:sum(q[k] for q in vals)
  s=dict(batch=name,period=rc['period'],zone=z,poses=len({x['frame'] for x in vals}),samples=len(vals),draws=tot('draws'),triangles=tot('total'),mean_sw=st.mean(q['sw'] for q in vals),effective_sw=st.mean(q['used_sw'] for q in vals))
  for k in ['h','o','g','F']:
   s[k+'_pct']=round(100*tot(k)/tot('total'),4) if tot('total') else None
   s[k+'_draws']=tot('calls_'+k)
  out.append(s)
 put(A/(name+'-shares.csv'),out)
 print(name,[(r['zone'],r['h_pct'],r['o_pct'],r['g_pct']) for r in out])
for arg in sys.argv[1:]:census(arg)
