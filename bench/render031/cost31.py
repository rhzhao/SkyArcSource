"""Class counts for actual primary winners and the isolated block/queue diagnostics.
Never convert after-the-fact empties to skipped rays. Comparison columns use identical
pose/aircraft, period, thermal, pending, residency, planar state and keep complete rows too.
"""
from data31 import *
from pathlib import Path
from collections import defaultdict
import re
G={0:'all',1:'32',2:'37',3:'63',4:'59',5:'lake7',6:'river31',7:'window100',8:'glazing108',9:'sea118',10:'tower1',11:'tower2',12:'tower3',13:'tower4',14:'tower5'}
def group(p):
 a=defaultdict(lambda:defaultdict(Counter))
 for x in read(p/'class.csv'):
  f=int(x['frame']);g=int(x['group']);m=x['mode']
  assert g not in a[f]
  a[f][g]=Counter({k:int(v)for k,v in x.items()if k not in ['frame','group','mode']})
 assert list(a.keys())==list(range(-60,630)),p
 return a
def glass():
 sums=[];regs=[];h0=[];framewise=[]
 for period,q in [(1,1),(0,1),(1,2),(0,2)]:
  pref=f'Capture02-{period}-{q}-time-'
  directory=D/'nora'
  paths={};sides=(4,8)
  for mode in ('survey4','audit4','audit8','repeat4','repeat8'):
   if period*q==1 and q==1:
    key='ginit' if mode=='survey4' else 'g'+mode
    path=directory/(pref+key)
   else:
    hits=sorted(directory.glob(pref+'validate*'+mode))
    if not hits:continue
    path=hits[0]
   if(path/'ok').is_file():paths[mode]=path
  if 'survey4' not in paths:continue
  if (period,q)==(1,1):
   for side in sides:paths[f'proof{side}']=directory/(pref+'gproof3'+str(side))
  data={k:group(v) for k,v in paths.items()}
  runs={k:raw(v)for k,v in paths.items()}
  totals=data['survey4']
  for i,t in totals.items():
   s=t[0]
   assert s['invalid']==0 and sum(t[j]['city']for j in list(t) if j>0)==s['city']
   assert s['opaque']==s['narrow'] and s['eligible']==sum(s[k]for k in ('miss','aircraft','building','hill'))
   x=t[1]+t[2]
   frow=dict(q=q,period=period,i=i,**x)
   for size in sides:
    for method in ['audit','repeat','proof']:
     r=method+str(size)
     if r not in data:continue
     v=data[r][i][0]
     assert not any(v[k]for k in ['id_error','d_error','distinct','false_empty','invalid']),(r,i,v)
     if i>=0:
      frow[r+'_diff']=(v['eligible'] if method=='audit' else v['compared'])-x['city']
     for k in ('empty','allmiss','complete','with_target') if method=='audit' else ('proved','compared') if method=='proof' else ('compared',):frow[r+'_'+k]=v[k]
   framewise.append(frow)
  for w,f in {'pre':range(-60,0),**W}.items():
   hdr=dict(q=q,period=period,window=w,frames=len(f))
   for j in [*G,'32+37']:
    groups=(1,2)if j=='32+37' else (j,)
    total=Counter()
    for i in f:
     for g in groups:total.update(totals[i][g])
    keys='eligible city opaque narrow changed accepted relief weight miss aircraft building hill'.split()
    sums.append(dict(**hdr,group=G.get(j,j),**{k:total[k]for k in keys},per_frame_city=total['city']/len(f)))
   for side in sides:
    m='audit'+str(side);chk='proof'+str(side);repeat='repeat'+str(side)
    if m not in data:continue
    ref=sums[-1];labels=[i for i in ['survey4',m,repeat,chk] if i in data]
    idx,rej,miss=aligned([runs[i]for i in labels],f)
    for sub,jj in [('all',f),('matched',idx)]:
     if not jj:continue
     def collect(k):
      t=Counter()
      for i in jj:t.update(data[k][i][0])
      return t
     t=collect(m);z=collect(chk) if chk in data else None;v=collect(repeat) if repeat in data else None
     city=sum(totals[i][g]['city']for g in (1,2)for i in jj)
     u=t['eligible']
     extra={}
     if z is not None:extra.update(proof_target=z['compared'],positive_blocks=z['proved'],predicted_rays=z['proved']*side**2,wrong=z['false_empty'],proof_incomplete=z['invalid'],protected_pct=(100*side**2*z['proved']/z['compared'] if z['compared'] else ''),proof_full=z['complete'])
     if v is not None:extra.update(repeat_checked=v['compared'],repeat_bad=v['id_error']+v['d_error']+v['distinct'])
     regs.append(dict(**hdr,side=side,scope=sub,enforced=','.join(labels),n=len(jj),reject=dict(rej),city0=city,target=u,touched=t['with_target'],whole=t['complete'],first_empty=t['empty'],all_miss=t['allmiss'],post_pct=(100*t['empty']*side**2/u if u else ''),all_miss_pct=(100*t['allmiss']*side**2/u if u else ''),**extra))
 save('02-input.csv',sums);save('02-count.csv',regs);save('02-by-frame.csv',framewise)
 for x in regs:
  if x['window']in ['full','east','east9'] and x['q']==1 and x['period']==1 and x['scope']=='all':print('glass',*[x[k] for k in ['window','side','target','whole','first_empty','post_pct','positive_blocks','protected_pct']])
def timed(paths,kind):
 rawrun=raw(paths)
 if kind=='q':
  tag='q03_timing.csv'; rows=read(paths/tag)
  assert all(x['arm']=='performance' for x in rows)
  for r in rows:
   if r['status']!='ok' or not r['ms']:continue
   i=int(r['frame']); assert r['phase'] not in rawrun[i]
   rawrun[i][r['phase']]=float(r['ms'])
   if r['phase']=='total' and 'enqueue'in rawrun[i] and 'drain'in rawrun[i]:
    rawrun[i]['barrier']=rawrun[i]['total']-rawrun[i]['enqueue']-rawrun[i]['drain']
  label=rows[0]['variant']
 else:
  tag='cost02.csv';rows=read(paths/tag) if (paths/tag).is_file() else []
  for r in rows:
   i=int(r['frame']);assert 'total' not in rawrun[i]
   if r['ms']:rawrun[i]['total']=float(r['ms'])
  label=rows[0]['mode'] if rows else 'mrt'
 return label,rawrun
def timeall(kind):
 z=D/'nora';cols=['total','enqueue','drain','direct','barrier','gpu_ms','encode_ms'];out=[];blocks=defaultdict(list);prove=[]
 for p in sorted(z.glob('Capture02-*-*-time-'+('q*'if kind=='q'else'cert*'))):
  if not(p/'ok').is_file(): continue
  nm=p.name.split('-')[-1]
  if (p/'q03_verify.csv').is_file():
   t=read(p/'q03_verify.csv')
   for v in ('A',"A'",'B','C'):
    rows=[r for r in t if r['variant']==v and int(r['frame'])>=0]
    assert len(rows)==630 and all(int(r['pass'])==1 and r['inject']=='none' for r in rows)
    prove.append(dict(run=p.name,v=v,frames=len(rows),**{k:sum(int(r[k]) for r in rows) for k in 'valid ref_hits written lost dup spurious oob dist_bits dist_tol hitmiss id_tie id_other narrow narrow_id queued overflow overflow_batches valid_facade valid_kovik valid_lake valid_river valid_tower valid_windows valid_glazing valid_sea'.split()}))
   continue
  label,a=timed(p,kind)
  if kind=='q':
   batch=re.match('q(day|[0-3])',nm)[1]
  else:batch=nm.split('_')[0]
  blocks[batch].append((nm,label,a))
  for w,f in W.items():
   x=dict(run=p.name,batch=batch,period=a[0]['period'],q=a[0]['quality'],path=label,window=w,frames=len(f),valid_stamps=sum('total'in a[i]for i in f),heat=rates(a[i]['heat']for i in f),pending=sum(int(a[i]['pending'])for i in f),peak_mib=max(int(a[i]['allocated']) for i in f)/2**20)
   for k in cols:x.update(calc([float(a[i][k])for i in f if k in a[i]],k))
   out.append(x)
 pairs=[];matched=[]
 for group,t in blocks.items():
  arms=Counter(u[1] for u in t)
  if min(arms.values())<2 or len(t)<4: continue
  if kind=='q' and group!='0' and len(t)!=8:continue
  if kind!='q' and group=='certform' and len(t)!=8:continue
  for w,f in W.items():
   j,why,_=aligned([y[2]for y in t],f)
   for label in arms:
    for cat,ids in [('full',f),('matched',j)]:
     if not ids:continue
     slots=[y[2]for y in t if y[1]==label]
     r=dict(group=group,w=w,scope=cat,n=len(ids),total_frames=len(f),reject=dict(why),arm=label,rep=len(slots))
     for metric in cols:
      if not all(metric in a[i]for a in slots for i in ids):continue
      x=[mean(float(a[i][metric]) for a in slots)for i in ids]
      r[metric]=mean(x);r[metric+'_median']=median(x);r[metric+'_AA']=mean(float(slots[-1][i][metric])-float(slots[0][i][metric]) for i in ids)
     matched.append(r)
   if kind=='q'and group!='0' and j:
    for key1,key2 in [('A',"A'"),("A'",'B'),('B','C'),('A','C')]:
     x,y=[[s[2]for s in t if s[1]==k]for k in (key1,key2)]
     for metric in ['total','gpu_ms','encode_ms']:
      if not all(metric in a[i]for a in x+y for i in j):continue
      z1=[mean(float(a[i][metric])for a in x)-mean(float(b[i][metric]) for b in y) for i in j]
      pairs.append(dict(group=group,w=w,arm_a=key1,arm_b=key2,n=len(j),metric=metric,gain=mean(z1),gain_med=median(z1)))
 prefix='03' if kind=='q' else '02'
 save(prefix+'-timing.csv',out);save(prefix+'-matched.csv',matched)
 if pairs:save('03-contrasts.csv',pairs)
 if prove:save('03-verification.csv',prove)
 for r in matched:
  if r['scope']=='matched' and r['w']==('full'if kind=='q'else'east'):
   print(prefix,r['group'],r['arm'],r['n'],*[round(r.get(k,-1),4)for k in ('total','gpu_ms','encode_ms')])
if __name__=='__main__':
 glass();timeall('b');timeall('q')
