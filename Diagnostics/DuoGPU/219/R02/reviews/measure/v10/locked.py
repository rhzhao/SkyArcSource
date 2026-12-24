"""Read a rigid, pre-recorded sequence, then run only the named serial group(s)."""
from common import *
from phone import source_sha
from timed import valid_count,folder,execute
from aggregate import verify
from verify_run import release
from shutil import copyfile

MEASURE=D/'reviews/measure'
LOCK=MEASURE/'lock-221.json'
SOURCES='common.py flight.py phone.py score.py timed.py verify_run.py aggregate.py block_review.py entry_envelope.py confirm221.py locked.py shotgate.py capture_audit.py quality.py motion221.py'.split()
SCHEDULE=[
 ('balD1',1,1,'A','ABBA'), ('balB1',0,1,'A','BAAB'),('balB2',0,1,'A','ABBA'),('balD2',1,1,'A','BAAB'),
 ('balF1',0,1,'F','ABBA'),('balF2',0,1,'F','BAAB'),
 ('natB1',0,2,'A','ABBA'),('natD1',1,2,'A','BAAB'),('natD2',1,2,'A','ABBA'),('natB2',0,2,'A','BAAB')]
def conditions():
 tasks={}
 for tag,p,q,arm,order in SCHEDULE:
  for extra in ('','r'):
   tasks[tag+extra]=dict(tag=tag+extra,stage='balanced'if q==1 else'native',period=p,q=q,arm=arm,order=order,repeat=tag if extra else None)
 return tasks
def identity():
 receipt,pkg=release(221)
 require(receipt['tag']=='dev221c' and pkg['build']==221,'wrong build')
 return dict(build=221,attest=receipt['attest'],source=pkg['source'],meter=pkg['meter'],scene='9000037dfb342b05',arm='F',q=1,period=0,t0=load(D/'T0.json')['T0'],
             evidence={str(f.relative_to(D)):sha(f)for f in [MEASURE/'lock-221.md',MEASURE/'retry-policy-221.md',MEASURE/'entry-replay.md',D/'rolls/deepenRetry0/assessment.json',D/'rolls/deepenReview1/assessment.json',D/'baseline/hypotheses.md',SCOPE/'authorization.txt',SCOPE/'build-221/receipt.json',SCOPE/'resources.json']},
             tools={f:sha(K/f)for f in SOURCES},libraries={f'{arm}-{q}-{p}':source_sha(pkg,q,p,arm)for arm,p,q in [('A',1,1),('A',0,1),('A',1,2),('A',0,2),('F',0,1)]},
             day_controls=['balB1','balB2','balB1r','balB2r'],sequence=[x[0] for x in SCHEDULE],allowed=conditions())
def seal():
 cert=identity()
 require([valid_count(p) for p in range(2)]==[38,35],'budget/start')
 require(not any((folder(221)/k).exists()for k in cert['allowed']),'already started')
 backup=MEASURE/'v10'
 backup.mkdir()
 for src,h in cert['tools'].items():
  copyfile(K/src,backup/src);require(sha(backup/src)==h,'tool copy')
 put(LOCK,dict(cert,at=now(),budget=[38,35]))
 print(sha(LOCK))
def guard():
 a=load(LOCK)
 require({k:v for k,v in a.items()if k not in ('at','budget')}==identity(),'lock mismatch')
 return a
def run(tag):
 a=guard()
 cfg=a['allowed'][tag]
 q,p=cfg['q'],cfg['period']
 minimum,maximum=((18600,23400) if q==1 else (23400,28200))
 t=time.time()-datetime.datetime.fromisoformat(a['t0']).timestamp()
 require(minimum<=t<maximum-215,'outside window or too late to complete')
 require(not (folder(221)/tag).exists(),'label reused')
 if cfg['repeat']:
  original=folder(221)/cfg['repeat']
  if (original/'verified.json').exists():
   z=verify(original)
   require(z['issues']or z['meter_drift']or z['results']['dome']['delta']==None,'no reason for retake')
  else:require((original/'plan.json').exists()and not(original/'block.json').exists(),'unrecognized failure')
 else:
  earlier=[g for g in a['sequence'][:a['sequence'].index(tag)]if a['allowed'][g]['q']==q]
  require(all((folder(221)/g/'plan.json').is_file()for g in earlier),'order')
 reserve=0
 for g,per,quality,arm,_ in SCHEDULE:
  if g==tag or per!=p or (folder(221)/g/'plan.json').is_file():continue
  if quality<q: continue
  if arm=='F' and (D/'reviews/measure/abstain-F.md').exists():continue
  reserve+=4
 require(valid_count(p)+4+reserve<=68,'insufficient unreserved individual allowance')
 if cfg['arm']=='F':
  require(not(D/'reviews/measure/abstain-F.md').exists(),'withdrawn')
  fg=load(SCOPE/'photo-gate-221-F-0-1-balanced.json')
  require(fg['evidence']['reviews/measure/lock-221.json']==sha(LOCK),'stale admission')
 print('locked',tag,p,q,cfg['order'],'reserve',reserve,'already counted',valid_count(p),flush=True)
 z=execute(221,**cfg)
 if z['issues']:print('retain for failure accounting',z['issues'],flush=True)
if __name__=='__main__':
 if sys.argv[1:] == ['seal']:seal()
 elif sys.argv[1:]==['status']:print(guard()['at'],[valid_count(p)for p in range(2)])
 else:
  for arg in sys.argv[1:]:run(arg)
