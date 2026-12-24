"""Checks all finished audits, splits priming and original hit vs certificate rates."""
from data31 import *
from SS07.audit import inspect
import re
fields='queries certain_lit certain_dark bad_lit bad_dark any_dark uncovered fade'.split()
def summarize(p):
 meta=json.loads((p/'run.json').read_text())
 opts=meta.get('options',meta.get('env')); mode=opts.get('SS07')
 if not opts.get('SS07_AUDIT')or (not p.name.lower().startswith('ss')and 'fail'not in p.name):return [],[]
 text=(p/'log').read_text(); assert 'hardware RT'in text
 rows=read(p/'ss07.csv'); surf=p.parent.name=='survey'
 m=re.search(r'SS07 ready=true mode=([^ ]*) bytes=(\d+) ms=([0-9.]+) casters=(\d+)(?: gpu_upload_ms=([0-9.]+))?',text)
 flag=opts.get('SS07_FAIL')
 if not m:
  assert flag and 'SS07 bypass'in text and all(int(r[k])==0 for r in rows for k in fields)
  return [],[dict(run=p.name,stage=flag,rt=1,entries=len(rows),active=0,bypass=text.count('SS07 bypass'),diff=sum(int(v['n'])for v in read(p/'diff.csv')),peak=max(int(v['peak'])for v in read(p/'diff.csv')))]
 m0,b,build,n,up=m.groups()
 assert m0==mode
 assert all(int(v[k])==0 for v in rows for k in ('bad_lit','bad_dark'))
 assert all(int(v['certain_dark'])<=int(v['any_dark'])<=int(v['queries']) and sum(int(v[k])for k in ['certain_lit','certain_dark','uncovered'])<=int(v['queries'])for v in rows)
 if surf:
  rf=read(p/'raw.csv');assert len(rows)==len(rf)
  for a,r in zip(rows,rf):
   assert int(a['id'])==int(r['id'])and a['arm']==r['arm']and a['slot']==r['slot']
  windows=defaultdict(list)
  for j,r in enumerate(rows):
   windows['priming'if not j else str(r['id']).zfill(2)].append(j)
 else:
  assert [int(x['frame_or_ms']) for x in rows]==list(range(-60,630))
  windows={name:[i+60 for i in r] for name,r in {'priming':[-60],'lead_no_init':range(-59,0),**W}.items()}
  rf=read(p/'raw.csv')
 data=[]
 for key,t in windows.items():
  rec=dict(run=p.name,mode=mode,survey=int(surf),window=key,lib=rf[t[0]]['lib'],quality=rf[t[0]]['quality'],n=len(t),build_ms=float(build),upload_ms=up,bytes=int(b),triangles=int(n))
  for k in fields:rec[k]=sum(int(rows[i][k])for i in t)
  if rec['queries']:
   for k in ['certain_lit','certain_dark','uncovered','any_dark','fade']:rec[k+'_pct']=100*rec[k]/rec['queries']
   rec['proved_pct']=rec['certain_lit_pct']+rec['certain_dark_pct']
  data.append(rec)
 return data,[]
if __name__=='__main__':
 proof=[];fallback=[]
 for where in ['nora','survey']:
  for p in sorted((D/where).iterdir()):
   if not(p/'ok').is_file()or not (p/'ss07.csv').is_file():continue
   rec,fail=summarize(p)
   proof+=rec;fallback+=fail
 if proof:save('07-audit.csv',proof)
 if fallback:save('07-fallback.csv',fallback)
 for x in proof:
  if x['window']in('full','27','13'):print(x['run'],x['window'],x['queries'],round(x.get('proved_pct',0),3),x['bad_lit']+x['bad_dark'])
 print(fallback)
