"""Duo 219+. Files on project SSD. Unique names, fail closed, never write an older run."""
import csv,os,sys,json,datetime,hashlib,subprocess,runpy,plistlib,re,time,fcntl,contextlib
from pathlib import Path
if not __debug__: raise RuntimeError('Do not disable validation')
D=Path(os.environ['D']); S=Path(os.environ['S']); K=Path(os.environ['K']); R=Path(os.environ['R'])
assert D.resolve()==Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02') and (D/'T0.json').is_file()
assert Path('/Volumes/SkyArcStorage').is_mount()
FROZEN=D/'baseline/src218'
WORK=D/'work/app'
SCOPE=D/'device'
BEFORE=SCOPE/'at-start.json'
AP=S/'platform/Apple'
BUNDLE='org.skyarc.flightlab'
def now():return datetime.datetime.now().astimezone().isoformat(timespec='milliseconds')
def load(p):return json.loads(p.read_text())
def put(p,x):
 with p.open('x')as f: json.dump(x,f,ensure_ascii=False,indent=2,allow_nan=False)
def rows(f):
 with f.open() as h:return list(csv.DictReader(h))
def output(p,rs):
 rs=list(rs)
 with p.open('x',newline='')as f:
  w=csv.DictWriter(f,list(dict.fromkeys(k for r in rs for k in r)),lineterminator='\n');w.writeheader();w.writerows(rs)
def digest(x):return hashlib.sha256(x).hexdigest()
def sha(p):
 h=hashlib.sha256()
 with p.open('rb')as f:
  for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
 return h.hexdigest()
def tree(root):
 vals={}
 for p in sorted(root.rglob('*')):
  if p.is_symlink():raise ValueError('Symlink rejected: '+str(p))
  if p.is_file():vals[str(p.relative_to(root))]=sha(p)
 return vals
def manifest(root):return ''.join(f'{v}  {k}\n' for k,v in tree(root).items())
def slug(s):
 if re.fullmatch('[A-Za-z0-9_-]{1,56}',s) is None:raise ValueError(s)
 return s
def version(b):return '0.10.31' if int(b)==218 else '0.10.32'
def require(ok,reason):
 if not ok:raise RuntimeError(reason)
def stamp():return datetime.datetime.now().strftime('%m%d%H%M%S')+'-'+os.urandom(2).hex()
def gate(minimum=0):
 require((SCOPE/'authorization.txt').exists(),'Missing authorization record')
 cfg=load(D/'T0.json')
 require(datetime.datetime.fromisoformat(cfg['T0']).timestamp()<=time.time()<datetime.datetime.fromisoformat(cfg['endBy']).timestamp()-minimum,'Outside Duo authorization')
 require(not (D/'STOP').exists() and not (SCOPE/'CRITICAL').exists(),'Session stopped')
@contextlib.contextmanager
def exclusive():
 gate()
 with (SCOPE/'exclusive.lock').open('a') as f:
  fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
  yield
def host():
 script=AP/'install-duo.py'
 require(sha(script)==load(D/'baseline/prior218.json')['installer'],'Installer changed')
 return runpy.run_path(str(script))
def tool(*args,timeout=20):
 p=subprocess.run(['xcrun','devicectl',*args,'--quiet','--timeout',str(timeout),'--json-output','-'],capture_output=True,timeout=timeout+8)
 require(p.returncode==0,'CoreDevice request failed for '+args[0]+' '+args[1]+' (see connection and app state)')
 return json.loads(p.stdout)['result']
def confirm(build,name=None,closing=False):
 if not closing:gate()
 h=host()
 info=tool('list','devices')['devices']
 device,udid=h['select_device'](info)
 pinned=load(BEFORE)
 require(digest((device+udid).encode())==pinned['duo'],'Identity changed')
 row=next(x for x in info if x['identifier']==device)
 prop=row.get('properties',{})
 conn=row.get('connectionProperties') or prop.get('connection',{})
 hw=row.get('hardwareProperties') or prop.get('hardware',{})
 state=row.get('deviceProperties') or prop.get('state',{})
 require(conn.get('transportType')=='wired','USB required')
 result=tool('device','info','apps','--device',device,'--bundle-id',BUNDLE,'--include-default-apps')
 require(result['deviceIdentifier'] in (device,udid) and len(result['apps'])==1,'Bundle or device not unique')
 app=result['apps'][0]
 ident={k:str(app[k]) for k in ('bundleIdentifier','bundleVersion','version')}
 require(ident==dict(bundleIdentifier=BUNDLE,bundleVersion=str(build),version=version(build)),'Readback mismatch '+str(ident))
 meta=dict(at=now(),app=ident,matched=True,transport='wired',product=hw.get('productType'),model=hw.get('marketingName'),os=state.get('osVersionNumber'),osBuild=state.get('osBuildUpdate'),devicePin=sha(BEFORE))
 if name:put(name,meta)
 return device,udid
def validate_signing(u):
 h=host();app=h['APP']
 logical=Path.home()/'Documents/Me Projects/SkyArcEngine'
 if not app.exists() and logical.resolve()==S:
  app=h['OUTPUT'].with_name('Duo-'+digest(os.fsencode(logical))[:12])/app.relative_to(h['OUTPUT'])
 h['validate'](app,u)
def park(build,d):
 dev,_=confirm(build,closing=True)
 subprocess.run(['xcrun','devicectl','device','process','launch','--device',dev,'--terminate-existing','--quiet','--timeout','15',BUNDLE],check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
 put(d/'park.json',dict(at=now(),build=build,arguments=[],state='ordinary launch requested',same_usb=True))
def temperature(flight,label):
 heat=sorted(set(int(r['thermal']) for r in flight))
 if heat and max(heat)>=3 and not (SCOPE/'CRITICAL').exists():put(SCOPE/'CRITICAL',dict(at=now(),label=label,heat=heat))
 gate()
 return heat
if __name__=='__main__':
 with exclusive():
  path=SCOPE/('inspect-'+stamp()+'.json')
  _,u=confirm(int(sys.argv[1]),path);validate_signing(u);print('Read-back and signing template ok',load(path))
