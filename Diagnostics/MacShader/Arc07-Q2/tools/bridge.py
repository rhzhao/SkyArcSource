"""One small report per finished group. Bind the main stats and roles to the E2 JSON, including F and controls.
Never judge the success of the following group. Incomplete runs are never read by an author."""
from pathlib import Path
from eligibility import labels
import statistics as st,json,csv,sys,collections
import echo_pairs as echo
M=Path(__file__).resolve().parents[1];A=M/'analysis'
def published(group):
 batches=['seq'+group+str(j) for j in (0,1)] if group!='isolated' else ['t2isolated0','t2isolated1']
 if group in ('repx','repa'):batches=[group+'0',group+'1']
 ro={q['tag']:q['role']for q in echo.read(A/'fixed-roles.csv')}
 out=[]
 for n in batches:
  seq=n.startswith(('seq','rep'))
  paired=echo.read(A/(n+('-paired.csv' if seq else '-stats.csv')))
  slot={}
  for src in [n] if seq else [n+'up',n+'down']:
   for r in echo.read(A/'for-r3'/(src+'-verify.csv')):
    current=labels(r);assert current['classified']=='1' and current['role']==ro[r['tag']],current['name']
    if current['role']=='reference':continue
    assert current['bracket_ok']=='1'
    slot[current['name']]=current
  main=[p for p in paired if p['zone']=='all' and p['tag'] not in ('FF','drift')]
  assert len(main)==len(slot)==len({p['run'] for p in main}) and set(slot)=={p['run']for p in main}
  for p in main:
   t=slot[p['run']];nF='left'if seq else 'before';end='right'if seq else 'after'
   assert (t['before'],t['after'])==(p[nF],p[end])
   z=json.loads((A/'for-r3'/(p['run']+'.json')).read_text())['info']['bracket']
   l,q,r=[echo.raw(i)for i in (p[nF],p['run'],p[end])]
   assert list(l[0])==list(q[0])==list(r[0]) and l[4:6]==q[4:6]==r[4:6]
   gain=st.mean((l[0][s]+r[0][s])/2 - q[0][s] for s in l[0])
   d=dict(series=n,run=t['name'],tag=t['tag'],role=t['role'],direction=p['direction'],before=t['before'],after=t['after'],poses=len(q[0]),gain=gain,uploads=q[4],charged=q[5],peak_mib=q[6],check_mean=max(abs(gain-float(p['gpu_saved'if seq else 'gain'])),abs(gain-z['all']['gain_ms'])))
   for key,ii in [('p95',1),('p99',2)]:
    v=(l[ii]+r[ii])/2-q[ii]
    err=max(abs(float(p[key+'_saved' if seq else 'rep_'+key+'_gain'])-v),max(abs(z['tails'][tx][key]-tv[ii])for tx,tv in [('before',l),('run',q),('after',r)]))
    d[key]=v;d['check_'+key]=err
   assert max(d[chk]for chk in ['check_mean','check_p95','check_p99'])<.000012,d
   out.append(d)
 echo.put('bridge-'+group+'.csv',out)
 print(group,'matched',collections.Counter(t['role']for t in out),'max deviation',max(max(t[k]for k in ('check_mean','check_p95','check_p99')) for t in out))
if __name__=='__main__':published(sys.argv[1])
