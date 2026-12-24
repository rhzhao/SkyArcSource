"""Only run the native05 negative cases on a compiler-free Mac; conflicts do not count."""
from pathlib import Path
import quiescent as q,subprocess,sys,runpy,json
M=q.M
J=M/'jobs/E1/r3'
assert (M/'archive/native05').exists()
orig=subprocess.run
i=0
def guard(*args,**kwargs):
 global i
 if not args or not isinstance(args[0],list) or str(args[0][0])!=sys.argv[1]:return orig(*args,**kwargs)
 env=kwargs['env']; s=env['SKYARC_TEST_ID'];i+=1
 for trial in range(22):
  p=M/'logs'/f'neg5-{s}-{trial}'
  rt=Path(env['SKYARC_TEST_ROOT'])/s
  assert not rt.exists()
  note=dict(name=s,attempt=trial,preflight=q.preclear(15 if i==1 or trial>0 else 2))
  def save():p.with_suffix('.json').write_text(json.dumps(note,indent=2))
  with p.with_suffix('.log').open('xb') as out:
   try:
    note['start']=q.now()
    res=q.guarded(args[0],kwargs['cwd'],env,out,note,save)
   except InterruptedError:
    if rt.exists():rt.rename(rt.parent/f'{s}-skip-{trial}')
    continue
  note.update(exit=res.returncode,end=q.now());save()
  return subprocess.CompletedProcess(args[0],res.returncode,p.with_suffix('.log').read_text(),'')
 raise RuntimeError('blocked by active compilation')
sys.argv=[str(J/'negative.py'),str(M/'archive/native05'),str(M/'work/host5'),'--device']
sys.path.insert(0,str(J))
subprocess.run=guard
runpy.run_path(sys.argv[0],run_name='__main__')
