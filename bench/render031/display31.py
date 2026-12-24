"""Real presentation times only. A silent or interrupted display cannot enter this table."""
from data31 import *
import bisect,itertools
X=D/'display'
def power(tags,start,end):
 p=X/(tags+'-power.csv')
 if not p.is_file():return {}
 s=[x for x in read(p)if float(x['begin_s'])>=start and float(x['end_s'])<end]
 # macOS counters refresh out of phase with the one-second poll. Discard first
 # and final reports; only attribute between two observed transitions.
 changes=[v for u,v in zip(s,s[1:])if v['SystemLoadAccumulatorCount']!=u['SystemLoadAccumulatorCount']]
 if len(changes)<3:return dict(power_status='short')
 a,b=changes[0],changes[-1]
 dx=lambda k:int(b[k])-int(a[k])
 cnt=dx('SystemLoadAccumulatorCount')
 ok=cnt>0 and dx('AccumulatedSystemLoad')>0 and dx('PowerTelemetryErrorCount')==0 and len(set((x['ac'],x['charging']) for x in s))==1
 return dict(power_status='mac-total'if ok else'counter-invalid',sample_interval=float(b['end_s'])-float(a['end_s']),load_count=cnt,mac_w=dx('AccumulatedSystemLoad')/(1000*cnt)if ok else'',mac_ac=a['ac'],mac_charging=a['charging'])
def slowest(ts):
 # Count actual presentations in all complete (t_i, t_i+1s] with t_i a presentation.
 # The number can decrease only at a presentation. Do not cross a broken section.
 # flight.csv stores eight fractional digits. Convert to integer ticks first to
 # keep a frame exactly on the right edge and avoid binary second boundaries.
 hz=100000000
 ticks=[round(x*hz) for x in ts]
 if not ticks:return None,None
 assert all(x<y for x,y in zip(ticks,ticks[1:]))
 cand=[(bisect.bisect_right(ticks,t+hz)-i-1,ts[i])for i,t in enumerate(ticks)if ticks[-1]-t>=hz]
 return min(cand)if cand else (None,None)
def metric(d,rows,win,continuous=True):
 if not rows:return {}
 ts=[r['present']for r in rows];dt=[r['gap']for r in rows if r['gap']>0]
 a,b=ts[0],ts[-1]
 result=dict(d,window=win,n=len(ts),gap_n=len(dt),start_t=rows[0]['time'],end_t=rows[-1]['time'],heat=rates(r['thermal']for r in rows),idle_power=sum(int(r['low_power'])for r in rows),n_streaming=sum(int(r['streaming'])for r in rows),n_capped=sum(int(r['capped'])for r in rows),target_ms=rates(r['target_ms'] for r in rows),footprint_mib=max(int(r['footprint_bytes'])for r in rows)/(1<<20),peak_mib=max(int(r['footprint_peak_bytes'])for r in rows)/(1<<20))
 if continuous and b>a:
  slow,t=slowest(ts)
  result.update(seconds=b-a,fps=(len(ts)-1)/(b-a),slowest_fps=slow,slowest_t=next(r['time']for r in rows if r['present']==t)if t else None)
  if slow and win=='full':result.update(power(d['run'],a,b))
 for k,field in [('gap_ms',None),('gpu_ms','gpu_ms'),('latency_proxy','input_proxy_ms'),('event_ms','input_event_ms'),('idle_gpu_ms','idle_ms'),('cpu_ms','cpu_ms'),('draw_wait','drawable_ms'),('encode_ms','encode_ms')]:
  result.update(calc(dt if not field else [float(r[field])for r in rows if r[field]!=''],k))
 return result
def trial(ready,windows,parts,runs,transitions):
 root=ready.parent
 pp=root/'pace';tf=read(pp/'flight.csv');tt=read(pp/'pace.csv')
 assert len(tf)==len(tt)==int(ready.read_text())
 meta=json.loads((pp/'pace.json').read_text())
 assert meta['write_errors']==0
 nora='nora'in meta['args']
 prev=None;allrows=[];lastcap=None
 for j,(a,b)in enumerate(zip(tf,tt)):
  assert a['status']=='4' and a['interrupted']=='0'and int(b['serial'])==j+1
  assert a['rt']=='1' and a['weather']=='0' and (a['w'],a['h'],a['out_w'],a['out_h'],a['quality'],a['fx']) in [('1536','1081','2853','2007','1','1'),('2853','2007','2853','2007','2','0')]
  t=float(a['t']);pt=float(a['present_s']);start=float(a['gpu_start_s']);end=float(a['gpu_end_s'])
  assert abs(pt-float(b['present_s']))<=1.1e-6 and end>start
  assert pt>0 or t<0
  if pt>0 and prev and prev['present']>0:assert pt>prev['present'], (root,j,pt,prev['present'])
  r=dict(a,**{k:b[k]for k in b if k not in a},time=t,present=pt,gpu_ms=1000*(end-start),gap=1000*(pt-prev['present']) if pt>0 and prev and prev['present']>0 else 0,idle_ms=max(0,1000*(start-float(prev['gpu_end_s'])))if prev else'')
  if b['capped']=='1':
   assert a['city']=='0' and int(b['cap_fps'])>0
   lastcap=r
  elif a['city']=='1'and lastcap is not None:
   transitions.append(dict(run=root.name,serial=b['serial'],leg=a['id'],lap=b['lap'],prev=lastcap['id'],offset=t,target_ms=b['target_ms'],gap_ms=r['gap'],latency_proxy=b['input_proxy_ms'],delta_request=1000*(float(r['frame_media_s'])-float(lastcap['frame_media_s'])),frames=int(r['serial'])-int(lastcap['serial'])))
   lastcap=None
  prev=r;allrows.append(r)
 d=dict(run=root.name,kind='Nora' if nora else 'A',q=a['quality'],cap=meta['cap_fps'],period=','.join(sorted(set(r['period'] for r in allrows))),start_pre=meta['startup']['process_to_trial_ms'],start_first=meta['startup']['trial_to_first_frame_ms'],submitted=len(tf),missing_pre=sum(r['present']<=0 for r in allrows))
 runs.append(metric(d,[r for r in allrows if r['present']>0],'total_incl_preroll')|power(root.name,allrows[0]['present'] or float(allrows[0]['frame_media_s']),allrows[-1]['present']))
 # Nora's ID changes are annotations, not cuts. A 01–05 is one flight with internal marks.
 def group(r):return (r['lap'],r['period'],0 if nora else max(5,1+(int(r['id'])-1)%14))
 for (lap,p,k),row in itertools.groupby(allrows,group):
  f=list(row);valid=[r for r in f if r['time']>=0];pre=[r for r in f if r['time']<0 and r['present']>0]
  if not valid:continue
  ds=d|dict(period=p,lap=lap,group=k)
  if pre:windows.append(metric(ds,pre,'preroll'))
  base=float(valid[0]['frame_media_s'])-valid[0]['time']
  bounds={'full':(0,1e6),'entry':(0,.2),'upto500ms':(.2,.5),'steady':(.5,1e6)}
  if nora:bounds.update({nm:(i,i+1)for nm,i in zip(['port','dome','lake','east','crest','exit'],[6.18,8.6,14.3,16.3,17.8,19.6])})
  for key,(lo,hi)in bounds.items():
   xs=[r for r in valid if lo<=(r['time']if nora else float(r['frame_media_s'])-base)<hi]
   if xs:windows.append(metric(ds,xs,key))
  if not nora:
   for n,v in itertools.groupby(valid,lambda r:r['id']):parts.append(metric(ds|{'id':n},list(v),'leg'))
if __name__=='__main__':
 obs=[];cuts=[];parts=[];runs=[]
 for p in sorted(X.glob('*/checked')):trial(p,obs,parts,runs,cuts)
 for n,d in [('windows',obs),('city-release',cuts),('legs',parts),('runs',runs)]:
  if d:save('06-'+n+'.csv',d)
 for x in obs:
  if x['window']=='full':
   print(x['run'],x['group'],x['n'],[round(x[k],3)if x[k]!=None else '-' for k in ['fps','slowest_fps','gap_ms_95','gap_ms_99','gpu_ms_med','latency_proxy_med','latency_proxy_95']])
