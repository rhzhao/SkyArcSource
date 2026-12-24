from lock import state
from pathlib import Path
import time, sys, os, runpy, json, subprocess
root=Path(os.environ['D'])/'phone200'
def run(*args):
    start=time.monotonic()
    while state()['passcodeRequired']:
        if time.monotonic()-start>480:sys.exit('Still locked')
        time.sleep(8)
    print('unlocked',*args,flush=True)
    subprocess.run([sys.executable,'-B','platform/Apple/duo-flight.py',*args,'--output',str(root)],check=True)
for i in range(3):
    for n,w in [(6,0),(7,0),(49,1),(49,2)]:
        run('photos','--shot',str(n),'--photo-weather',str(w))
    if i==0:run('city')
for n in [20,21,27,34,35,48,49]:
    run('photos','--shot',str(n))
