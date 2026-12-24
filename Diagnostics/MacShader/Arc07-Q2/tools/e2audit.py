"""Execute the other author's independent checker against complete arms only."""
from audit import *
import subprocess,os
def perform(names,checker=M/'jobs/E2/final/verify.py'):
 dst=A/('for-'+checker.parent.name);dst.mkdir(exist_ok=True)
 for n in names:
  rr=batch(n,verify=0);assert rr,n
  # Never treat a change in the binding policy as a pure shader effect.
  # e_F is an independent F with deferred binds. It may occur after its arm.
  refs={k:[c for c in rr if c["tag"] in ("F","XF","e_F") and c["env"].get("MAC_DEFER","0")==k] for k in ("0","1")}
  bad=collections.Counter();results=[]
  for d in rr:
   pool=refs[d['env'].get('MAC_DEFER','0')]
   earlier=[c for c in pool if c['i']<d['i']]
   baseline=earlier[-1] if earlier else (pool[0] if pool and pool[0]['i']!=d['i'] else None)
   assert baseline or d['tag'] in ('F','XF','e_F'),d['name']
   args=[sys.executable,'-B',str(checker),str(d['root']),str(M/'logs'/(d['name']+'.json'))]
   if baseline:args.append(str(baseline['root']))
   proc=subprocess.run(args,text=True,capture_output=True,env={**os.environ,'TMPDIR':str(M/'tmp')})
   (dst/(d['name']+'.json')).write_text(proc.stdout)
   try:info=json.loads(proc.stdout)
   except Exception:print(d['name'],proc.stderr[-380:]);raise
   record=dict(name=d['name'],baseline=baseline['name'] if baseline else '',tag=d['tag'],read=int(d['read']),success=int(proc.returncode==0),usable=info.get('usable_as_speed_pair',''),issues=json.dumps(info.get('fails',[]),ensure_ascii=False),unproven=json.dumps(info.get('unproven',[]),ensure_ascii=False),flags=json.dumps(info.get('flags',[]),ensure_ascii=False),limited=json.dumps(info.get('speed_pair_blockers',[]),ensure_ascii=False))
   results.append(record)
   if proc.returncode:bad.update([record['issues'][:95]])

  outcsv(dst/(n+'-verify.csv'),results)
  print(n,len(rr),'rejected',sum(bad.values()),bad.most_common(3))
if __name__=='__main__':perform(sys.argv[1:],Path(os.environ.get('SKYARC_E2CHECK',M/'jobs/E2/final/verify.py')))
