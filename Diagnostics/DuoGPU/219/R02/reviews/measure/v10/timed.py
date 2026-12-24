"""Execute an explicit four-flight group in one foreground session. No unattended starts."""
from flight import acquire
from phone import *
from score import measured,delta,SLOTS,PRIMARY
from statistics import median

def phase_ok(stage,q):
 t0=datetime.datetime.fromisoformat(load(D/'T0.json')['T0']).timestamp()
 passed=time.time()-t0
 require(5400<=passed<28200,'outside handout performance duration')
 require({'noise':5400,'screen':9000,'deepen':13800,'balanced':18600,'native':23400}[stage]<=passed,'phase too early')
 require(q==(2 if stage=='native' else 1),'quality mismatch')

def folder(b):return D/'frames'/f'b{b}'/'timed'

def valid_count(p):
 total=0
 for plan in D.glob('frames/b*/timed/*/plan.json'):
  a=load(plan); d=plan.parent
  if a['period']!=p:continue
  if (d/'block.json').exists():
   # Keep all valid individual samples in budget, even if block has no comparison.
   for r in load(d/'block.json')['records']:
    if not r['issues']:total+=1
    elif r['issues']==['timestamp missing'] and a['tools']['score.py']==sha(D/'baseline/score-v1.py'):
     total+=int(not measured(D/r['relative'])['issues'])
  else:total+=len(list(d.glob('*/run.json')))
 return total

def meter_probe(b,group,side,p):
 tag=slug('control-'+group+'-'+side)
 meter(b,'quick',tag,period=p,owned=True)
 d=D/'frames'/f'b{b}'/'meter'/tag
 check=load(d/'data/checks.json');result=load(d/'result.json')
 require(result['expected'] and result['status']=='passed' and int(result['valid'])>0 and not result['errors'],'block control failed')
 require(check['resources']['live']==0 and check['submitted']==check['completed'] and check['retired'] and check['recovery_safe'],'probe retirement')
 a=rows(d/'data/meter.csv')
 return dict(tag=tag,receipt=sha(d/'complete.json'),tests={v['test']:float(v['gpu_median_ms']) for v in a},internal_drift=[v['test'] for v in a if v['drift']=='true'],first=int(a[0]['thermal0']),last=int(a[-1]['thermal1']),seal=check['seal_after'])
def crosses(before,after):
 require(before['seal']==after['seal'] and before['tests'].keys()==after['tests'].keys(),'meter mismatch')
 flagged={}
 for k,v in before['tests'].items():
  z=after['tests'][k]
  if abs(z-v)>max(.05,.2*v):flagged[k]=[v,z]
 return flagged

def explain(records,plan,before,after):
 flags=[]
 require(len(records)==4 and len({r['run'] for r in records})==4,'incomplete block')
 for r,a in zip(records,plan['cases']):
  for k in ('build','period','quality','lock'):require(r[k]==plan[k],'wrong '+k)
  require(r['arm']==a,'wrong arm')
  flags+=r['issues']
 for k in ('heat','power','low_power','size','resources','device','os','gpu_label','library'):
  if any(r[k]!=records[0][k] for r in records):flags.append('unequal '+k)
 for x in set(plan['cases']):
  require(len(set(r['library_sha256'] for r in records if r['arm']==x))==1,'program drift')
 cross=crosses(before,after)
 order=plan['order']
 values={}
 for key in SLOTS:
  a=[r['gpu'][key]['equal_ms'] for r in records]
  values[key]=dict(ms=a,delta=None if None in a else delta(a,order),A=None if None in a else sum(t for t,c in zip(a,order) if c=='A')/2)
 outcome={}
 for scope,field in [('all','fps'),('all','worst'),('oldtown','fps'),('all','p95_ms'),('all','p99_ms'),('all','longest_ms'),('steady','fps'),('entry','fps'),('settle','fps'),('east','fps'),('dome','fps'),('all','max_footprint')]:
  a=[r['summary'][scope].get(field) for r in records]
  sign=-1 if field in ('fps','worst') else 1
  outcome[scope+'_'+field]=dict(values=a,gain=None if None in a else sign*delta(a,order))
 probe_changed=any(v!=records[0]['heat'][0] for v in [before['first'],before['last'],after['first'],after['last']])
 # Meter warnings must be preserved separately, never correct or select on GPU benchmark scores.
 drift=bool(before['internal_drift'] or after['internal_drift'] or cross or probe_changed)
 return dict(finished=now(),plan=plan,records=records,before=before,after=after,issues=sorted(set(flags)),heat=records[0]['heat'],power=records[0]['power'],meter_drift=drift,meter_heat_changed=probe_changed,cross_drift=cross,results=values,experience=outcome)

def execute(b,tag,stage,period,q,arm,order,repeat=None):
 gate(630);phase_ok(stage,q)
 require(arm in ('A','G','F','V','F2') and (stage!='noise' or arm=='A'),'wrong candidate')
 require(period in (0,1) and order in ('ABBA','BAAB'),'condition')
 require(b>=220 and not (D/'STOP').exists(),'build/stop')
 if arm!='A':
  apath=SCOPE/f'photo-gate-{b}-{arm}-{period}-{q}-{stage}.json'
  approval=load(apath)
  require(approval['lock']==load(SCOPE/f'build-{b}/receipt.json')['attest'] and
          approval['evidence'] and all(sha(D/k)==v for k,v in approval['evidence'].items()),'invalidated evidence')
  require(approval['approved'] and approval['build']==b and approval['arm']==arm and approval['q']==q and approval['period']==period and approval['mode']==stage,'photo gate')
 with exclusive():
  tag=slug(tag)
  count=valid_count(period);require(count+4<=68,'period budget')
  d=folder(b)/tag;d.mkdir(parents=True)
  pair,proof,m=device(b,d/'before.json')
  if repeat:
   first=load(folder(b)/slug(repeat)/'plan.json')
   require([first[k] for k in ['period','quality','arm','order','build','lock']]==[period,q,arm,order,b,sha(proof/'valid.json')],'repeat conditions')
   if first['stage']!=stage:
    require((first['stage'],stage,b,repeat,tag) in [('screen','deepen',221,'fD','fDr'),('screen','deepen',221,'fB','fBr')],'unregistered cross-stage repeat')
    require(load(folder(b)/repeat/'verified.json')['plan']==sha(folder(b)/repeat/'plan.json') and load(folder(b)/repeat/'block.json')['meter_drift'],'no matching drift evidence')
  planned=[arm if c=='B' else 'A' for c in order]
  cfg=dict(start=now(),build=b,block=tag,arm=arm,order=order,cases=planned,stage=stage,period=period,quality=q,lock=sha(proof/'valid.json'),
     selector="--experiment219",hypotheses=sha(D/'baseline/hypotheses.md'),authorisation=sha(SCOPE/'authorization.txt'),repeat=repeat,prior=count,primary=PRIMARY.get(arm,'all'),
     tools={n:sha(K/n) for n in ('score.py','flight.py','timed.py','phone.py','common.py')})
  if arm!='A': cfg.update(photo_gate=sha(apath),approval=str(apath.relative_to(D)))
  put(d/'plan.json',cfg)
  controls=meter_probe(b,tag,'pre',period)
  put(d/'pre.json',controls)
  recs=[]
  try:
   for i,mode in enumerate(planned,1):
    phase_ok(stage,q)
    dst=d/f'{i:02}-{mode}-d{period}q{q}'
    acquire(dst,b,pair,proof,m,mode,period,q,'nora',assignment=dict(plan=sha(d/'plan.json'),at=i,slot=order[i-1]))
    r=measured(dst)
    put(dst/'score.json',r)
    recs.append(r)
    v=r['summary'];w=v['all']
    print(tag,i,mode,r['issues'],round(w.get('fps',0),3),w.get('worst'),round(v['oldtown'].get('fps',0),3),flush=True)
  finally:park(b,d)
  post=meter_probe(b,tag,'post',period)
  put(d/'post.json',post)
  result=explain(recs,cfg,controls,post)
  require(pair==confirm(b,d/'after.json'),'end device')
  put(d/'block.json',result)
  put(d/'verified.json',dict(at=now(),digest=sha(d/'block.json'),plan=sha(d/'plan.json'),final=sha(d/'after.json'),runs=[r['receipt'] for r in recs]))
  print('BLOCK',tag,result['issues'],'drift',result['meter_drift'],'across',list(result['cross_drift']),{k:round(v['delta'],3) if v['delta'] is not None else 'n/a' for k,v in result['results'].items()},flush=True)
  return result
if __name__=='__main__':
 p=argparse.ArgumentParser()
 p.add_argument('build',type=int);p.add_argument('tag');p.add_argument('stage',choices=['noise','screen','deepen','balanced','native'])
 p.add_argument('period',type=int);p.add_argument('q',type=int);p.add_argument('arm');p.add_argument('order');p.add_argument('--repeat')
 opt=p.parse_args()
 execute(**dict(b=opt.build,tag=opt.tag,stage=opt.stage,period=opt.period,q=opt.q,arm=opt.arm,order=opt.order,repeat=opt.repeat))
