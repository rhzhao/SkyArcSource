"""In-process marker request through the macOS application queue and compositor.
The test does not inject input into the operating system or change the replay.
A shown marker is derived from the draw in the same drawable as presentedTime,
not from a physical scan-out/photodiode, hence excludes display response time."""
from data31 import *
import itertools
def summarize(v,s):
 assert s
 x=dict(v,events=len(s),max_drops=max(z['missed'] for z in s),coalesced=sum(z['missed']for z in s),levels=rates(z['thermal']for z in s))
 for k in ['request_to_handler','handler_to_frame','frame_to_gpu','gpu','gpu_to_present','request_to_present','frame_to_present']:
  x.update(calc([z[k] for z in s],k))
 return x
def load(d):
 meta=json.loads((d/'flight31.json').read_text());cfg=meta['spec']
 assert cfg['name']=='A'and cfg['mark']==1 and cfg['exe'].startswith('marker')
 cap=int(cfg['cap']);b=d/'pace';lastid=None;prev=0;count=0;silent=0
 cp=json.loads((b/'pace.json').read_text())
 assert cp['interrupted']==False and not cp['write_errors']
 log=[]; times=defaultdict(list);skips=0
 base=dict(run=d.name,route=cfg['route'],period=cfg['p'],q=cfg['q'],cap=cap,unit='ms',source='synthetic-app-event')
 for z,r in itertools.zip_longest(read(b/'flight.csv'),read(b/'pace.csv')):
  assert z and r
  count+=1
  event=int(r['event_id']);state=int(r['marker']);drops=int(r['missed'])
  if not event:
   assert state==prev and drops==0
   continue
  assert state==(2 if prev==1 else 1)
  prev=state
  if lastid is not None:
   assert event>lastid
   skips+=event-lastid-1
  lastid=event+drops
  trigger=float(r['event_origin_s']);received=float(r['event_delivered_s'])
  sample=float(r['frame_media_s']);before=float(z['gpu_start_s']);after=float(z['gpu_end_s']);present=float(z['present_s'])
  if not present:
   silent+=1
   continue
  assert trigger<=received<=sample+1e-6 and before<after and present>sample, (d.name,count,trigger,received,sample,before,after,present)
  # Keep signed differences, including timestamp quantization and pipeline overlap.
  row=dict(base,serial=count,event_id=event,missed=drops,marker=state,city=int(z['city']),id=z['id'],t=z['t'],thermal=z['thermal'],capped=r['capped'],stamp_s=present)
  stamps=[trigger,received,sample,before,after,present]
  for key,l,h in zip(['request_to_handler','handler_to_frame','frame_to_gpu','gpu','gpu_to_present'],stamps,stamps[1:]):row[key]=(h-l)*1e3
  row.update(request_to_present=(present-trigger)*1000,frame_to_present=(present-sample)*1000)
  log.append(row)
  times['all'].append(row)
  if float(z['t'])>=0:times['city'if z['city']=='1'else'outside'].append(row)
  else:times['lead'].append(row)
 assert count==int((d/'checked').read_text())
 return log,[summarize(dict(base,part=k,all_unshown=silent,other_missing=skips),v) for k,v in times.items()]
if __name__=='__main__':
 rawrows=[];summary=[]
 for ready in sorted((D/'event06').glob('*/checked')):
  log,s=load(ready.parent);rawrows+=log;summary+=s
 if summary:
  save('06-event-marker.csv',summary);save('06-event-source.csv',rawrows)
  for r in summary:
   if r['part']=='all':print(r['run'],r['events'],r['request_to_present_med'],r['request_to_present_95'],r['coalesced'])
