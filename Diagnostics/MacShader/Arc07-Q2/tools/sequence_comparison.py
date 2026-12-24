"""Consecutive unthinned sampled Mac frames. No displayed frame rate is derived."""
from stats import *
import datetime as dt
def line(a,m):
 return sum(x*(i+1) for i,x in enumerate(a))/sum(range(1,len(a)+1))
def cols(data):
 return np.asarray(data,dtype=float)
def robust(a):
 return float(np.median(a))
def score(n,ref,q):
 a=cols([float(x['gpu_ms']) for x in ref['formal']])
 v=cols([float(x['gpu_ms']) for x in q['formal']])
 seq=[int(x['serial']) for x in ref['formal']]
 assert seq==list(range(seq[0],seq[-1]+1))
 assert len(a)==len(v)
 assert not ref['read'] and not q['read'] and ref['seq'] and q['seq']
 def collect(label,cond):
  ids=[i for i,s in enumerate(seq) if cond(i,s)]
  if not ids:return None
  old=a[ids];new=v[ids];diff=old-new
  def extrema(y):
   return [float(f(y)) for f in (np.mean,np.median,lambda x:pct(x,.95),lambda x:pct(x,.99),max)]
  out=dict(series=n,tag=q['tag'],reference=ref['name'],actual=q['name'],zone=label,n=len(ids),heat_F=ref['peak_heat'],heat_alt=q['peak_heat'])
  for name,values in zip(('F','alt'),(old,new)):
   for k,b in zip(('avg','p50','p95','p99','max'),extrema(values)):out[name+'_'+k]=round(b,6)
  for arm,dd in zip(('F','alt'),(ref,q)):
   out[arm+'_uploads']=sum(int(dd['formal'][i]['uploads']) for i in ids)
   out[arm+'_cpu_ms']=round(float(np.mean([float(dd['formal'][i]['cpu_ms']) for i in ids])),6)
   out[arm+'_peak_alloc_mib']=round(max(int(dd['formal'][i]['allocated']) for i in ids)/1048576,3)
  out.update(gain=round(float(np.mean(diff)),6),median_gain=round(robust(diff),6),gain_pct=round(float(100*np.mean(diff)/np.mean(old)),4),faster=int((diff>0).sum()))
  return out
 return [r for r in [collect('all',lambda i,s:True),collect('old',lambda i,s:s<=348),collect('lake',lambda i,s:348<s<=523),collect('east',lambda i,s:523<s<=600),collect('tail',lambda i,s:s>600)] if r]
def execute(n):
 b=batch(n,1)
 rr=[];first=b[0];assert first['tag'] in ('F','XF') and b[-1]['tag'] in ('F','XF')
 for d in b[1:]:
  rr+=score(n,first,d)
 outcsv(A/(n+'-continuous-vs-first.csv'),rr)
 # Primary before/after and real single-run percentiles live in continuous_pairs.py.
 for d in b:prim(d)
 v=[]
 for d in b:
  for r in d['formal']:
   v.append(dict(run=d['name'],tag=d['tag'],period=d['period'],serial=r['serial'],t=r['t'],zone=window(int(r['serial'])),gpu_ms=r['gpu_ms'],cpu_ms=r['cpu_ms'],upload=r['uploads'],charge=r['charged'],heat=r['heat'],heat_before=r.get('heat_before',''),allocated=r['allocated']))
 outcsv(A/(n+'-continuous.csv'),v)
if __name__=='__main__':
 for n in sys.argv[1:]:execute(n)
