"""Paired sun ceiling test. Use only the isolated FX08 host with the same slots."""
from pathlib import Path
import os,sys,subprocess,fcntl,json,time
from run import D,ROOT,run
assert D!=ROOT
verify=ROOT/'jobs/FX08/verify.py'
os.environ['EXE']='replay3'
for spec in sys.argv[1:]:
 mask,mode,q,ids,key=spec.split(':')
 assert mask in ['01','10','00','11'] and (D/'replay3').exists()
 name='BBXvsXBB'
 tag='grid'+mask+key
 dst=D/'run'/f'{name}-{mode}-{q}-{tag}'
 op=f'{name}:{mode}:{q}:{ids}:{tag}'
 os.environ['M217_BOUND']=mask
 if not (dst/'ok').is_file():
  with (ROOT/'serial.lock').open('a') as lock:
   fcntl.flock(lock,fcntl.LOCK_EX)
   run(op)
 evidence=subprocess.check_output([sys.executable,'-B',verify,dst,mask])
 (dst/'verified.json').write_bytes(evidence)
 print(time.strftime('%T'),op,'slots verified',flush=True)
