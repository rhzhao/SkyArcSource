"""Desktop/restricted geometry audits, independent full-frame and matched subsets.
A lane is the replay compute lane, NOT a fragment invocation. The proof and replay
compare every target pixel to its own reference in the same frame and never skip."""
from pathlib import Path
import sys,os,itertools
sys.path.insert(0,os.environ['K'])
from cost31 import group,G
from data31 import *
from G02.desktop31 import check
import re
def capture(prefix):
 stats=[];seg=[];lane=[];daily=[];signals=[];counts=[];debug=[];staged=[]
 for p,q in ('11','01','12','02'):
  profile=f'Capture02-{p}-{q}-time-{prefix}'
  runs={};base={};meta={};classes={}
  for i,k in enumerate(['survey4','phase4','auditclass4','auditclass8','audit8','audit4'],1):
   a=D/'nora'/(profile+f'v1_{i}_{k}')
   if not (a/'audited31.json').exists():continue
   check(a,k,*((1536,1081)if q=='1'else(2853,2007)),prefix=='mac')
   meta[k]=json.loads((a/'audited31.json').read_text())
   assert meta[k]['csv']==digest(a/'class.csv')
   runs[k]=raw(a);classes[k]=group(a)
   m=re.search(r'G02 bounds (\d+) bytes (\S+) n=(\d+)',(a/'log').read_text())
   daily.append(dict(root=str(a.relative_to(D)),mode=k,bytes=m[1],ms=float(m[2][:-2]),city_tris=m[3],**{x:meta[k][x]for x in ['app','source','csv']}))
  if not runs:continue
  assert len({v['app']for v in meta.values()})==len({v['source']for v in meta.values()})==1
  b=dict(profile=prefix,period=p,q=q)
  survey=classes['survey4']
  for i in range(-60,630):
   assert survey[i][0]==sum([n for j,n in survey[i].items() if j!=0],Counter())
  for name,ix in W.items():
   for g,mt in G.items():
    s=sum([survey[i][g] for i in ix],Counter());n=s['city'];m=s['opaque']
    assert s['narrow']==m and s['eligible']==sum(s[v]for v in ('building','hill','aircraft','miss'))
    counts.append(dict(b,window=name,material=mt,n=len(ix),calls=n,nearest=n,reruns=m,per_tick=n/len(ix),**s))
   if 'phase4'in classes:
    a=classes['phase4'];v=sum([a[i][0]for i in ix],Counter());n=v['eligible'];nz=v['opaque']
    for i in ix:
     y=a[i][0]; h=sum([t for g,t in a[i].items()if g>0],Counter())
     assert all(h[x]==y[q] for x,q in zip(('eligible','city','opaque','changed','accepted','relief','weight','miss'),('opaque','city','accepted','relief','weight','building','complete','allmiss')))
    lane.append(dict(b,window=name,frames=len(ix),groups=n,groups_with_city=nz,city_rays=v['city'],full=v['changed'],multi_use=v['miss'],mixed_direction=v['aircraft'],mean_active_if_any=v['city']/max(1,nz),mean_uses_if_any=v['accepted']/max(1,nz),mean_use_dir_if_any=v['weight']/max(1,nz),target=v['building'],target_group=v['hill'],target_full=v['with_target'],lake=v['allmiss'],lake_group=v['proved'],hit=v['complete'],hit_groups=v['empty'],single_partial=v['invalid']))
   for k in (4,8):
    z='auditclass'+str(k);ar='audit'+str(k)
    if z not in classes:continue
    mix=[runs[j]for j in ('survey4',z,ar)if j in runs]
    good,bad,miss=aligned(mix,ix)
    for kind,ids in [('all',ix),('matched',good)]:
     if not ids:continue
     agg=sum([classes[z][i][0]for i in ids],Counter())
     x=dict(b,side=k,span=name,sample=kind,n=len(ids),target=agg['eligible'],compare=agg['compared'],first_hit=agg['opaque'],id_flip=agg['changed'],
      selected=agg['accepted'],terrain_checked=agg['relief'],nonzero=agg['weight'],final_empty=agg['miss'],aircraft=agg['aircraft'],city=agg['building'],terrain=agg['hill'],homogeneous=agg['complete'],cert_single=agg['examples'],cert_blocks=agg['proved'],cert_n=agg['city'],cert_pct=100*agg['city']/max(1,agg['eligible']),errors=agg['false_empty'],id_errors=agg['id_error'],dist_errors=agg['d_error'],invalid=agg['invalid'],total_refs=len(mix))
     assert x['compare']==x['target'] and x['errors']==x['id_errors']==x['dist_errors']==x['invalid']==0
     if ar in classes:
      a=sum([classes[ar][i][0]for i in ids],Counter())
      x.update(post_target=a['eligible'],post_same=a['complete'],post_empty=a['empty'],post_allmiss=a['allmiss'],post_blocks=a['with_target'],post_pct=100*k*k*a['empty']/max(1,a['eligible']),post_any_pct=100*k*k*a['allmiss']/max(1,a['eligible']))
     stats.append(x)
  for i in range(630):
   for k in (4,8):
    z='auditclass'+str(k)
    if z not in classes:continue
    v=classes[z][i][0]
    seg.append(dict(b,side=k,i=i,n=v['eligible'],checked=v['compared'],city=v['building'],hill=v['hill'],ac=v['aircraft'],miss=v['miss'],cert=v['city'],single=v['examples']))
  for seq in (1,2,3):
   timings=[];dat=[];labels=[]
   for path in sorted((D/'nora').glob(profile+f'tim{seq}_*')):
    if not (path/'audited31.json').is_file():break
    dat.append(raw(path))
    mode=path.name.split('_')[-1]
    if mode=='mrt':timings.append(None)
    else:
     r=read(path/'cost02.csv')
     assert [int(x['frame'])for x in r]==list(range(-60,630))
     timings.append({int(x['frame']):float(x['ms'])for x in r})
    labels.append(mode)
   if len(dat)!=(6 if seq==1 else 8):continue
   assert labels==labels[::-1]
   for win,ix in W.items():
    good,bad,_=aligned(dat,ix)
    for scope,ids in [('all',ix),('matched',good)]:
     if not ids:continue
     for j,(l,r) in enumerate(zip(labels,dat)):
      vd=[timings[j][i]for i in ids]if timings[j]else[]
      ga=[float(r[i]['gpu_ms'])for i in ids]
      staged.append(dict(b,seq=seq,slot=j,mode=l,window=win,sample=scope,n=len(ids),**calc(ga,'command'),**calc(vd,'kernel')))
 return [stats,seg,lane,daily,counts,staged]
if __name__=='__main__':
 names=['block-check','block-frames','simd','geometry','queries','bench']
 outputs=[[]for k in names]
 for fam in ('mac','restricted'):
  for allrows,new in zip(outputs,capture(fam)):allrows.extend(new)
 for label,data in zip(names,outputs):
  if data:save('02-'+label+'.csv',data)
