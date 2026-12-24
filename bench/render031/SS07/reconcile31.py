"""Checked, per-frame counts for a visible integer auxiliary target.
Includes both positive and negative material views; explicitly checks measured draws
so a missing pass or an AA fallback is not reported as zero-error certificates."""
from pathlib import Path
import os,sys,re,ast
sys.path.insert(0,os.environ['K'])
from data31 import *
from SS07.audit import inspect
from ss31 import fields
def evidence(path,visible):
 d=path;rows=read(d/'ss07.csv');t=read(d/'raw.csv')
 meta=json.loads((d/'run.json').read_text());opts=meta.get('options',meta.get('env'))
 logs=(path/'log').read_text()
 assert 'SS07 bypass'not in logs and 'SS07 ready=true mode=1'in logs
 assert len(rows)==len(t)>0 and (d/'ok').is_file()
 m=re.search(r'SS07 ready=true mode=1 bytes=(\d+) ms=([0-9.]+) casters=(\d+) gpu_upload_ms=([0-9.]+)',logs);assert m
 nf='nora'==d.parent.name;desktop=(opts.get('MAC_FULL')=='1')
 assert ('8772752 triangles' if desktop else '5038538 triangles') in logs
 assert visible==(opts.get('SS07_WINNERS')=='1')
 assert opts['SS07']=='1' and opts['SS07_AUDIT']=='1'
 if visible:
  rep=[int(x)for x in re.findall(r'V31 issued (\d+)',logs)]
  vals=[ast.literal_eval(v)for v in re.findall(r'V31 pass 0 (\[.*?\])',logs)]
  neg=[ast.literal_eval(v)for v in re.findall(r'V31 pass 1 (\[.*?\])',logs)]
  assert len(vals)==len(neg)==len(rows)
  assert len(rep)==len(rows)and all(n in (1,2)for n in rep)
  assert all(sum(v)==0 for v in neg)
 group=defaultdict(list);positive=0;zero=0
 for i,(r,s) in enumerate(zip(t,rows)):
  assert int(r['id'])==int(s['id'])
  if nf:
   assert int(s['frame_or_ms'])==int(r['frame'])==i-60
   if visible:assert rep[i]==1+int(r['planar'])
  else:assert (r['slot'],r['arm'],r['rep'])==(s['slot'],s['arm'],s['rep'])
  n,l,h,e,b,oc,u,tail=[int(s[x])for x in fields]
  if e+b:
   (D/'NO_SUN_SKIP').touch();raise ValueError(f'{path}:{i} inconsistent')
  assert h<=oc<=n and l+oc<=n and l+h+u<=n
  if visible:
   assert [n,l,h,e,b,oc,u,tail]==vals[i]
   assert n<= (1536*1081 if r['quality']=='1'else 2853*2007)
  if not nf and int(r['id'])>28:assert n==0
  if n:positive+=1
  else:zero+=1
  if nf:
   for name,ix in W.items():
    if i-60 in ix:group[name].append(i)
  else:group[r['id'].zfill(2)].append(i)
 if nf:assert len(t)==690 and positive>620
 else:
  assert set(group)==set(str(i).zfill(2)for i in range(1,57))and positive>40
  for k in ('06','07','13','20','21','27'):
   assert all(int(rows[j]['queries'])>0 for j in group[k])
 assert sum(int(r['certain_dark'])for r in rows)>0 and sum(int(r['certain_lit'])for r in rows)>0
 info=dict(source=d.name,scope='winner' if visible else 'calls',desktop=int(desktop),spatial=int(opts.get('DIAG_SPATIAL','0')),quality=t[0]['quality'],frames=len(t),nonempty=positive,negative=zero,bytes=int(m[1]),casters=int(m[3]),build_ms=m[2],upload_ms=m[4],sha=digest(d/'ss07.csv'))
 out=[]
 for name,ix in group.items():
  rec=dict(info,window=name,n=len(ix),lib=t[ix[0]]['lib'])
  for k in fields:rec[k]=sum(int(rows[i][k])for i in ix)
  if rec['queries']:rec['proved_pct']=100*(rec['certain_lit']+rec['certain_dark'])/rec['queries']
  out.append(rec)
 print(path.name,positive,zero,'winners'if visible else'calls',flush=True)
 return info,out
if __name__=='__main__':
 if len(sys.argv)>1:evidence(Path(sys.argv[1]),True)
 else:
  a=[]
  for p in sorted(list((D/'nora').glob('*/ss07.csv'))+list((D/'survey').glob('*/ss07.csv'))):
   d=p.parent
   if not (d/'ok').is_file()or not d.name.startswith(('Vs2audit-','VisAAaudit-','Ss2audit-')):continue
   if not d.name.endswith(('valid','dsobs1','mrtobs1','mrtobs2')):continue
   _,out=evidence(d,d.name.startswith('V'));a+=out
  if a:save('07-evidence31.csv',a)
