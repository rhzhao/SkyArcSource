"""Independent Mac-only cadence measurements for a locked display. All rates
refer to GPU command buffers. Never infer a display or event time from them.
Use only whole-machine SMC smoothed energy deltas bounded by observed counter changes.
"""
from data31 import *
import itertools,bisect,re
from display31 import slowest
def psamples(file,lo,hi):
 seen=read(file); rr=[r for r in seen if lo<=float(r['begin_s']) and float(r['end_s'])<hi]
 changepoints=[y for x,y in zip(rr,rr[1:])if y['SystemLoadAccumulatorCount']!=x['SystemLoadAccumulatorCount']]
 out={'p_samples':len(rr),'p_changes':len(changepoints)}
 if len(changepoints)<4:return out
 a,b=changepoints[0],changepoints[-1]
 delta=lambda k:int(b[k])-int(a[k])
 n=delta('SystemLoadAccumulatorCount');dur=float(b['end_s'])-float(a['end_s']);e=delta('AccumulatedSystemLoad')
 mixed=len({(r['ac'],r['charging'],r.get('locked'))for r in rr})!=1
 ok=all(int(y['SystemLoadAccumulatorCount'])>int(x['SystemLoadAccumulatorCount'])and int(y['AccumulatedSystemLoad'])>int(x['AccumulatedSystemLoad'])for x,y in zip(changepoints,changepoints[1:]))and delta('PowerTelemetryErrorCount')==0 and not mixed
 out.update(power_stable=int(ok),ac=a['ac'],charging=a['charging'],locked=a.get('locked'),ticks=n,tick_span_s=dur)
 if ok:out['mac_w_mean']=e/(n*1000.)
 else:out['mac_w_mean']=None
 return out
def rates31(meta,seq):
 # Multiple disjoint segments are aggregated by elapsed time, never joined clock values.
 seq=[s for s in seq if len(s)>1]
 if not seq:return {}
 fields='gap_ms encode_ms gpu_ms latency_to_complete_ms throttle_gap_ms previous_gpu_gap_ms queue_wait_ms'.split()
 allrows=[a for s in seq for a in s];q=[v for s in seq for v in s[1:]]
 out=dict(meta,sections=len(seq),frames=len(allrows),duration_s=sum(s[-1]['done']-s[0]['done']for s in seq),heat=rates(r['thermal']for r in allrows),streaming_n=sum(int(r['streaming'])for r in allrows),submitted_after_drop=sum(int(r['rejected'])for r in allrows),uploaded=sum(int(r['bytes'])for r in allrows),uploads=sum(int(r['uploads'])for r in allrows),peak_footprint_mib=max(int(r['peak_footprint'])for r in allrows)/2**20,peak_alloc_mib=max(int(r['allocated_bytes'])for r in allrows)/2**20)
 out['completions_s']=len(q)/out['duration_s']
 spans=[]
 for s in seq:
  rate,t=slowest([r['done']for r in s])
  if t is not None:
   r=next(x for x in s if x['done']==t)
   spans.append((rate,r['id'],float(r['t']),r['lap'],t))
 if spans:
  a,l,t,lap,_=min(spans)
  out.update(min_completions_1s=a,min_leg=l,min_leg_t=t,min_lap=lap)
 # gap entering a short segment is included, even if the preceding frame was pre-roll
 for k in fields:out.update(calc([float(r[k])for r in allrows if r[k]!=''],k))
 return out
def sections(rows):
 # No state or hidden warmup reset between legs 1 to 5; separate other cuts.
 for (lap,per,cut),items in itertools.groupby(rows,lambda r:(r['lap'],r['period'],max(5,1+(int(r['id'])-1)%14))):
  yield lap,per,cut,list(items)
def run(path):
 meta=json.loads((path/'run.json').read_text());f=read(path/'off.csv')
 assert meta['display'] is False and path.joinpath('ok').is_file()
 assert int(json.loads((path/'ok').read_text())['frames'])==len(f)
 desc=dict(run=path.name,cap=meta['cap'],duration=meta['sec'],exe=meta['exe'],unit='GPU completions, not display',display=0)
 last=None;transition=[];cuts=[];summary=[];periods=defaultdict(list);buckets=defaultdict(list)
 for j,r in enumerate(f):
  i=(int(r['id'])-1)%14+1; city=r['city']=='1'; cap=int(r['cap'])
  assert i in range(1,15)and cap==meta['cap']and int(r['serial'])==j+1
  assert int(r['period'])==(int(r['id'])-1)//14
  assert city==(i in [2,3,4,5,6,7,12,13])
  assert abs(float(r['target_ms'])-1000/(60 if city or cap==0 else cap))<0.00001
  r['done']=float(r['gpu_end_s']);stat=float(r['gpu_start_s']);begin=float(r['media_s']);offer=float(r['submitted_s'])
  assert stat<r['done'] and (not last or r['done']>=last['done'])
  r['gap_ms']=1000*(r['done']-last['done'])if last else ''
  r['throttle_gap_ms']=1000*(begin-float(last['media_s']))if last else ''
  r['previous_gpu_gap_ms']=max(0,1000*(stat-last['done']))if last else''
  r['queue_wait_ms']=max(0,1000*(stat-offer));r['latency_to_complete_ms']=1000*(r['done']-begin)
  r['leg']=float(r['t'])
  if last and city and last['city']=='0':
   transition.append(dict(desc,period=r['period'],lap=r['lap'],id=r['id'],prev=last['id'],leg_s=r['leg'],thermal=r['thermal'],cap_prev=last['target_ms'],target=r['target_ms'],request_ms=r['throttle_gap_ms'],completion_gap_ms=r['gap_ms'],rejected=r['rejected']))
  last=r
 summary.append(rates31(dict(desc,section='all',period='all',part='inc lead'),[f])|psamples(path/'power.csv',float(f[0]['media_s']),f[-1]['done']))
 for lap,p,k,seg in sections(f):
  formal=[r for r in seg if r['leg']>=0]
  if not formal:continue
  ref=float(formal[0]['elapsed_s'])-formal[0]['leg']
  grouped=defaultdict(list)
  for a in formal:
   t=float(a['elapsed_s'])-ref;a['cut']=t;grouped[a['id']].append(a)
  for id,g in grouped.items():
   if len(g)<2:continue
   if g[0]['city']=='1':periods[p].append(g)
   category='city'if g[0]['city']=='1'else('transonic'if int(id)%14==0 else 'other')
   buckets[p,category].append(g)
   cuts.append(rates31(dict(desc,lap=lap,period=p,id=id,group=k,part='leg',category=category),[g]))
  for tag,lo,hi in [('lead',-99,0),('entry',0,.2),('upto500ms',.2,.5),('steady',.5,999),('full',0,999)]:
   a=[r for r in seg if lo<=r.get('cut',r['leg'])<hi]
   if len(a)>1:cuts.append(rates31(dict(desc,lap=lap,period=p,id=seg[0]['id'],group=k,part=tag,category='all'),[a]))
 for (p,category),arr in buckets.items():
  summary.append(rates31(dict(desc,period=p,section=category,part='formal'),arr))
 return summary,cuts,transition
if __name__=='__main__':
 values=([],[],[])
 for d in sorted((D/'pacing').glob('*/ok')):
  for a,b in zip(values,run(d.parent)):a.extend(b)
 for name,rs in zip(('power','segments','city'),values):
  if rs:save('06-offscreen-'+name+'.csv',rs)
 for a in values[0]:
  if a['section']=='all': print(a['run'],a['frames'],a['completions_s'],a.get('mac_w_mean'),a.get('submitted_after_drop'),a.get('heat'))
