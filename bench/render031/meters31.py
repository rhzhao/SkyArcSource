"""Independent, uncorrected fixed loads. Mark invalid clocks; separate scalar overhead from work."""
from data31 import *
def evaluate():
 by=defaultdict(list);per=[];overlaps=[]
 for path in sorted((D/'cal').glob('mode*')):
  mode=int((path/'mode').read_text().strip()[-1]);samples=read(path/'samples.csv');assert(path/'ok').is_file()
  rounds=defaultdict(list)
  for x in samples:
   if int(x['block'])<0:continue
   assert x['order'] in ('ABBA','BAAB')
   x['d']=x['order'][int(x['slot'])]
   x['process']=path.name
   assert float(x['gpu_ms'])>=0.
   by[mode,x['test'],int(x['n'])].append(x)
   rounds[x['block'],x['slot']].append(x)
  assert len(rounds)==16
  for (b,k),rr in rounds.items():
   assert len(rr)==19
   overlaps.append(dict(run=path.name,mode=mode,b=b,slot=k,order=rr[0]['order'],pairs=sum(1 for i,a in enumerate(rr)for v in rr[:i] if min(float(a['gpu_end']),float(v['gpu_end']))>max(float(a['gpu_start']),float(v['gpu_start'])))))
 assert len(by)==38
 for (mode,test,n),g in by.items():
  gpus=[float(x['gpu_ms'])for x in g]
  row=dict(isolated=mode,kernel=test,n=n,heat=rates(y['thermal1'] for y in g),samples=len(g),host_checks=sum(int(y['host_verified'])for y in g),**calc(gpus,'ms'),cpu_submit_us_p50=median(float(x['submit_us'])for x in g),done_ms_p50=median(float(x['submit_to_complete_ms'])for x in g))
  assert len(g)==96
  for key in 'AB':row['med_'+key]=median(float(x['gpu_ms'])for x in g if x['d']==key)
  rx=int(g[0]['reads']);wr=int(g[0]['writes'])
  row.update(read_bytes=rx,write_bytes=wr)
  if row['ms_med']>0 and mode:
   if test in ['contiguous','scattered','texlin','texrand']:row.update(GBs_effective_sum=(rx+wr)/1e6/row['ms_med'],GBs_source=rx/1e6/row['ms_med'])
   if test=='alu':row['GFMA_s']=n*4*int(g[0]['loops'])/1e6/row['ms_med']
   if test.endswith(('Coherent','Spread')):row['M_input_rays_per_s']=n/1000/row['ms_med']
  x0=[]
  for a in sorted({x['process'] for x in g}):
   rows=[x for x in g if x['process']==a]
   x0.append(median(float(x['gpu_ms'])for x in rows))
  row['min_process_p50']=min(x0);row['max_process_p50']=max(x0)
  per.append(row)
 save('01-loads.csv',per);save('01-overlap.csv',overlaps)
 checks=read(D/'jobs/O01/runs/c01/check.csv')
 assert sum(int(x['failures'])for x in checks)==0 and set(x['mode']for x in checks)>={'batched','isolated'}
 save('01-verification.csv',checks)
 print('overlap', Counter((x['mode'],x['pairs']>0)for x in overlaps))
 for x in per:
  if x['isolated']:print(x['kernel'],x['n'],round(x['ms_med'],6),round(x['ms_95'],6),round(x.get('GBs_effective_sum',0),2))
def brackets():
 # Paired isolated samples only. No FPS correction.
 rows=[];disp=defaultdict(dict)
 for path in sorted((D/'cal').glob('iso*')):
  key=path.name[3:-2];side=path.name[-2:]
  if side not in ['hi','lo'] or not (path/'ok').exists():continue
  assert 'ISOLATED=1' in (path/'mode').read_text()
  temp=defaultdict(list)
  for v in read(path/'samples.csv'):
   if int(v['block'])>=0:temp[(v['test'],v['n'])].append(v)
  for (test,n),g in temp.items():
   x=[float(v['gpu_ms']) for v in g]
   row=dict(block=key,side=side,kernel=test,n=n,thermal=rates(v['thermal1']for v in g),samples=len(x),**calc(x,'ms'))
   rows.append(row);disp[key,test,n][side]=row
 changes=[]
 for (key,test,n),pair in disp.items():
  if len(pair)!=2:continue
  a,b=[pair[k] for k in ('lo','hi')];x=a['ms_med'];y=b['ms_med']
  changes.append(dict(block=key,kernel=test,n=n,lo_heat=a['thermal'],hi_heat=b['thermal'],lo_ms=x,hi_ms=y,delta_ms=y-x,delta_pct=100*(y/x-1) if x>0 else ''))
 save('01-brackets.csv',rows);save('01-drift.csv',changes)
if __name__=='__main__':evaluate();brackets()
