from lock import state
import os,subprocess,time,sys,datetime
from pathlib import Path
root=Path(os.environ['D'])/'phone200'
assert len(list(root.glob('photos-*/data/flight.csv')))==19
assert (root/'readback').read_text().strip()=='200'
print('start rest',datetime.datetime.now(),flush=True)
time.sleep(125)
for _ in range(24):
 if not state()['passcodeRequired']:break
 time.sleep(6)
else:sys.exit('locked, no launch')
print('second flight',datetime.datetime.now(),flush=True)
subprocess.run([sys.executable,'-B','platform/Apple/duo-flight.py','city','--output',str(root)],check=True)
