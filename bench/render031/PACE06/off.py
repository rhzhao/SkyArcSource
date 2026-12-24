"""Headless Mac experiment. No UI or simulated hardware. Never claims display rates."""
import os,csv,json,sys,pathlib,subprocess,hashlib,time,math,plistlib
from pathlib import Path
p=Path(__file__).with_name('power.py')
exec(p.read_text().split('if len(sys.argv)==1:')[0])
D=Path(os.environ['D']);exe=D/'bin'/os.environ.get('OFFEXE','offpace1')
def run(cap,seconds,tag):
 assert cap in (0,40,45,48) and seconds>=1
 root=D/'pacing'/tag
 assert not root.exists() and exe.is_file()
 root.mkdir(parents=True)
 env={k:v for k,v in os.environ.items() if not k.startswith(('SKYARC_','DIAG_','O04','SS07','G02','NORA_','TILE04','DYN_'))}
 env.update(PACE_OFF_DIR=str(root),SKYARC_PACE_OUT=str(root/'meta'),SKYARC_PACE_SECONDS=str(seconds),SKYARC_PACE_FPS=str(cap))
 meta=dict(exe=exe.name,hash=hashlib.sha256(exe.read_bytes()).hexdigest(),cap=cap,sec=seconds,t0=time.time(),display=False,rt=True,aircraft='Arc07',input=[1536,1081],spatial=[2853,2007],budget='Mac',locked_start=locked())
 (root/'run.json').write_text(json.dumps(meta,indent=2))
 args=[str(exe),'apple::trial::pace_submission31','--ignored','--test-threads=1','--nocapture','--exact']
 with (root/'log').open('x') as f,(root/'power.csv').open('x') as fp:
  w=csv.writer(fp);w.writerow(['begin_s','end_s','wall_s','ac','charging','capacity']+keys+['locked'])
  def sample_now():
   try:w.writerow(sample()+[int(locked())])
   except Exception as e:print('power read error',type(e).__name__,file=f)
   fp.flush()
  sample_now();job=subprocess.Popen(args,cwd=D/'paceexact/graphics',env=env,stdout=f,stderr=subprocess.STDOUT)
  while job.poll() is None:
   try:job.wait(timeout=1.)
   except subprocess.TimeoutExpired:pass
   sample_now()
   if time.time()-meta['t0']>seconds+150:
    job.terminate();job.wait();raise ValueError('timer out of bounds')
  assert job.returncode==0
 text=(root/'log').read_text()
 assert '1 passed' in text and '8772752 triangles' in text and 'PACE31 offscreen submitted' in text
 count=0
 with (root/'off.csv').open() as f:
  for a in csv.DictReader(f):
   count+=1
   assert count==int(a['serial']) and int(a['cap'])==cap
   assert abs(float(a['target_ms'])-1000/(60 if a['city']=='1' or cap==0 else cap))<0.00001
   assert 0<float(a['gpu_ms'])<3000 and a['low_power'] in ('0','1')
  assert float(a['elapsed_s'])>seconds-.5
 (root/'ok').write_text(json.dumps({'end':time.time(),'frames':count}));print(root,count,flush=True)
if __name__=='__main__':
 for x in sys.argv[1:]:
  cap,secs,tag=x.split(':');run(int(cap),int(secs),tag)
