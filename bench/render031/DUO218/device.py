"""One paired Duo user explicitly authorized. Keep hardware identifiers and signing material private."""
from pathlib import Path
import os,runpy,sys,json,hashlib,datetime,plistlib,subprocess,re
if not __debug__:raise RuntimeError('Validation must be enabled')
S=Path(os.environ['S']);D=Path(os.environ['D']);P=D/'duo-now'
AP=S/'platform/Apple'
h=runpy.run_path(str(AP/'install-duo.py'))
B=h['BUNDLE']
def digest(b):
 return hashlib.sha256(b).hexdigest()
def write(p,x):
 with p.open('x')as f:json.dump(x,f,ensure_ascii=False,indent=2)
def confirm(name=None,expected='218',v='0.10.31'):
 dev,u=h['duo']()
 b=json.loads((P/'before.json').read_text())
 assert b['duo']==digest((dev+u).encode()) and b['bundle']==B and b['build']=='217','Not the same Duo'
 r=json.loads(h['output']('xcrun','devicectl','device','info','apps','--device',dev,'--bundle-id',B,'--include-default-apps','--timeout','12','--quiet','--json-output','-'))['result']
 assert len(r['apps'])==1 and r['deviceIdentifier'] in (dev,u),'Cannot verify target'
 a=r['apps'][0]
 apps={k:a.get(k) for k in ['bundleIdentifier','bundleVersion','version']}
 assert (a['bundleIdentifier'],str(a['bundleVersion']),a['version'])==(B,expected,v),apps
 info=json.loads(h['output']('xcrun','devicectl','list','devices','--timeout','12','--quiet','--json-output','-'))['result']
 row=next(x for x in info['devices'] if x.get('identifier')==dev)
 link=row.get('connectionProperties',row.get('properties',{}).get('connection',{}))
 data=dict(at=datetime.datetime.now().astimezone().isoformat(),duo=b['duo'],transport=link.get('transportType'),app=apps)
 if name:
  write(P/(name+'.json'),data)
  print('Duo',data['transport'],apps,flush=True)
 return dev,u
def inspect():
 dev,u=confirm(None,'217','0.10.30')
 app=h['APP']
 logical=Path.home()/'Documents/Me Projects/SkyArcEngine'
 if not app.is_dir() and logical.resolve()==S:
  app=h['OUTPUT'].with_name('Duo-'+digest(os.fsencode(logical))[:12])/app.relative_to(h['OUTPUT'])
 assert app.is_dir()
 h['validate'](app,u)
 print('Duo verified with development signing template',flush=True)
def update(id):
 assert os.environ.get('SERIAL_DUO218')=='1' and (P/(id+'.valid')).exists()
 assert not (P/'installed.json').exists()
 m=json.loads((P/(id+'.valid')).read_text())
 dev,u=confirm(None,'217','0.10.30')
 inspect()
 source=P/'build/iPhoneOS/SkyArc Apple.app'
 assert m['binary']==digest((source/'SkyArcApple').read_bytes())
 assert m['info']==digest((source/'Info.plist').read_bytes())
 assert m['manifest']==digest((P/(id+'.sha256')).read_bytes())
 info=plistlib.loads((source/'Info.plist').read_bytes())
 if (info.get('CFBundleIdentifier'),info.get('CFBundleVersion'),info.get('CFBundleShortVersionString'),
     info.get('CFBundleSupportedPlatforms'),info.get('CFBundleExecutable'))!=(B+'.apple','218','0.10.31',['iPhoneOS'],'SkyArcApple'):
  raise RuntimeError('Native pre-signing input changed')
 assert h['duo']()==(dev,u)
 subprocess.run([sys.executable,'-B',Path(__file__).with_name('freeze.py'),id,'verify'],check=True)
 stamp=id+'-'+datetime.datetime.now().strftime('%m%d%H%M%S')
 if confirm('pre-'+stamp,'217','0.10.30')!=(dev,u):raise RuntimeError('Target changed')
 log=P/('install-'+stamp+'.txt')
 with log.open('x')as f:
  proc=subprocess.run([sys.executable,'-Bu',AP/'install-duo.py','--install-only','--native-app',source,
          '--native-sha256',m['binary']],cwd=S,stdout=f,stderr=subprocess.STDOUT,env=dict(os.environ,SKYARC_SIGNED_DIGEST="1"))
 print(log.read_text()[-430:],flush=True)
 # Confirm on the original Duo independently. Never reinstall on a readback error.
 current=confirm('installed')
 if current!=(dev,u):raise RuntimeError('Device changed after installation')
 assert '开发签名，准备更新到 218' in log.read_text() and '217 → 218' in log.read_text()
 signature=re.search(r'^Signed executable SHA256 ([0-9a-f]{64})$',log.read_text(),re.M)
 assert signature and proc.returncode==0
 write(P/'receipt.json',dict(bundle=B,verified=True,signed_exe=signature.group(1),installer=digest((AP/'install-duo.py').read_bytes()),stamp=stamp,previous='217',input_exe=m['binary'],manifest=m['manifest'],rc=proc.returncode,install=digest(log.read_bytes()),signed_build='218',before=digest((P/('pre-'+stamp+'.json')).read_bytes()),after=digest((P/'installed.json').read_bytes())))
if __name__=='__main__':
 if sys.argv[1]=='inspect':inspect()
 elif sys.argv[1]=='update':update(sys.argv[2])
 elif sys.argv[1]=='read':confirm(sys.argv[2])
