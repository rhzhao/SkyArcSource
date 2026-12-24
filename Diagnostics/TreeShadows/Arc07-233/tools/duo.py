"""Duo tree review. Only this helper can claim the four launch slots.
Use the project installer for both builds. No preferences, uninstall or UI launch.
"""
from pathlib import Path
import contextlib,csv,fcntl,hashlib,io,json,math,os,plistlib,re,runpy,subprocess,sys,time
from quiescent import now,preclear,busy
from PIL import Image
D=Path(__file__).resolve().parents[1]
E=Path('/Volumes/SkyArcStorage/Workspace/SkyArcEngine')
OUT=Path('/Volumes/SkyArcStorage/Deliveries/Arc07-TreeShadows-234')
state=D/'duo'
state.mkdir(exist_ok=True)
assert '/Volumes/SkyArcStorage' in str(state) and os.path.ismount('/Volumes/SkyArcStorage') and os.path.ismount('/Volumes/VOL 2026')
installer=E/'platform/Apple/install-duo.py'
h=runpy.run_path(str(installer))
app_id=h['BUNDLE']
assert app_id=='org.skyarc.flightlab'
tags=['Dev-day-p3','Dev-dusk-p3','A1-dusk-p3','A1-day-p3']
apps={233:D/'packages/Dev-233',234:OUT/'A1-234'}
def sha(x):
 if isinstance(x,Path):x=x.read_bytes()
 return hashlib.sha256(x).hexdigest()
def check(cond,msg):
 if not cond: raise RuntimeError(msg)
def load(file):return json.loads(file.read_text())
def write(p,data):
 with p.open('x')as f:
  json.dump(data,f,indent=2,ensure_ascii=False)
  f.flush();os.fsync(f.fileno())
def devctl(*args):
 p=subprocess.run(['xcrun','devicectl',*args,'--timeout','18','--quiet','--json-output','-'],capture_output=True,timeout=28)
 check(p.returncode==0,'CoreDevice failed '+str(args[:3]))
 return json.loads(p.stdout)['result']
def confirm(build=None,ready=False,pin=False,show=False):
 info=devctl('list','devices')['devices']
 device,udid=h['select_device'](info)
 digest=sha((device+udid).encode())
 target=state/'target.json'
 if target.exists():check(load(target)['identity']==digest,'different phone')
 else: check(pin,'expected initial receipt')
 item=next(i for i in info if i['identifier']==device)
 props=item.get('properties',{})
 conn=item.get('connectionProperties') or props.get('connection',{})
 hw=item.get('hardwareProperties') or props.get('hardware',{})
 check(conn.get('transportType')=='wired','need USB connection')
 lock=devctl('device','info','lockState','--device',device)
 unlocked=lock.get('unlockedSinceBoot') is True and lock.get('passcodeRequired') is False
 app=devctl('device','info','apps','--device',device,'--bundle-id',app_id,'--include-default-apps')
 check(app['deviceIdentifier'] in (device,udid) and len(app['apps'])==1,'device or app mismatch')
 ap=app['apps'][0];ident={k:str(ap[k]) for k in ('bundleIdentifier','bundleVersion','version')}
 check(ident['bundleIdentifier']==app_id,'wrong app')
 record=dict(at=now(),usb=True,model=hw.get('productType'),identity=digest,app=ident,unlocked=unlocked)
 if show:print({k:v for k,v in record.items() if k!='identity'},flush=True)
 if pin and not target.exists():
  check(ident['bundleVersion']=='231','initial app differs from 231')
  h['validate'](h['APP'],udid)
  write(target,record)
 if build is not None:
  check(ident['bundleVersion']==str(build),'different app build '+str(ident))
  if build in apps:check(ident['version']=='0.10.39','different marketing version')
 if ready:check(unlocked,'Please unlock Duo')
 return device,record
def appdir(n):return apps[n]/'iPhoneOS/SkyArc Apple.app'
def install(n):
 previous={233:231,234:233}[n]
 dev,before=confirm(previous,True,show=True)
 app=appdir(n); info=plistlib.loads((app/'Info.plist').read_bytes())
 check(info['CFBundleVersion']==str(n) and info['CFBundleShortVersionString']=='0.10.39','wrong archive')
 binary=app/'SkyArcApple'
 digest=sha(binary)
 check(digest==(D/'checks'/f'approved-{n}.sha256').read_text().strip(),'wrong binary')
 base=state/f'install-{n}'
 check(not base.exists(),'already installed')
 before_digest=sha(installer)
 preclear(5)
 confirm(previous,True)
 log=state/f'install-{n}-{int(time.time())}.log'
 with log.open('xb') as f:
  run=subprocess.run([sys.executable,'-B',str(installer),'--install-only','--native-app',str(app),'--native-sha256',digest],stdout=f,stderr=subprocess.STDOUT,env=dict(os.environ,SKYARC_SIGNED_DIGEST='1'),cwd=E,timeout=430)
 out=log.read_text(errors='replace')
 for s in out.splitlines():
  if s.startswith(('Signed executable SHA256 ','已核对原生包','org.skyarc.flightlab 设备端回读','已安装原生版')):print(s,flush=True)
 check(run.returncode==0,'installer exit '+str(run.returncode)+' log '+str(log))
 signed=re.findall(r'Signed executable SHA256 (\w{64})',out)
 check(len(signed)==1,'signed package receipt missing')
 _,after=confirm(n,show=True)
 write(base,dict(before=before,after=after,path=str(app),unsigned=digest,signed=signed[0],installer=before_digest,log=sha(log),installedOnly=True))
def validate(folder,label):
 complete=(folder/'complete.txt').read_text()
 check(complete.startswith(f'{label} Arc07 1536x1081 flight=61 photos=4 thermal='),'bad completion flag')
 check('streaming=false' in complete,'unsettled')
 day='-day-'in label; native=label.startswith('A1'); library=2 if day else 3
 if native:
  for f in ['mobile=true','rt_support=true',f'rt_library={library}',f'rt_regular={library}x68',f'rt_settled={library}x9',f'rt_photos={library}x4','quality=1']:check(f in complete,f+' missing')
 else:check('wgsl_software_queries=true' in complete,'wrong renderer')
 table=list(csv.DictReader((folder/'flight.csv').open()))
 check(len(table)==61,'missing rows')
 for i,row in enumerate(table):
  check(int(row['frame'])==i and abs(float(row['time_s'])-7.8-i/30)<0.00001,'frame mismatch')
  check(int(row['library'])==(library if native else 0),'wrong library')
  check(float(row['wall_ms'])>0 and math.isfinite(float(row['wall_ms'])),'bad wall')
 photos=list(csv.DictReader((folder/'photos.csv').open()))
 check([p['view'] for p in photos]==['nora','park','near','handover'],'wrong views')
 for j,p in enumerate(photos):
  check(int(p['id'])==1+native+2*(not day)+4*j,'wrong number')
  file=folder/(p['id']+'-'+p['view']+'.png')
  with Image.open(file) as image:
   check(image.size==(1536,1081) and image.mode=='RGBA','bad photo')
   image.load();check(max(mx-mn for mn,mx in image.getextrema()[:3])>40,'empty photo')
 info=dict(label=label,observed=now(),gpuSamples=sum(float(r['gpu_ms'])>0 and math.isfinite(float(r['gpu_ms'])) for r in table),heat=sorted(set(int(r['thermal']) for r in table)),files={p.name:sha(p) for p in sorted(folder.iterdir()) if p.is_file()})
 return info
def export(idx,device=None):
 label=tags[idx-1]
 if device is None:device,_=confirm(233)
 claim=state/f'launch-{idx}'
 check(claim.exists() and load(claim)['label']==label,'no claim')
 folder=D/'shots'/label
 for tries in range(3):
  if folder.is_dir() and (folder/'complete.txt').is_file():break
  dest=state/(label+'.transfer-'+str(time.time_ns()))
  r=subprocess.run(['xcrun','devicectl','device','copy','from','--device',device,'--domain-type','appDataContainer','--domain-identifier',app_id,'--source',f'Documents/SkyTrials/{label}','--destination',str(dest),'--timeout','160','--quiet'],capture_output=True,timeout=180)
  if not r.returncode and dest.is_dir():
   options=[p.parent for p in dest.rglob('complete.txt')]
   if len(options)==1:
    check(not folder.exists(),'unsafe destination')
    options[0].rename(folder);break
  time.sleep(1)
 record=validate(folder,label)
 receipt=state/f'export-{idx}'
 if not receipt.exists():write(receipt,record)
 print((folder/'complete.txt').read_text(),flush=True)
 print('rows',record['gpuSamples'],'thermal',record['heat'],'files',len(record['files']),flush=True)
def trial(idx):
 check(1<=idx<=4,'invalid slot')
 label=tags[idx-1];claim=state/f'launch-{idx}'
 check(not claim.exists(),'slot already used')
 check([k for k in range(1,5) if (state/f'launch-{k}').exists()]==list(range(1,idx)),'order')
 for k in range(1,idx):
  prev=load(state/f'export-{k}'); check(max(prev['heat'])<3,'critical heat last run')
 install=load(state/'install-233')
 check(install['unsigned']==sha(appdir(233)/'SkyArcApple'),'package changed')
 idle=preclear(6)
 dev,device=confirm(233,True)
 check(device['identity']==install['after']['identity'],'unexpected target')
 check(not busy(),'compiler started')
 log=state/f'console-{idx}.log'
 check(not log.exists() and not (D/'shots'/label).exists(),'existing data')
 argv=['xcrun','devicectl','device','process','launch','--device',dev,'--terminate-existing','--console','--timeout','395',app_id,'--','--tree-review',label]
 print('iPhone Duo',idx,'/ 4',label,now(),flush=True)
 with log.open('xb') as f:
  write(claim,dict(at=now(),label=label,build=233,signed=install['signed'],idle=idle))
  p=subprocess.Popen(argv,stdout=f,stderr=subprocess.STDOUT)
  hist=[];seen=set()
  try:
   deadline=time.monotonic()+360
   while time.monotonic()<deadline:
    msg=log.read_text(errors='replace')
    for line in msg.splitlines():
     if line.startswith(('Tree233 ','Tree review A1 first frame','SkyArc daylight D','SkyArc clear dusk','SkyArc A1 Metal','SkyArc A1 RT OFF')) and line not in seen:
      print(line[:250],flush=True);seen.add(line)
    if f'Tree233 complete {label} Arc07 ' in msg:
     export(idx,dev);break
    if 'Tree233 failed' in msg or 'panicked at' in msg or p.poll()!=None:raise RuntimeError('launch exited, inspect phone console')
    others=busy()
    if others:hist.append([now(),others])
    time.sleep(.55)
   else:raise TimeoutError('no result')
  finally:
   if p.poll()==None:
    p.terminate()
    try:p.wait(timeout=10)
    except subprocess.TimeoutExpired:p.kill();p.wait()
   write(state/f'close-{idx}',dict(at=now(),overlap=hist,sha=sha(log),consoleExit=p.returncode))
if __name__=='__main__':
 with (state/'exclusive').open('a+') as lock:
  fcntl.flock(lock.fileno(),fcntl.LOCK_EX | fcntl.LOCK_NB)
  cmd=sys.argv[1]
  if cmd=='inspect':confirm(pin=True,show=True)
  elif cmd=='install':install(int(sys.argv[2]))
  elif cmd=='trial':trial(int(sys.argv[2]))
  elif cmd=='export':export(int(sys.argv[2]))
  elif cmd=='final':confirm(234,show=True)
  else:raise SystemExit('unsupported operation')
