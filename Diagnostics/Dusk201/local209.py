import os,re,subprocess,time,zipfile,hashlib,pathlib
from pathlib import Path
d=Path(os.environ['D'])
out=Path('/Volumes/SkyArcStorage/Deliveries/0.10.24')
app=d/'build209/MacOSX/SkyArc Apple.app'
archive=out/'SkyArc-A1-0.10.24-b209-Mac.zip'
source=app/'Contents/MacOS/SkyArcApple'
for exe in (source,d/'build209/iPhoneOS/SkyArc Apple.app/SkyArcApple',d/'build209/iPhoneSimulator/SkyArc Apple.app/SkyArcApple'):
 b=exe.read_bytes()
 for word in (b'--flight-arm',b'--touchdown=',b'Touchdown T',b'--landing',b'--lab-arm'):
  assert word not in b,(exe,word)
 print(exe,hashlib.sha256(b).hexdigest())
subprocess.run(['ditto','-c','-k','--keepParent',str(app),str(archive)],check=True)
with zipfile.ZipFile(archive) as z:
 assert not z.testzip() and z.read('SkyArc Apple.app/Contents/MacOS/SkyArcApple')==source.read_bytes()
print('Verified',archive)
def read(f):
 return f.read_text(errors='replace') if f.exists() else ''
def verify(f):
 s=read(f)
 assert 'Apple tour complete' in s and list(map(int,re.findall(r'Apple tour (\d+) ',s)))==list(range(29)),s[-450:]
 assert all('status=Completed' in l for l in s.splitlines() if l.startswith('Apple frame'))
 print(f.name,'29 steps',s.count('status=Completed'),s.count('rt=true'),s.count('rt=false'))
def wait(f):
 deadline=time.monotonic()+200
 while time.monotonic()<deadline:
  t=read(f)
  if 'Apple tour complete' in t and 'status=Completed' in t.split('Apple tour complete')[-1]:break
  time.sleep(0.5)
 verify(f)
sim=__import__('os').environ['IOS_SIM']
import json
def simstate():
 return next(x['state'] for v in json.loads(subprocess.check_output(['xcrun','simctl','list','devices','--json']))['devices'].values() for x in v if x['udid']==sim)
before=simstate()
try:
 with (d/'boot209.log').open('wb') as f:
  subprocess.run(['xcrun','simctl','bootstatus',sim,'-b'],stdout=f,stderr=subprocess.STDOUT,check=True,timeout=120)
 subprocess.run(['bash',str(d/'sim209.sh')],check=True)
 wait(d/'sim209.err')
finally:
 if before=='Shutdown' and simstate()=='Booted':subprocess.run(['xcrun','simctl','shutdown',sim],check=True)
log=d/'mac209tour.log'
with log.open('wb') as f:
 proc=subprocess.Popen([str(source),'--quality','1','--verify-tour'],stdout=f,stderr=subprocess.STDOUT)
 try:wait(log)
 finally:
  if proc.poll() is None:proc.terminate()
  proc.wait(timeout=10)
