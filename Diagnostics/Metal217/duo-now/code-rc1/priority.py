"""Run a waiting package check inside our own next serial Mac slot, before the existing job."""
from pathlib import Path
import os,sys,time,subprocess,json,fcntl,datetime
def preflight():
 d=Path('/Volumes/SkyArcStorage/Diagnostics/Metal217')
 p=d/'duo-now'
 task=p/'priority.json'
 if not task.exists() or os.getenv('DUO_INSIDE'):return
 parent=os.getppid()
 last=json.loads((d/'timeline.jsonl').read_text().splitlines()[-1])
 if last['pid']!=parent or last['event']!='start' or 'serial.py' not in subprocess.check_output(['ps','-p',str(parent),'-o','command='],text=True): return
 with (d/'serial.lock').open('a')as f:
  try:
   fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
   return
  except BlockingIOError: pass
 k=Path(__file__).resolve().parent.parent
 r=json.loads(task.read_text())
 assert r['job'] in ['resume.sh','rc.sh','queue.sh','rerun.sh','start.sh','install-first.sh']
 tag=r['tag']
 assert tag.isalnum()
 take=p/('taken-'+tag+'.json')
 task.rename(take)
 with (p/(tag+'-priority.txt')).open('x')as out:
  cmd=['bash',k/'DUO218'/r['job'],*r['args']]
  start=time.time()
  print('preflight',start,parent,cmd,flush=True,file=out)
  status=subprocess.call(cmd,cwd=k,env=dict(os.environ,K=str(k),D=str(d),S=str(k.parents[1]),V=str(d.parents[1]),O=str(d.parent/'Sprint217'),DUO_INSIDE='1',TMPDIR=str(d.parents[1]/'Temp/Metal217'),PYTHONUNBUFFERED='1'),stdout=out,stderr=subprocess.STDOUT)
  print('result',status,time.time(),flush=True,file=out)
  (p/(tag+'-done.json')).write_text(json.dumps(dict(start=start,end=time.time(),rc=status,parent=parent)))
if __name__=='__main__':preflight()
