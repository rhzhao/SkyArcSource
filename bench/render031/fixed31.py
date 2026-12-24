"""Fixed view comparisons. Measured frames only. Each repetition reduces to
two equally weighted slots per arm, with ABBA/BAAB weighted equally per process.
Stage timings overlap with other encoders and are never added."""
from data31 import *
def load(path):
 meta=json.loads((path/'run.json').read_text())
 assert meta['env']['SKYARC_MOBILE_BUDGET']=='1' and 'hardware RT' in (path/'log').read_text()
 x,y,q,mode,_,tag=meta['spec'].split(':')
 assert mode in ['time','stages']
 raw=read(path/'raw.csv');p={int(a['serial']):a for a in raw}
 assert list(p)==list(range(1,len(raw)+1))
 if mode=='stages':
  stage=read(path/'stages.csv')
  for s in stage:
   r=p[int(s['repeat'])]
   assert int(s['id'])==int(r['id'])
   for c,k in [('v_ms','V'),('f_ms','F')]:
    name=s['stage']+' '+k
    assert name not in r
    r[name]=s[c]
  assert all('Survey and flight F' in r for r in raw)
 assert all(int(v['frame'])>=3 for v in raw)
 arms=defaultdict(list)
 for r in raw:
  k=tuple(r[key]for key in 'id ms quality lib weather vis rep'.split())
  arms[k].append(r)
 aggregate=defaultdict(list); slots=[];reps=[]
 for key,t in arms.items():
  assert len(t)==(16 if mode=='stages' else 32)
  order=''.join(t[i]['arm'] for i in range(0,len(t),len(t)//4))
  assert order==['ABBA','BAAB'][int(key[-1])%2]
  g=dict(run=path.name,exe=meta['exe'],mode=mode,tag=tag,id=key[0],ms=int(key[1]),quality=q,lib=key[3],weather=key[4],vis=key[5],lhs=x,rhs=y,spatial=int(meta['env'].get('DIAG_SPATIAL','0')))
  z=dict(g,rep=int(key[-1]),order=order,heat=rates(a['heat'] for a in t),pending=sum(a['pending']!='false' for a in t))
  z['usable']=int(len(z['heat'])==1 and not z['pending'])
  sl=[]
  for a in range(4):
   chunk=[v for v in t if int(v['slot'])==a];assert len(chunk)==len(t)//4
   assert set(v['arm']for v in chunk)=={order[a]}
   o=dict(g,rep=z['rep'],order=order,slot=a,letter=order[a],treatment={'A':x,'B':y}[order[a]],heat=rates(b['heat']for b in chunk),n=len(chunk),peak_mib=max(float(b['allocated'])for b in chunk)/2**20,pending=sum(b['pending']!='false'for b in chunk))
   for k,n in [('gpu_ms','gpu'),('encode_ms','cpu'),('Survey and flight V','v'),('Survey and flight F','f'),('Planar reflection V','mv'),('Planar reflection F','mf'),('Articulated aircraft sunlight F','sunair'),('Cloud volume F','cloud')]:
    o.update(calc([float(b[k])for b in chunk if k in b],n))
   sl.append(o);slots.append(o)
  for metric in ('gpu_mean','gpu_med','gpu_95','gpu_99','cpu_mean','cpu_95','cpu_99','peak_mib','v_mean','f_mean','mv_mean','mf_mean','sunair_mean','cloud_mean'):
   if not all(metric in o for o in sl):continue
   for a,arm in [('lhs','A'),('rhs','B')]:
    v=[o[metric]for o in sl if o['letter']==arm];z[a+'_'+metric]=mean(v);z[a+'_drift_'+metric]=v[1]-v[0]
   z['delta_'+metric]=z['lhs_'+metric]-z['rhs_'+metric]
  aggregate[key[:-1]].append(z)
  reps.append(z)
 results=[]
 for key,rs in aggregate.items():
  g={k:v for k,v in rs[0].items() if k in 'run exe mode tag id ms quality lib weather vis lhs rhs spatial'.split()}
  ok=[r for r in rs if r['usable']]
  hist=rates(str(r['heat'])for r in ok)
  same=len(hist)==1
  ordr={n:[r for r in ok if r['order']==n]for n in ('ABBA','BAAB')}
  g.update(n_rep=len(rs),n_matched=len(ok),same_heat=int(same),heats=hist,orders=rates(r['order']for r in ok))
  for k in rs[0]:
   if k.startswith(('lhs_','rhs_','delta_'))and 'drift_' not in k and all(k in r for r in rs):
    g['raw_'+k]=mean(r[k]for r in rs)
    if ok and same and (all(ordr.values())or mode=='stages'):
     g[k]=mean(mean(r[k]for r in row)for row in ordr.values()if row)
  results.append(g)
 return results,reps,slots
if __name__=='__main__':
 groups=[];reps=[];slots=[]
 for path in sorted((D/'survey').iterdir()):
  if not(path/'ok').is_file() or not ('-time-' in path.name or '-stages-' in path.name):continue
  a,b,c=load(path);groups+=a;reps+=b;slots+=c
 for file,v in [('summary',groups),('reps',reps),('slots',slots)]:save('fixed-'+file+'.csv',v)
 print(len(groups),'station contrasts',len(reps),'groups',len(slots),'slots')
 for a in groups:
  if a['id']=='27':
   print(a['run'],a['n_matched'],*[round(a[k],4) if k in a else '-' for k in ['lhs_gpu_mean','rhs_gpu_mean','delta_gpu_mean','delta_v_mean','delta_f_mean']])
