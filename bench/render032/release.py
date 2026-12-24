"""Local unsigned inputs + development signing digest + independent Duo readback.
No automatic action. Run one explicitly requested step in this terminal.
"""
from common import *
from track import track
import mmap,argparse
def pkg(tag,osname):
 tag=slug(tag)
 return D/'packages'/tag/osname/'SkyArc Apple.app'
def package(tag,osname,build):
 root=pkg(tag,osname)
 c=root/'Contents' if osname=='MacOSX' else root
 info=plistlib.loads((c/'Info.plist').read_bytes())
 check=(info['CFBundleIdentifier'],info['CFBundleShortVersionString'],info['CFBundleVersion'],info['CFBundleExecutable'],info['CFBundleSupportedPlatforms'])
 require(check==(BUNDLE+'.apple',version(build),str(build),'SkyArcApple',[osname]),'native plist')
 exe=c/'MacOS/SkyArcApple' if osname=='MacOSX' else c/'SkyArcApple'
 deps=subprocess.check_output(['otool','-L',exe],text=True)
 require('libswift' not in deps.lower() and 'Metal.framework/' in deps,'linkage')
 require(not any(x.suffix in {'.swift','.dylib'} for x in c.rglob('*')),'foreign code')
 if osname=='MacOSX':
  subprocess.run(['codesign','--verify','--strict',root],check=True)
 else:
  with exe.open('rb') as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ)as m:
   for s in (b'Duo meter',b'Duo219 arm=',b'Nora-05',b'nora219.json',b'--meter',b'Duo done rows='):
    require(m.find(s)>=0,'missing binary marker '+s.decode())
   require(m.find((WORK/'graphics/src/apple/meter/meter.metal').read_bytes())>=0,'MSL meter missing')
   mix=load(D/'work'/('mix-'+tag)/'mix.json')
   opts=mix['args']
   if not opts['novo']:
    for marker in (b'V3 INVALID',b'v3.frames.csv',b'need VO nora-stages') if build>=220 else (b'V3 INVALID setup:',):
     require(m.find(marker)>=0,'V3 cost/proof absent '+marker.decode())
   if 'GP' in opts['arms'].split(','):require(m.find(b'GP219')>=0,'GP missing')
   if opts.get('motion'):require(m.find(b'--motion219')>=0,'motion missing')
   if opts.get('gi') or opts.get('gc3'):
    gram=WORK/'graphics/src/apple/gp219.rs'
    require('a.as_str() == "--gp219-plane"' in gram.read_text() or '--gp219-plane' in gram.read_text(),'selector absent')
    hashes=load(Path(mix['patches']['G3']['path'])/('gc3.json' if opts.get('gc3') else 'gi.json'))
    require(len(hashes)==4 and all(len(v)==5 for v in hashes.values()),'GI shape')
    for table in hashes.values():
     for sig in table.values():require(m.find(sig.encode())>=0,'GI pair not linked')
 return dict(bytes=exe.stat().st_size,exe=sha(exe),info=sha(c/'Info.plist'),files=tree(root),plist=check,linkage=deps)
def audit(tag):
 path=D/'work'/('mix-'+slug(tag))
 m=load(path/'mix.json')
 build=m['args']['build']
 require(219<=build<=299,'candidate build')
 require(m['manifest']==sha(path/'src.sha256') and (path/'src.sha256').read_text()==manifest(WORK),'clone changed after assembly')
 ck=Path(m['patches']['C03']['path'])/'check.py'
 for kind in ('ios','mac','cpu','apple-cpu'):
  log=(D/'logs'/f'{tag}-{kind}.log').read_text()
  require(not re.search('^error|FAILED',log,re.M),kind+' build failures')
  if 'cpu' in kind:require('test result: ok.' in log,kind+' tests')
 build_logs={p.name:sha(p) for p in (D/'logs').glob(tag+'-*.log')}
 cpu=track(tag)
 ios=package(tag,'iPhoneOS',build)
 mac=package(tag,'MacOSX',build)
 marker=(WORK/'graphics/src/apple/meter/meter.metal').read_bytes()
 meter=digest(b'#define METER_RT 1\n'+marker)
 require(meter in (WORK/'graphics/src/apple/meter/sha.in').read_text(),'meter')
 source=load(path/'C03-src.json')
 require(source['ok'] and all(t['state']=='accept' for t in source['bench219'].values()),'source libraries')
 exe=pkg(tag,'iPhoneOS')/'SkyArcApple'
 test=subprocess.run([sys.executable,'-B',ck,'app',exe,'--root',WORK],capture_output=True)
 if test.returncode:raise RuntimeError('C03 binary check '+test.stderr.decode()[-400:]+test.stdout.decode()[:450])
 embedded=json.loads(test.stdout)
 require(embedded['ok'] and all(embedded['A'].values()),'A1 embedding')
 dst=D/'packages'/tag/'proof'
 dst.mkdir()
 put(dst/'embedded.json',embedded)
 src=dst/'src'
 subprocess.run(['cp','-cR',WORK,src],check=True)
 require(manifest(src)==(path/'src.sha256').read_text(),'snapshot')
 orig={s.split(None,1)[1]:s.split()[0] for s in (D/'baseline/218.sha256').read_text().splitlines()}
 current=tree(src)
 changes=sorted(k for k in current.keys()|orig.keys() if current.get(k)!=orig.get(k))
 require(not any(x.startswith(('crates/','graphics/assets/','graphics/shaders/','maps/','vendor/')) for x in changes),'baseline assets, WGSL or simulation modified')
 put(dst/'valid.json',dict(at=now(),tag=tag,build=build,source=m['manifest'],changes=changes,ios=ios,mac=mac,meter=meter,track=cpu,libs=source,embedded=sha(dst/'embedded.json'),logs=build_logs))
 print('Verified',tag,build,cpu,'source',m['manifest'],'ios',ios['exe'],'mac',mac['exe'],'meter',meter,'outputs',len(changes))
def update(tag,prev):
 p=D/'packages'/slug(tag)/'proof'
 m=load(p/'valid.json');build=m['build']
 require(219<=build==prev+1 and tag==m['tag'],'advance exactly one')
 dest=SCOPE/f'build-{build}'
 require(not (dest/'receipt.json').exists(),'Already installed')
 require(m['embedded']==sha(p/'embedded.json') and digest(manifest(p/'src').encode())==m['source'],'missing or altered snapshot')
 source=pkg(tag,'iPhoneOS')
 require(m['ios']['files']==tree(source),'package changed')
 with exclusive():
  gate(260)
  dest.mkdir(exist_ok=True)
  attempt=dest/stamp()
  attempt.mkdir()
  du=confirm(prev,attempt/'before.json')
  validate_signing(du[1])
  require(host()['duo']()==du,'device identity mismatch')
  log=attempt/'install.log'
  put(attempt/'request.json',dict(at=now(),bundle=BUNDLE,build=build,previous=prev,input=m['ios']['exe'],tag=tag,authority=sha(SCOPE/'authorization.txt')))
  print('Verified USB Duo & signing, updating',prev,'→',build,flush=True)
  with log.open('xb')as f:
   ret=subprocess.run([sys.executable,'-Bu',AP/'install-duo.py','--install-only','--native-app',source,'--native-sha256',m['ios']['exe']],cwd=S,stdout=f,stderr=subprocess.STDOUT,env=dict(os.environ,SKYARC_SIGNED_DIGEST="1"),timeout=230)
  txt=log.read_text()
  signed=re.search(r'^Signed executable SHA256 ([0-9a-f]{64})$',txt,re.M)
  after=attempt/'after.json'
  require(confirm(build,after)==du,'not same device')
  require(ret.returncode==0 and signed and f'开发签名，准备更新到 {build}' in txt and f'{prev} → {build}' in txt,'inspect installer receipt, do not repeat')
  put(dest/'receipt.json',dict(bundle=BUNDLE,verified=True,at=now(),build=build,version=version(build),tag=tag,installation=str(attempt),old=prev,new=build,installer=sha(AP/'install-duo.py'),before=sha(attempt/'before.json'),after=sha(after),install=sha(log),request=sha(attempt/'request.json'),input_exe=m['ios']['exe'],signed_exe=signed.group(1),attest=sha(p/'valid.json'),source=m['source']))
  print('Re-read',load(after),'receipt',sha(dest/'receipt.json'))
if __name__=='__main__':
 parser=argparse.ArgumentParser()
 parser.add_argument('action',choices=['audit','install'])
 parser.add_argument('tag')
 parser.add_argument('--from-build',type=int)
 a=parser.parse_args()
 if a.action=='audit':audit(a.tag)
 else:update(a.tag,a.from_build)
