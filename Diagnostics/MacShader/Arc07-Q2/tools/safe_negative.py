"""Exercise only the Mac negative gates, pausing before each request if another build launches."""
from pathlib import Path
import quiescent as q, subprocess,runpy,sys,os,time,json,shutil
M=q.M
neg=M/'jobs/E1/r2/negative.py'; root=neg.parent/'tmp/negative'; orig=subprocess.run
assert not root.exists()
i=0
def fenced(*a,**kw):
 global i
 if not a or not isinstance(a[0],list) or str(a[0][0])!=sys.argv[1]:return orig(*a,**kw)
 s=kw['env']['SKYARC_TEST_ID']; i+=1
 print(s,flush=True)
 for trial in range(20):
  path=M/'logs'/('neg3-'+s+'-'+str(trial));item=dict(name=s,attempt=trial,preflight=q.preclear(15 if (i==1 or trial>0) else 2))
  def save():path.with_suffix('.json').write_text(json.dumps(item,indent=1))
  with path.with_suffix('.log').open('xb') as f:
   try:p=q.guarded(a[0],kw['cwd'],kw['env'],f,item,save)
   except InterruptedError:
    folder=root/'runs'/s
    if folder.exists():folder.rename(folder.parent/(s+'-skip-'+str(trial)))
    continue
  item.update(exit=p.returncode);save()
  return subprocess.CompletedProcess(a[0],p.returncode,path.with_suffix('.log').read_text(),'')
 raise RuntimeError('compilation kept restarting')
sys.argv=[str(neg),str(M/'archive/native03'),str(M/'work/host3'),'--device']
subprocess.run=fenced
runpy.run_path(str(neg),run_name='__main__')
