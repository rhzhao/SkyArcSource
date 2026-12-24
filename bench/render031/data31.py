"""Common frame arithmetic. No extrapolated latency and no meter correction."""
from pathlib import Path
from run import D,ROOT,digest
from statistics import mean,median
from collections import Counter,defaultdict
import csv,math,sys,json,os
R=D.parents[1]/'Deliveries/Metal217'
W={'full':range(630),'entry':range(6),'upto500ms':range(6,15),'steady':range(15,630),
    **{k:range(i,i+30) for (k,i) in zip(['port','dome','lake','east','crest','exit'],[186,258,429,489,534,588])}}
W['east9']=[j+i for j in [494,503,513] for i in range(3)]
W['sample504']=[504]
def read(p):
 with p.open(newline='') as f:return list(csv.DictReader(f))
def save(path,data):
 if not data:raise ValueError(f'empty {path}')
 if isinstance(path,str):path=R/'Data'/path
 path.parent.mkdir(parents=True,exist_ok=True)
 with path.open('w',newline='') as o:
  w=csv.DictWriter(o,fieldnames=list(dict.fromkeys(k for v in data for k in v)),lineterminator='\n')
  w.writeheader();w.writerows(({k:(f'{v:.7f}' if type(v)==float else v) for k,v in d.items()} for d in data))
def rates(x):
 return dict(sorted(Counter(x).items()))
def getq(x,q):
 return sorted(x)[max(0,math.ceil(len(x)*q)-1)]
def calc(x,key):
 return {} if not len(x) else {key+'_mean':mean(x),key+'_med':median(x),key+'_95':getq(x,.95),key+'_99':getq(x,.99),key+'_max':max(x)}
def both(d,key,f):
 return [float(d[i][key]) for i in f]
def raw(p):
 assert (p/'ok').is_file(),p
 t=read(p/'raw.csv')
 assert [int(r['frame']) for r in t]==list(range(-60,630)),p
 assert len(set((r['period'],r['lib'],r['quality'],r['gear']) for r in t))==1
 r={int(x['frame']):x for x in t}
 if (p/'resident.csv').is_file():
  keys=read(p/'resident.csv')
  assert [int(y['frame']) for y in keys]==list(range(-60,630))
  for y in keys:r[int(y['frame'])]['membership']=y['keys']
 if (p/'stages.csv').is_file():
  for a in read(p/'stages.csv'):
   i=int(a['repeat'])-61
   expected=r[i];assert int(expected['serial'])==int(a['repeat']) and int(expected['id'])==int(a['id'])
   for k,v in [('v_ms','V'),('f_ms','F')]:
    key=a['stage']+' '+v
    assert key not in r[i]
    r[i][key]=float(a[k])
 if (p/'stream.csv').is_file():
  j=read(p/'stream.csv')
  if len(j)==690:
   for i,y in enumerate(j):
    assert int(y['seq'])==i
    r[i-60].update({'s_'+k:float(y[k]) for k in ['upload_charged_bytes','uploads','upload_resident_bytes','stale','wait_us','active'] if k in y})
 return r
POSE='id frame t x y z cx cy cz speed agl bank throttle gear lib quality period'.split()
def aligned(runs,indices,mirror=True,strict=True):
 skips=Counter();idx=[];miss=[]
 for i in indices:
  t=[r[i] for r in runs];v=t[0]
  assert all(all(u[k]==v[k] for k in POSE) for u in t),(i,'pose mismatch')
  def same(k):return all(y[k]==v[k] for y in t)
  causes=[]
  if not same('heat'):causes.append('heat')
  if any(y['pending']!='0' for y in t):causes.append('pending')
  if mirror and not same('planar'):causes.append('mirror')
  if strict:
   if not all('membership'in y for y in t):causes.append('resident_not_recorded')
   elif not same('membership'):causes.append('resident_mismatch')
  if causes:skips.update(causes);miss.append([i,'+'.join(causes)])
  else:idx.append(i)
 return idx,skips,miss
def continuous(runs,out):
 result=[]
 for p in runs:
  a=raw(p);info=json.loads((p/'run.json').read_text())
  for key,f in {'preroll':range(-60,0),**W}.items():
   t=[a[i] for i in f]
   d=dict(run=p.name,exe=info.get('exe_name',info.get('exe','')[:12]),quality=t[0]['quality'],period=t[0]['period'],library=t[0]['lib'],window=key,n=len(f),heat=rates(x['heat'] for x in t),pending=sum(int(x['pending']) for x in t),mirror=sum(int(x['planar']) for x in t),mem_mib=max(int(x['allocated']) for x in t)/(1<<20))
   for name,field in [('gpu','gpu_ms'),('cpu','encode_ms'),('vertex','Survey and flight V'),('fragment','Survey and flight F'),('mirror_v','Planar reflection V'),('mirror_f','Planar reflection F')]:
    d.update(calc([float(x[field])for x in t if field in x],name))
   if len(f)>=30:
    x=both(a,'gpu_ms',f);d['slowest_30_ms'],d['first_index']=max((sum(x[i:i+30])/30,f[i])for i in range(len(f)-29))
   if 's_upload_charged_bytes' in t[0]:d['uploaded_bytes']=sum(y['s_upload_charged_bytes'] for y in t)
   result.append(d)
 save(out,result)
if __name__=='__main__':
 runs=sorted({p for name in sys.argv[2:] for p in (D/'nora').glob(name) if (p/'ok').is_file()})
 continuous(runs,sys.argv[1])
