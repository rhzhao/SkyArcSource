"""Balanced contrasts, process-level distributions and all frame exclusions.
Each 30-sample window is a second of simulated flight, never screen FPS.
Delta sign everywhere here is reference minus candidate (ms)."""
from data31 import *
import re, itertools
from functools import partial
def metrics(rs,f):
 t=[rs[i]for i in f]
 x=[float(x['gpu_ms'])for x in t];cpu=[float(x['encode_ms'])for x in t]
 m=dict(n=len(f),thermal=rates(x['heat']for x in t),memory=max(int(x['allocated'])for x in t)/(1<<20),pending=sum(int(r['pending']) for r in t),mirror=sum(int(r['planar'])for r in t),skips=sum(int(r['skip'])for r in t))
 m.update(calc(x,'gpu'));m.update(calc(cpu,'cpu'))
 if len(f)>=30:
  m['slow30'],m['slow30_i']=max((sum(x[i:i+30])/30,f[i])for i in range(len(f)-29))
 return m
def card(b,save_frame=False):
 n=b['name']; order=b['order']; specs=b['specs'];m=len(order);assert order in ('ABBA','BAAB')
 paths=[D/'nora'/k.replace(':','-') for k in specs]
 dirs=[json.loads((p/'run.json').read_text())for p in paths]
 assert all(r['spec']==s and r['aircraft']=='Arc07'and r['exe_name']==b['exe']for r,s in zip(dirs,specs))
 assert all(len(set(r[k]for r in dirs))==1 for k in ('exe','route'))
 assert all(not (set(v['options']) & {'DIAG_SETTLE','DIAG_PREGRADE','SKYARC_STAGE_TIMES','SS07_AUDIT','G02_MODE','SKYARC_STREAM211'})for v in dirs)
 for d in dirs:
  d['options'].pop('SKYARC_GEO05_OUT',None)
  if 'SKYARC_DEPTH05_OUT'in d['options']:del d['options']['SKYARC_DEPTH05_OUT']
  if 'SKYARC_OCC05_OUT'in d['options']:del d['options']['SKYARC_OCC05_OUT']
 assert all(all(dirs[i]['libs']==dirs[j]['libs']and dirs[i]['options']==dirs[j]['options']and dirs[i]['sea']==dirs[j]['sea']for j in range(m)if order[i]==order[j])for i in range(m))
 src=[raw(p)for p in paths];q=src[0][0]['quality'];p=src[0][0]['period']
 roles={c:[i for i,v in enumerate(order)if v==c]for c in 'AB'}
 if b['exe']=='repro':
  # Original trace metadata omitted the export. Recover only from the logged
  # RT detail levels and the fixed mobile_profile assertion in that executable.
  assert all('target 5800000' in (x/'log').read_text() and 'hardware RT • 5038538 triangles' in (x/'log').read_text()for x in paths)
 elif 'MAC_FULL'in dirs[0]['options']:
  assert all(t['options'].get('MAC_FULL')=='1' and 'SKYARC_MOBILE_BUDGET'not in t['options'] for t in dirs)
  assert all('8772752 triangles' in (x/'log').read_text() and 'MAC217 mobile_budget=false' in (x/'log').read_text()for x in paths)
 else:assert all(t['options'].get('SKYARC_MOBILE_BUDGET')=='1'for t in dirs)
 same=all((z['libs'],z['options'],z['sea'])==(dirs[0]['libs'],dirs[0]['options'],dirs[0]['sea'])for z in dirs)
 test=b.get('setup',('A/A'if same else b['x']+'→'+b['y']))
 if same:
  assert n.find('cross')<0
 if b['exe'].startswith('fx') or dirs[0]['options'].get('DIAG_SPATIAL')=='1':
  assert q=='1'and all('Mac spatial active=true'in (v/'log').read_text()for v in paths)
 meta=dict(budget=('desktop'if dirs[0]['options'].get('MAC_FULL')else 'm5-restricted'),block=n+order,order=order,setup=test,exe=b['exe'],p=p,q=q,lib=src[0][0]['lib'],spatial=int(dirs[0]['options'].get('DIAG_SPATIAL','0')),null=int(same),meter=int(b['meter']))
 if meta['meter']:
  assert all((D/'cal'/('iso'+n+order+x)/'ok').exists()for x in ('lo','hi'))
 def contrast(arr):return mean(arr[j] for j in roles['A'])-mean(arr[j] for j in roles['B'])
 def gap(i,k='gpu_ms'):return contrast([float(a[i][k])for a in src])
 def asdict(c):return {k:c[k]for k in ('heat','pending','mirror','resident_not_recorded','resident_mismatch')}
 full=[];pair=[];miss=[]
 for win,fr in [('preroll',range(-60,0)),*list(W.items())]:
  if win in ('east9','sample504'):continue
  z=[metrics(a,fr)for a in src]
  for j,mm in enumerate(z):full.append(dict(meta,run=paths[j].name,slot=j+1,role=order[j],window=win,**mm))
  v,causes,why=aligned(src,fr,True,True)
  relaxed,_,_=aligned(src,fr,False,True)
  if win in ['full','preroll']:
   for i,s in why:miss.append(dict(meta,frame=i,excluded=s))
  heat=[i for i in fr if len(set(a[i]['heat']for a in src))==1]
  shell=dict(meta,window=win,n=len(fr),heat_equal=len(heat),matched=len(v),allow_mirror=len(relaxed),**asdict(causes))
  for k in ['gpu_mean','gpu_med','gpu_95','gpu_99','gpu_max','cpu_mean','cpu_95','cpu_99','memory','slow30']:
   if k not in z[0]:continue
   shell[k]=contrast([mm[k] for mm in z])
   for r in 'AB':shell[r+'_'+k]=mean(z[j][k]for j in roles[r])
  for key,idx in [('all',fr),('thermal',heat),('resident',relaxed),('strict',v)]:
   if not len(idx):continue
   shell[key+'_ms']=mean(gap(i)for i in idx)
   shell[key+'_med_ms']=median(gap(i)for i in idx)
   shell[key+'_cpu']=mean(gap(i,'encode_ms') for i in idx)
   for role,ix in roles.items():
    a,h=ix
    shell[key+'_'+role+'_drift']=mean(float(src[h][i]['gpu_ms'])-float(src[a][i]['gpu_ms'])for i in idx)
  pair.append(shell)
 return full,pair,miss
def summary(pair):
 out=[];buckets=defaultdict(list)
 for a in pair:
  if a['exe'] in ('sight2','fx1','repro','skyLight3','geo1')and (a['setup']=='A/A'or a['setup']=='A→B'):
   name='A→B'
  else:name=a['setup'].replace('_null','')
  buckets[(name,a['budget'],a['exe'],a['p'],a['q'],a['spatial'],a['window'])].append(a)
 for key,rows in buckets.items():
  x=dict(zip(['contrast','budget','exe','p','q','spatial','window'],key))
  for what in ['gpu_mean','gpu_95','gpu_99','slow30','cpu_mean','gpu_med','thermal_ms','resident_ms','strict_ms']:
   def arm(s,null):
    return [a[what]for a in rows if a['order']==s and a['null']==null and what in a and (what not in ('resident_ms','strict_ms','thermal_ms') or a[{'resident_ms':'allow_mirror','strict_ms':'matched','thermal_ms':'heat_equal'}[what]]>0)]
   ab=arm('ABBA',0);ba=arm('BAAB',0);aa=arm('ABBA',1);bb=arm('BAAB',1)
   if not(ab+ba+aa+bb):continue
   info=dict(x,metric=what,n_abba=len(ab),n_baab=len(ba),n_null_abba=len(aa),n_null_baab=len(bb),abba=mean(ab)if ab else None,baab=mean(ba)if ba else None,null_abs_max=max(map(abs,aa+bb),default=None))
   if ab and ba:info['balanced']=(mean(ab)+mean(ba))/2
   if aa and bb:info['null_balanced']=(mean(aa)+mean(bb))/2
   # Strict descriptive screen only. Counts and all effects can be inspected separately.
   info['all_blocks_beat_controls']=int(min(map(len,(ab,ba,aa,bb)))>=1 and min(ab+ba)>max(map(abs,aa+bb)))
   out.append(info)
 return out
if __name__=='__main__':
 full=[];pairs=[];excl=[];skips=[]
 for f in sorted((D/'blocks').glob('*.json')):
  b=json.loads(f.read_text())
  if len(b['order'])!=4:continue
  if any(not(D/'nora'/s.replace(':','-')/'ok').is_file()for s in b['specs'])or(b['meter']and not(D/'cal'/('iso'+f.stem+'hi')/'ok').is_file()):
   skips.append(f.stem);continue
  s1,s2,s3=card(b)
  full+=s1;pairs+=s2;excl+=s3
 for out,rr in [('process',full),('blocks',pairs),('rejects',excl),('balanced',summary(pairs))]:
  if rr:save('flight-'+out+'.csv',rr)
 print(len(pairs)//11,'groups; incomplete',skips)
 for a in summary(pairs):
  if a['window']=='full'and a['metric']=='gpu_mean':print(a['contrast'],a['exe'],a['p'],a['q'],[round(a.get(k) or 0,4)for k in ('abba','baab','balanced','null_abs_max')])
