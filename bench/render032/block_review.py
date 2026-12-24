"""Recompute each 4-run signal from the actual command/display clock, with separate fresh controls."""
from aggregate import verify,by_design,summarize
from score import tick,HZ,delta
from common import *
import statistics as st
from decimal import Decimal
from collections import defaultdict
ORDERS=('ABBA','BAAB')
TAIL=('all_worst','all_p95_ms','all_p99_ms','all_longest_ms')
PRIMARY='dome'
DEEP={0:('fBr','fBreve'),1:('fDr','fDreverse')}
NOISE={0:('ns2','ns3'),1:('ns1','ns4')}
def check_source(run,stage):
 raw=D/run['relative']/'data'
 fs,ns=rows(raw/'flight.csv'),rows(raw/'nora.csv')
 m=load(raw/'nora219.json')
 require(len(fs)==len(ns)==run['frames'] and m['run']==run['run'],'log length')
 require(run['lock']==load(SCOPE/f"build-{run['build']}/receipt.json")['attest'],'wrong build')
 require(m['lab']['seal_version']==2 and m['lab']['content']=='9000037dfb342b05','wrong scene')
 require(run['size']==([1536,1081,2853,2007]if run['quality']==1 else [2853,2007]*2),'size')
 require(all(int(z['serial'])==i and z['present_seen']=='1' and z['shot']=='0' and z['aircraft']=='Arc07' and int(f['fx'])==int(run['quality']==1) and f['rt']=='1' for i,(f,z)in enumerate(zip(fs,ns),1)),'capture in timed frames')
 blocks=[[]for _ in range(10)];shows=[];tracking=[];memory=[[]for _ in range(21)]
 for i,(f,n) in enumerate(zip(fs,ns)):
  at=tick(f['t'])
  if at<0:continue
  start,end,shown=map(tick,[f['gpu_start_s'],f['gpu_end_s'],f['present_s']])
  require(0<=at<21*HZ and 0<start<end<=shown and (not shows or shown>shows[-1]),'bad order')
  tracking.append((i+1,shown))
  shows.append(shown)
  memory[at//HZ].append(int(n['footprint_bytes']))
  if 860*10**6<=at<960*10**6:
   blocks[(at-860*10**6)//10**7].append(end-start)
 require(len(shows)==run['summary']['all']['frames'],'display count')
 spans=[]
 j=0
 for i,t in enumerate(shows):
  if t+HZ>shows[-1]:break
  while j+1<len(shows) and shows[j+1]<=t+HZ:j+=1
  spans.append((j-i,i,j))
 n,i,j=min(spans);r=run['summary']['all']
 require((n,shows[i],tracking[i][0],tracking[j][0])==(r['worst'],r['start_tick'],r['first'],r['last']),'rolling second')
 require([s['serial']for s in run['worst_rows']]==[s[0]for s in tracking[i+1:j+1]],'wrong window members')
 require(abs(r['fps']-HZ*(len(shows)-1)/(shows[-1]-shows[0]))<1e-8,'fps')
 value=st.median(st.median(z)for z in blocks)/1e5 if all(blocks)else None
 original=run['gpu'][PRIMARY]
 require(list(map(len,blocks))==original['counts'] and ((value==None and original['equal_ms']==None)or(value!=None and original['equal_ms']!=None and abs(value-original['equal_ms'])<1e-6)),'profile changed')
 med=[st.median(v) if v else None for v in memory]
 return dict(stage=stage,period=run['period'],q=run['quality'],arm=run['arm'],run=run['run'],formal=len(shows),gpu_equal=value,
  counts='|'.join(str(len(z))for z in blocks),worst=n,window_start=tracking[i][0],window_last=tracking[j][0],fps=r['fps'],
  p95=r['p95_ms'],p99=r['p99_ms'],longest=r['longest_ms'],peak=r['max_footprint'],end=r['end_footprint'],
  last5_monotone=all(x!=None and y!=None and y>x for x,y in zip(med[-5:],med[-4:])),medians_B='|'.join(str(v)for v in med),source=raw)
def candidate(x,controls):
 plan=x['plan'];reasons=list(x['issues']);notes=[];metrics={}
 require(plan['order']in ORDERS and plan['primary']==PRIMARY and plan['arm']=='F','unexpected primary')
 cond=[a for a in controls if not a['issues'] and by_design(a)==by_design(x)]
 orders=[a['plan']['order']for a in cond]
 if sorted(orders)!=list(ORDERS):reasons.append('missing matched AA pair')
 for f,src in [(PRIMARY,'results')]+[(k,'experience') for k in x['experience']]:
  def gain(z):return z[src][f]['delta' if src=='results'else'gain']
  vals=[gain(a)for a in cond];g=gain(x)
  noise=max(abs(t)for t in vals) if None not in vals and sorted(orders)==list(ORDERS) else None
  beyond=None if noise==None or g==None else g>noise
  limit=None
  if f==PRIMARY:
   a=x['results'][f]['A']
   limit=None if a==None or noise==None else max(0.5,0.03*a,noise)
   if g==None or limit==None:reasons.append('incomplete primary')
   elif g<=limit:reasons.append('dome below threshold')
  elif f=='all_fps' and (g==None or g<0):reasons.append('full display regression')
  elif f in TAIL:
   if g==None or noise==None:reasons.append('unresolved '+f)
   elif g< -noise:reasons.append('adverse '+f)
  elif f=='all_max_footprint' and g!=None and noise!=None and g< -noise:notes.append('peak above AA variation')
  metrics[f]=dict(gain=g,noise=noise,beyond=beyond,threshold=limit,net=(g-limit) if limit!=None and g!=None else None)
 drift=any(z['meter_drift']for z in [x]+cond)
 if drift:notes.append('probe drift, never correct FPS')
 return dict(tag=plan['block'],order=plan['order'],eligible=not reasons,reasons=reasons,notes=notes,controls=[z['plan']['block'] for z in cond],
             drift=drift,metrics=metrics,confirmed=False)
def assess(b,p,stage,baseline,tests):
 selected=[]
 for tag in (*baseline,*tests):
  z=verify(D/f'frames/b{b}/timed'/slug(tag))
  d=z['plan']
  require(d['build']==b and d['period']==p and d['quality']==(2 if stage=='native' else 1)and d['arm']==('A' if tag in baseline else 'F'),'wrong group')
  require(d['stage']==('noise'if stage in ('deepen','screen') and tag in baseline else stage),'cannot mix phases')
  selected.append(z)
 controls,exp=selected[:len(baseline)],selected[len(baseline):]
 require(len(controls)==2 and {x['plan']['order']for x in controls}==set(ORDERS) and all(x['plan']['cases']==['A']*4 for x in controls),'AA pair')
 require(not tests or (stage=='screen' and len(exp)==1) or (len(exp)==2 and {x['plan']['order']for x in exp}==set(ORDERS)),'AB pair')
 raw=[];seen=set()
 for z in selected:
  cfg=z['plan']
  for r in z['records']:
   require(r['run']not in seen,'reused run')
   seen.add(r['run'])
   if not r['issues']:raw.append(dict(block=cfg['block'],**check_source(r,cfg['stage'])))
 if stage=='deepen':
  require(tuple(tests)==DEEP[p] and tuple(baseline)==NOISE[p],'precommitment')
  require(exp[0]['plan']['repeat']==('fB','fD')[p] and not exp[1]['plan']['repeat'],'repeat identity')
 out=[candidate(x,controls) for x in exp]
 trend=[v['run']for v in raw if v['arm']=='F' and v['last5_monotone']]
 advice=[]
 if trend:advice.append('review final 5 s memory development')
 qualified=bool(out) and len(out)==2 and all(z['eligible']for z in out)
 x=dict(build=b,quality=selected[0]['plan']['quality'],stage=stage,period=p,controls=baseline,tests=tests,
      decision='eligible_for_next_phase_only' if qualified else ('A_only' if not tests else 'keep_A'),conditions=advice,
      trials=out,permitted_for_release=False,independent_count=len(seen),hashes={z['plan']['block']:z['digest']for z in selected})
 return x,raw
def emit(b,p,stage,base,samples,label):
 x,data=assess(b,p,stage,base,samples)
 name=D/'rolls'/slug(label);name.mkdir()
 output(name/'runs.csv',data)
 put(name/'assessment.json',x)
 put(name/'checks.json',dict(at=now(),files=tree(name),code={k:sha(K/k)for k in ['block_review.py','score.py','aggregate.py','timed.py','verify_run.py']}))
 print(label,x['decision'],x['conditions'])
 for z in x['trials']:
  print(z['tag'],z['reasons'],z['notes'])
  print('  gain / N',[(k,round(v['gain'],4) if v['gain']!=None else None,round(v['noise'],4) if v['noise']!=None else None)for k,v in z['metrics'].items()if k in (PRIMARY,'all_fps','oldtown_fps','east_fps',*TAIL)])
if __name__=='__main__':
 phase=sys.argv[1]
 if phase in ('screen','deepen'):
  for p in (0,1):
   emit(221,p,phase,NOISE[p],DEEP[p]if phase=='deepen' else [('fB','fD')[p]],phase+'Review'+str(p))
 else:
  b,p=map(int,sys.argv[2:4]);emit(b,p,phase,sys.argv[5:7],sys.argv[7:],sys.argv[4])
