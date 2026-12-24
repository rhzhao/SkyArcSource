"""Archive the E2 r3 independent checks and match every successful run to the ledger.
The benchmark worker does not run in this slot. Failures are retained and block attribution."""
from audit import *
import subprocess,os,time
checker=M/'jobs/E2/r3/verify.py'
target=A/'for-r3'
def judge(n,rerun=False):
 arms=batch(n)
 assert arms
 record=[]
 path=target/(n+'-verify.csv')
 if path.exists() and not rerun:
  cache=rows(path)
  assert [(r['name'],r['meta'],r['checker']) for r in cache]==[(r['name'],sha(M/'logs'/(r['name']+'.json')),sha(checker)) for r in arms]
  assert all(sha(target/(r['name']+'.json'))==r['result'] for r in cache)
  return cache
 for arm in arms:
  name=arm['name']
  def matches(d):
   if d['tag'] not in ('F','e_F','XF'):return False
   return all(d['env'].get(k)==arm['env'].get(k) for k in ['MAC_DEFER','MAC_MATH','SKYARC_PERIOD','SKYARC_WARM','SKYARC_POINTS','SKYARC_REPS','MAC_SEQUENCE'])
  prior=[d for d in arms if matches(d) and d['i']<arm['i']]
  post=[d for d in arms if matches(d) and d['i']>arm['i']]
  meta=M/'logs'/(name+'.json')
  opts=[sys.executable,'-B',str(checker),str(arm['root']),str(meta)]
  if not matches(arm):assert prior and post,(n,name)
  refs=prior[-1:]+post[:1]
  if arm['read'] or matches(arm):refs=refs[:1]
  for d in refs:opts.append(str(d['root']))
  proc=subprocess.run(opts,env={**os.environ,'TMPDIR':str(M/'tmp')},text=True,capture_output=True)
  dst=target/(name+'.json')
  dst.write_text(proc.stdout)
  if proc.returncode not in (0,1):
   print(name,proc.returncode,proc.stderr[-500:]);raise RuntimeError('E2 failed to read a completed run')
  res=json.loads(proc.stdout);assert res['run']==name
  flag=str(int(res['usable_as_speed_pair']))
  assert res['verdict'] in ('OK','FAIL')
  expected=(not arm['read']) and not matches(arm)
  record.append(dict(batch=n,name=name,tag=arm['tag'],period=arm['period'],seq=int(arm['seq']),read=int(arm['read']),formal=len(arm['formal']),before=refs[0]['name'] if refs else '',after=refs[1]['name'] if len(refs)==2 else '',expected=str(int(expected)),usable=flag,success=str(int(proc.returncode==0)),issues=json.dumps(res['fails'],ensure_ascii=False),blocked=json.dumps(res['speed_pair_blockers'],ensure_ascii=False),flags=json.dumps(res['flags'],ensure_ascii=False),unproven=json.dumps(res['unproven'],ensure_ascii=False),checker=sha(checker),meta=sha(meta),result=sha(dst)))
 outcsv(path,record)
 return record
def run(names):
 from eligibility import labels
 target.mkdir(exist_ok=True,parents=True)
 ledger=rows(A/'all-trials.csv')
 full={x['name'] for x in ledger if x['status']=='complete'}
 if not names:
  names=sorted({re.fullmatch(r'(.+?)(?:r\d+)?-\d+-\w+',a)[1] for a in full})
 total=[];fail=[]
 for n in names:
  v=[labels(j) for j in judge(n,rerun=os.getenv('DO_OVER')=='1')]
  total+=v
  bad=[j for j in v if j['success']!='1' or j['classified']!='1' or j['role']=='blocked' or j['expected']!=j['bracket_ok']]
  fail+=bad
  print(n,len(v),'timed',sum(j['usable']=='1' for j in v),'flagged',sum(j['flags']!='[]' for j in v),'issues',len(bad),[(x['name'],x['issues'][:160],x['blocked'][:160])for x in bad[:2]],flush=True)
 if not sys.argv[1:]:
  ns={x['name'] for x in total}
  assert len(ns)==len(total) and ns==full,(ns-full,full-ns)
  outcsv(A/'run-verification.csv',total)
  print('ledger matched',len(ns),'unique trials;',sum(int(r['eligible_candidate']) for r in total),'bracketed candidates and',sum(int(r['role']=='control')for r in total),'separate controls')
 if fail:
  outcsv(target/'issues-classified.csv',fail)
  print('blocked',len(fail))
  sys.exit(1)
if __name__=='__main__':run(sys.argv[1:])
