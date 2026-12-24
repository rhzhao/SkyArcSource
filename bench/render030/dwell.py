"""Hold-out paired Nora, randomized order replaced by a balanced predeclared crossover.
All shots in a block use identical release settings. No installation or setting writes.
"""
import csv, json
from duo217 import *
plan={'build':217,'aircraft':'Arc07','order':[1,0,0,1],'window_sec':[[6.18,7.18],[8.6,9.6],[13.12,14.12],[14.3,15.3],[16.3,17.3],[17.8,18.8]],'first_pause':240,'rest':240,'short':10,'runs_per_period_block':3,'primary':'Within block compare last minus first mean real present interval at 14.30..15.30, using consecutive endpoint in window. Also report later minus first for whole route, W2, W3, W5 and W6. Descriptive only. Show all runs, thermal state and uploads; no temperature or causal claim.'}
base=D/'phone217'
root=base/'holdout'
root.mkdir(exist_ok=False)
(root/'Plan.json').write_text(json.dumps(plan,indent=2))
with (base/'serial.lock').open('a') as lock:
 fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
 device=verify()
 with (root/'runs.csv').open('x') as f:
  log=csv.writer(f)
  log.writerow(['block','slot','period','planned_pause','start','end','name'])
  f.flush()
  try:
   for i,p in enumerate(plan['order']):
    for j in range(3):
     delay=plan['short'] if j else (plan['rest'] if i else plan['first_pause'])
     print(datetime.datetime.now(),i,j,p,delay,'rest',flush=True)
     time.sleep(delay)
     if (base/'pause-holdout').exists():sys.exit('pause')
     assert verify()==device
     before=set(root.glob('nora-217-*'))
     start=time.time()
     subprocess.run([sys.executable,'-Bu',APPLE/'duo-nora.py','nora','--period',str(p),'--output',root],check=True)
     out,=set(root.glob('nora-217-*'))-before
     meta=json.loads((out/'metrics.json').read_text())
     assert meta['period']==p and meta['build']==217 and meta['size']==[1536,1081,2853,2007]
     log.writerow([i,j,p,delay,start,time.time(),out.name])
     f.flush()
  finally:
   if device==verify():
    subprocess.run(['xcrun','devicectl','device','process','launch','--device',device,'--terminate-existing','org.skyarc.flightlab'],check=True)
    print(datetime.datetime.now(),'normal launch',flush=True)
