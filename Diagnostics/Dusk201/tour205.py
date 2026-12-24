import os,runpy,subprocess,time,re
from pathlib import Path
p=Path(os.environ['D'])/'phone205'
h=runpy.run_path("platform/Apple/install-duo.py")
dev=h["duo"]()[0]
assert str(h["device_build"](dev))=="205"
log=p/'tour.log'
cmd=['xcrun','devicectl','device','process','launch','--device',dev,'--terminate-existing','--timeout','95','--console','org.skyarc.flightlab','--','--quality','1','--verify-tour']
with log.open('xb') as f:
 proc=subprocess.Popen(cmd,stdout=f,stderr=subprocess.STDOUT)
 try:
  deadline=time.monotonic()+80
  while time.monotonic()<deadline:
   s=log.read_text(errors='replace')
   if proc.poll()!=None or ('Apple tour complete' in s and 'status=Completed' in s.split('Apple tour complete')[-1]):break
   time.sleep(0.25)
 finally:
  if proc.poll()==None:proc.terminate()
  proc.wait(timeout=8)
s=log.read_text()
assert 'Apple tour complete' in s and list(map(int,re.findall(r'Apple tour (\d+) ',s)))==list(range(29))
assert all('status=Completed' in l for l in s.splitlines() if l.startswith('Apple frame'))
print('Tour completed',s.count('status=Completed'),s.count('rt=true'),s.count('rt=false'))
ver=h['device_build'](dev)
assert str(ver)=='205'
(p/'final-version.txt').write_text(str(ver)+'\n')
print(ver)
