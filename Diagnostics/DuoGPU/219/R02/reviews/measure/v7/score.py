"""Offline Duo. No normalization. Integer clock windows across every boundary."""
from common import *
import statistics as st, math
from decimal import Decimal
from bisect import bisect_right
HZ=10**8
SLOTS=dict(port=618,dome=860,lake=1430,east=1630,roof=1780,away=1960)
PRIMARY={'V':'port','G':'east','F':'dome','F2':'east'}
def tick(v):
 x=Decimal(str(v))*HZ
 require(x.is_finite() and x==x.to_integral_value(),'clock precision')
 return int(x)
def quantile(a,q):
 a=sorted(a); i=(len(a)-1)*q; k=int(i)
 return round(a[k]+(i-k)*(a[min(k+1,len(a)-1)]-a[k]),5)
def display(group):
 times=[s['show'] for s in group]
 out={'frames':len(group)}
 if len(times)<2 or min(times)<=0:return out
 gap=[(b-a)*1e-5 for a,b in zip(times,times[1:])]
 if min(gap)<=0:return out
 out.update(fps=(len(times)-1)*HZ/(times[-1]-times[0]),p95_ms=quantile(gap,.95),p99_ms=quantile(gap,.99),longest_ms=round(max(gap),5))
 candidates=[(bisect_right(times,t+HZ)-i-1,i) for i,t in enumerate(times) if t+HZ<=times[-1]]
 if candidates:
  n,i=min(candidates)
  out.update(worst=n,start=group[i]['t']/HZ,first=group[i]['serial'],end=group[i+n]['t']/HZ,last=group[i+n]['serial'],start_tick=times[i])
 return out
def bins(group,start):
 vals=[[] for _ in range(10)]
 for s in group:
  slot=(s['t']-start*10**6)//10**7
  if 0<=slot<10:vals[slot].append(s['gpu'])
 med=[st.median(z) if z else None for z in vals]
 return {'counts':[len(z) for z in vals],'medians':med,'equal_ms':st.median(med) if None not in med else None}
def summary(g):
 res=display(g)
 if not g:return res
 for k in ('gpu','cpu','encode','wait','scheduled','residency','overlap'):
  vals=[r[k] for r in g if r[k]!=None]
  if vals:res[k+'_ms']=round(st.median(vals),6);res[k+'_p95']=quantile(vals,.95)
 res.update(upload_bytes=sum(x['bytes'] for x in g),uploads=sum(x['uploads'] for x in g),
            upload_frames=sum(x['uploads']>0 for x in g),planar=sum(x['planar'] for x in g),
            max_inflight=max(x['inflight'] for x in g),gpu_alloc_peak=max(x['allocated'] for x in g),
            max_footprint=max(x['foot'] for x in g),end_footprint=g[-1]['foot'])
 return res
def measured(path,proof=True):
 raw=path/'data'
 meta=load(path/'run.json')
 metric=load(path/'metrics.json')
 require(meta['mode']==metric['mode']=='nora' and metric['run']==meta['run'] and not meta.get('video'),'not a real-time flight')
 require(meta['arm']==metric['arm']==metric['actual']==metric['requested'] and metric['arm'] not in ('GP','VO'),'mixed/probe')
 pin=load(SCOPE/'resources.json')
 require(metric['library_sha256']==meta['library_sha256'] and metric['resources']==pin['resources'] and
         (meta['resources']==pin['resources'] or (meta.get('recovery') and meta['run']==pin['run'] and sha(raw/'nora219.json')==pin['src'])),'inputs')
 if proof:
  check=load(path/'complete.json')
  require(check['run']==metric['run'] and all(sha(path/k)==v for k,v in check['hashes'].items()),'evidence changed')
 flight,trace,route=[rows(raw/file) for file in ('flight.csv','nora.csv','route218.csv')]
 require(len(flight)==len(trace)==len(route)==metric['rows'],'telemetry length')
 if metric['build']>=221:
  content=load(raw/'nora219.json')['lab']
  require(content['seal_version']==2 and content['content']=='9000037dfb342b05','timed input changed')
 if metric['arm']=='V':
  for f,r in zip(flight,route):
   n,c,t,e=(int(r[k])for k in ('batches','candidates','tris','candidate_tris'))
   require(0<=c<=n<=t and c<=e<=t and bool(c)==bool(e) and bool(n)==bool(t) and c!=4294967295,'V plan fallback or counts')
   if 6.18<=float(f['t'])<7.18:require(c>0 and e>0,'V target not applied')
  require(any(int(r['candidates']) for r in route),'V never active')
 records=[]
 issues=list(metric.get('exclude',[]))
 prev=finish=0
 for n,(x,y,z) in enumerate(zip(flight,trace,route),1):
  require(int(y['serial'])==int(z['serial'])==n and tick(x['t'])==tick(y['t']) and x['id']==y['id'],'clock')
  require(x['period']==str(metric['period']) and x['quality']==str(metric['quality']) and int(x['rt'])==1 and int(x['fx'])==int(metric['quality']==1),'settings')
  require([int(x[k]) for k in ('w','h','out_w','out_h')]==metric['size'],'size')
  require(y['aircraft']=='Arc07' and y['shot']=='0' and abs(float(y['gear']))<.0001 and (tick(x['t'])<0 or abs(float(y['throttle'])-.57)<.005),'flight')
  require(z['library_sha256']==metric['library_sha256'] and z['resources']==metric['resources'] and z['arm']==metric['arm'],'arm')
  start,end,show,submit=map(tick,[x['gpu_start_s'],x['gpu_end_s'],x['present_s'],y['submit_s']])
  require(0<submit<=start<end and start>prev,'GPU order')
  prev=start
  overlap=max(0,finish-start)
  finish=max(finish,end)
  records.append(dict(serial=n,t=tick(x['t']),show=show,overlap=overlap/1e5,id=x['id'],gpu=(end-start)/1e5,
      cpu=float(x['cpu_ms']),encode=float(x['encode_ms']),wait=float(x['drawable_ms']),scheduled=(start-submit)/1e5,
      residency=(show-submit)/1e5 if show>0 else None,inflight=int(y['in_flight']),heat=int(x['thermal']),low_power=int(x['low_power']),
      power=int(y['battery_state']),bytes=int(y['charged_bytes']),uploads=int(y['uploads']),planar=int(y['planar']),
      allocated=int(x['allocated_bytes']),foot=int(y['footprint_bytes']),vm_age=float(y['vm_age_ms'])))
 formal=[r for r in records if r['t']>=0]
 require(records[0]['t']==-2*HZ and 0<=formal[0]['t']<=HZ//5 and 20.8*HZ<=formal[-1]['t']<21*HZ,'incomplete range')
 heat,power,low=[sorted(set(s[key] for s in records)) for key in ('heat','power','low_power')]
 device=load(raw/'nora219.json')
 if metric['build']>=220:
  if device['end_thermal'] not in heat:issues.append('late heat')
  if device['end_battery_state'] not in power:issues.append('late power')
  heat=sorted(set(heat+[device['end_thermal']]))
  power=sorted(set(power+[device['end_battery_state']]))
  require(device['end_low_power']==0 and not device['interrupted'],'interruption')
 require(heat==metric['thermal'] and power==metric['battery'],'heat')
 if low!=[0]:issues.append('low power')
 # See reviews/measure/pre-roll.md. A zero presentedTime with a completed callback
 # in an initial lead-in prefix is not a missing callback or a formal frame.
 leading=[s for s in records if s['show']<=0]
 require(all(t['present_seen'] in ('0','1') and (s['show']==-HZ)==(t['present_seen']=='0') for s,t in zip(records,trace)), 'missing callback identity')
 require(len(leading)==metric['lead_missing']+sum(s['show']<=0 for s in formal),'lead missing identity')
 if any(s['show']<=0 for s in formal) or any(s['show']<0 for s in records) or leading!=records[:len(leading)] or len(leading)>=len(records)-len(formal):issues.append('timestamp missing')
 if any(s['t']>=0 and s['show']<tick(f['gpu_end_s']) for s,f in zip(records,flight)):issues.append('premature timestamp')
 seq={'preroll':[r for r in records if r['t']<0],'all':formal,'first60':formal[:60]}
 ranges=dict(entry=(0,20),settle=(20,50),steady=(50,2100),oldtown=(737,960),port_city=(618,960),**{k:(s,s+100) for k,s in SLOTS.items()})
 for k,(lo,hi) in ranges.items():seq[k]=[r for r in formal if lo*10**6<=r['t']<hi*10**6]
 result={k:summary(g) for k,g in seq.items()}
 whole=result['all'];town=result['oldtown']
 if 'worst' not in whole or 'fps' not in town:issues.append('incomplete sequence')
 if 'worst' in whole:
  compare=metric['all'];orig=compare['worst_second']
  # Compare the exported percentiles against division by 100000, as used by the
  # app's host validator. Multiplication by the rounded reciprocal occasionally
  # rounds halfway cases a single 10 ns tick in the other direction.
  gaps=[(b['show']-a['show'])/100000 for a,b in zip(formal,formal[1:])]
  for key,portion in [('p95_ms',.95),('p99_ms',.99)]:
   require(quantile(gaps,portion)==compare[key] and abs(round(whole[key]*100000)-round(compare[key]*100000))<=1,'integer timing mismatch '+key)
  require(whole['worst']==orig['frames'] and whole['first']==orig['start_serial'] and whole['last']==orig['end_serial'] and round(whole['fps'],3)==compare['fps'],'independent clock disagreement')
  worst=[s for s in formal if whole['start_tick']<s['show']<=whole['start_tick']+HZ]
  require([s['serial'] for s in worst]==orig['serials'],'worst window')
 else:worst=[]
 flags={s['serial'] for s in records if s['uploads']>0}
 clean=[s for s in formal if not flags.intersection(range(s['serial']-1,s['serial']+2))]
 scores={k:bins(formal,t) for k,t in SLOTS.items()}
 for key,o in metric['windows'].items():
  k={'crest':'roof','exit':'away'}.get(key,key)
  if k in scores:require(o['counts']==scores[k]['counts'] and o['equal_weight_ms']==scores[k]['equal_ms'],'independent GPU bins '+k)
 diag={k:bins(clean,t) for k,t in SLOTS.items()}
 item={k:metric[k] for k in ('run','build','period','quality','arm','library','library_origin','library_sha256','resources','startup_ms','process_peak_bytes','missing_callbacks','device','os')}
 item.update(lock=meta.get('lock'),receipt=sha(path/'complete.json'),relative=str(path.relative_to(D)),heat=heat,power=power,low_power=low,issues=sorted(set(issues)),frames=len(records),
  size=metric['size'],summary=result,gpu=scores,exclude_near_upload=diag,worst_rows=worst,first=records[0],formal_first=formal[0],
  city45=town.get('fps',0)-45,worst30=whole.get('worst',0)-30,gpu_label=metric['gpu'])
 return item
def delta(values,order):
 require(order in ('ABBA','BAAB') and len(values)==4,'order')
 return (sum(v for v,a in zip(values,order) if a=='A')-sum(v for v,a in zip(values,order) if a=='B'))/2
def test():
 empty=bins([],618);require(empty['equal_ms'] is None,'empty slice')
 tests=[dict(t=(618+i*10)*10**6,gpu=i+1) for i in range(11)]
 tests.extend([dict(t=618*10**6,gpu=1)]*19)
 require(bins(tests,618)['equal_ms']==5.5,'unequal sample weights')
 require(bins(tests[0:9],618)['equal_ms']==None,'missing bin')
 require(delta([4,2,2,4],'ABBA')==2 and delta([2,4,4,2],'BAAB')==2,'direction')
 require(display([dict(t=i*HZ//4,show=HZ+i*HZ//4,serial=i+1) for i in range(9)])['worst']==4,'interval')
 orig=measured(D/'frames/b219/meter/cancelRecovery/recovered')
 require(orig['issues']==['meter recovery'],'recovery guard')
 print('recovery A real data OK (excluded)',orig['summary']['all']['fps'],orig['summary']['all']['worst'])
if __name__=='__main__':test()
