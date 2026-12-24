"""Per-ticket latency measured on one clock. A tile-frame is not a pixel, building or stall."""
from data31 import *
import re
def stat(dir):
 a=raw(dir)
 assert set(v['quality']for v in a.values())=={'1'}
 meta=json.loads((dir/'run.json').read_text()); cap=meta['options'].get('TILE04_PACE_HZ','free')
 f=read(dir/'tile04_frames.csv');t=read(dir/'stream.csv')
 assert len(f)==len(t)==690 and all(int(v['frame_seq'])==int(v['adv'])==int(x['seq'])==i for i,(v,x)in enumerate(zip(f,t)))
 has=(dir/'o04_frames.csv').is_file()
 k=read(dir/'o04_frames.csv')if has else []
 jobs=read(dir/'o04_jobs.csv')if has else []
 if has:
  assert len(k)==690 and all(v['adv']==q['adv']and int(v['miss'])==int(q['miss'])and int(v['need'])==int(q['need'])for v,q in zip(f,k))
  assert len(set(j['ticket']for j in jobs))==len(jobs)
  assert all(int(v['miss'])==sum(int(v['miss_'+field])for field in 'queued gen ready rejected blocked unplanned other'.split())and not int(v['miss_other'])for v in k)
  assert all(not j['err']and all(float(v)>=0 for key,v in j.items() if key.endswith('_us') and v) for j in jobs)
 v=read(dir/'raw.csv')
 for ix in range(690):
  a[ix-60]['membership']=f[ix]['active_hash']
  assert int(f[ix]['limit'])==112*1024*1024 and int(t[ix]['charged_bytes'])<=int(f[ix]['limit'])
  assert int(t[ix]['disk_read_bytes'])==0
  assert int(f[ix]['period'])==int(v[ix]['period'])
 rr=[]
 for name,fr in {'warm':range(-60,0),**W}.items():
  if name in ('east9','sample504'):continue
  qs=[i+60 for i in fr]; l=qs[0];h=qs[-1]
  def sigma(tbl,key):return sum((float if key.endswith("_us")else int)(tbl[i][key])for i in qs)
  v=dict(run=dir.name,period=a[0]['period'],pace=cap,window=name,n=len(fr),ticket_probe=int(has),thermal=rates(a[i]['heat']for i in fr),mean_step_ms=(float(f[h]['t_ms'])-float(f[l]['t_ms']))/(h-l),
     GPU=mean(both(a,'gpu_ms',fr)),CPU=mean(both(a,'encode_ms',fr)),peak_charged=max(int(t[i]['charged_bytes'])for i in qs),limit=f[0]['limit'],need=sigma(f,'need'),miss=sigma(f,'miss'),miss_frames=sum(int(f[i]['miss'])>0 for i in qs),distinct_fine_sets=len({f[i]['active_hash']for i in qs}))
  for c in ('disk_read_bytes','uploads','upload_charged_bytes','upload_resident_bytes','evicted','evicted_bytes','uploads_left','upload_skipped','upload_failed','stale','stale_gen_us','queue_full','advance_us','upload_us','wait_us','gen_worker_us'):
   if c in t[0]:v[c]=sigma(t,c)
  for c in ['city_vis','city_drawn','fol_need','fol_miss','bldg_on_miss']:v[c]=sigma(f,c)
  if has:
   for field in 'queued gen ready rejected blocked unplanned other'.split():v['miss_'+field]=sigma(k,'miss_'+field)
   v['outstanding_frames']=sum(int(k[i]['miss_queued'])+int(k[i]['miss_gen'])+int(k[i]['miss_ready'])>0 for i in qs)
   v['outstanding']=v['miss_queued']+v['miss_gen']+v['miss_ready']
   v['render_probe_us']=sum(float(k[i]['render_prev_us'])+float(k[i]['self_us'])for i in qs)
   v['worker_probe_us']=sum(float(k[i]['worker_prev_us']) for i in qs)
   tasks=[j for j in jobs if l<=int(j['take_adv'])<=h]
   v['ticket_outcomes']=rates(j['outcome']for j in tasks);v['end_open']=k[h]['open']
   for field in ['queue_us','gen_us','ready_us','total_us','upload_us']:
    v.update(calc([float(j[field]) for j in tasks if j['outcome']=='uploaded'and j[field]],field))
   if name=='full':
    print(dir.name,v['miss'],v['outstanding'],v['stale'],v['end_open'],v['ticket_outcomes'],round(v['queue_us_95'],1))
  rr.append(v)
 return a,rr
if __name__=='__main__':
 results=[];ab=[]
 for hz in ('30','free'):
  for p in [1,0]:
   agg=[]
   for i in range(4):
    x=D/'nora'/f'A-{p}-1-stream-re{hz}_{i}'
    if not (x/'ok').exists():continue
    frame,row=stat(x);results+=row;agg.append(frame)
   if len(agg)<4:continue
   for tag,fr in W.items():
    if tag in ('east9','sample504'):continue
    ids,skip,_=aligned(agg,fr,True,True)
    r=dict(period=p,pace=hz,window=tag,n=len(fr),matched=len(ids),skips=dict(skip))
    for fld in ['encode_ms','gpu_ms']:
     if ids:
      vals=[mean(both(a,fld,ids)) for a in agg];r[fld+'_on_minus_off']=(vals[1]+vals[2]-vals[0]-vals[3])*.5
      r[fld+'_off_change']=vals[3]-vals[0];r[fld+'_on_change']=vals[2]-vals[1]
    ab.append(r)
 if results:save('04-tickets.csv',results)
 if ab:save('04-probe-impact.csv',ab)
