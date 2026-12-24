"""Whole-draw and triangle bounds. Legacy omissions stay visible. No unchecked probe
is interpreted as an invisible draw. Only table readings, not full frame effects."""
from data31 import *
import re
def win():return {'lead':range(-60,0),**W}
def table(p,key):
 files=list(p.glob(key+'-*.csv'));assert len(files)==1,files
 return read(files[0])
def counts(row,items):
 return {k:int(row[k])for k in items.split()}
def tally(p):
 result=[]
 m=raw(p)
 if (p/'independent-check.json').is_file():
  c=json.loads((p/'independent-check.json').read_text())
  check=c.get('verdict','n/a')
 else: check='no witness'
 kind='depth' if any(p.glob('depth05-frames-*.csv')) else 'occ'
 fs=table(p,kind+'05-frames')
 g={int(x['frame'])-60:x for x in fs if x.get('measured','1')=='1'}
 assert list(g)==list(range(-60,630)),p.name
 v=defaultdict(list)
 if kind=='depth':
  for x in table(p,'depth05-batches'):
   if int(x['frame'])>=0:v[int(x['frame'])-60].append(x)
 else:
  for x in table(p,'occ05-probes'):
   v[int(x['frame'])-60].append(x)
 for key,t in win().items():
  a=[g[i]for i in t];items=[x for i in t for x in v[i]]
  row=dict(run=p.name,method=kind,validation=check,q=m[0]['quality'],period=m[0]['period'],n=len(t),window=key)
  total=lambda k:sum(int(x[k])for x in a)
  if kind=='depth':
   row.update({k:total(k)for k in 'entries tris near offscreen unknown tested cand tris_cand runs_orig runs_cand_whole draws_remerge probes misjudged hidden_probed tris_hidden_probed unverified check_bad check_drift poisoned'.split()})
   row['zero_positive_frames']=sum(int(z['hidden_probed'])==int(z['entries']) for z in a)
   if 'witness_samples' in a[0]:
    row['positive_witness_min']=min(int(z['witness_samples'])for z in a)
    row['witness_args_bad']=total('args_bad')
   row['whole_pct']=100*row['runs_cand_whole']/row['runs_orig']
   row['remerged_extra_draws']=row['draws_remerge']-row['runs_orig']
   row['missing']=sum(abs(int(g[i]['cand'])-len(v[i]))for i in t)
   row['nonzero']=sum(int(r['probe_samples'] or 0)>0 for r in items)
   for field in 'gpu_pre_v_ms gpu_pre_f_ms gpu_pyramid_ms gpu_cull_ms gpu_check_ms cpu_pre_us cpu_post_us stall_us'.split():
    vals=[float(x[field]) for x in a if x[field]]
    if vals:row[field]=median(vals)
  else:
   row.update(entries=total('tiles_orig'),tris=total('tris_orig'),cand=total('cand_frustum'),tris_cand=total('tris_frustum'),runs_orig=total('draws_orig'),probes=total('probes'),terrain=total('cand_terrain'),terrain_tris=total('tris_terrain'),poisoned=total('poisoned'))
   row['missing']=sum(abs(int(g[i]['probes'])-len(v[i]))for i in t)
   row['nonzero']=sum(int(z['samples'])>0 for z in items if z['reason'].startswith('plane'))
   row['positive_terrain']=sum(int(z['samples'])>0 for z in items if not z['reason'].startswith('plane'))
   row['cpu_cull_us']=median(float(x['cull_us'])for x in a)
  row['entries_pct']=100*row['cand']/row['entries']
  row['tri_pct']=100*row['tris_cand']/row['tris']
  result.append(row)
 return result
if __name__=='__main__':
 results=[]
 for f in sorted((D/'nora').glob('*/*05-frames-*.csv')):
  p=f.parent
  if (p/'ok').exists() and any(tag in p.name for tag in ('positive','occobs','d05obs','proofZ','proofF')):
   results+=tally(p)
 save('05-candidates.csv',results)
 for r in results:
  if r['window']=='full' or (r['window'] in ('dome','port') and r['period']=='1'and r['q']=='1'):
   print(r['run'],r['window'],r['validation'],r['missing'],r['nonzero'],r['cand'],r.get('runs_cand_whole','-'),round(r['tri_pct'],3),r.get('remerged_extra_draws','-'))
