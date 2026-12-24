import pathlib,sys,hashlib,subprocess,json,plistlib,mmap
from pathlib import Path
D=Path(__file__).resolve().parents[1]
OUT=Path('/Volumes/SkyArcStorage/Deliveries/Arc07-TreeShadows-234')
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def require(flag,why):
 if not flag:raise RuntimeError(why)
def msl(ctx):
 i=hashlib.sha256((str((D/ctx).resolve())+'\n').encode()).hexdigest()[:20]
 folder=D/'target'/('native-'+i)/'aarch64-apple-ios/release'
 mats={p.name:sha(p) for p in folder.glob('build/sky-arc/*/out/*.metal')}
 assert len(mats)==7 and len(list(folder.glob('build/sky-arc/*/out/hardware.metal')))==1
 assert all(b'avenue_opacity' in next(folder.glob('build/sky-arc/*/out/'+f)).read_bytes() for f in ['hardware.metal','daylight.metal','clear_dusk.metal'])
 return mats,folder/'sky-apple'
a,r=msl('work');b,z=msl('final2')
assert a==b,(a,b)
record={'msl':a,'bundle':{}}
print('Dev review and final iOS Metal files identical',len(a))
for n,app,source in [(233,D/'packages/Dev-233/iPhoneOS/SkyArc Apple.app',r),(234,OUT/'A1-234/iPhoneOS/SkyArc Apple.app',z)]:
 info=plistlib.loads((app/'Info.plist').read_bytes())
 assert info['CFBundleShortVersionString']=='0.10.39' and info['CFBundleVersion']==str(n) and info['CFBundleIdentifier']=='org.skyarc.flightlab.apple' and info['CFBundleSupportedPlatforms']==['iPhoneOS']
 exe=app/info['CFBundleExecutable']; digest=sha(exe);assert digest==sha(source)
 assert 'arm64' in subprocess.check_output(['file',exe],text=True)
 libs=subprocess.check_output(['otool','-L',exe],text=True)
 assert 'swift' not in libs.lower(),libs
 with exe.open('rb') as f:
  with mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ) as x:
   # Optimized comparison of the short flag need not embed its bytes. Both
   # clients already export ordinary trials under Documents/SkyTrials.
   needles=[b'Arc07 comparison', b'requires label', b'Tree233 ', b'wgpu_hal']
   if n==234: assert x.find(b'--tree-review')==-1
   result={j.decode():x.find(j)>=0 for j in needles}
   print(n,result,'shadow',x.find(b'avenue_opacity')!=-1)
   assert all(v==(n==233) for v in result.values()),result
   assert x.find(b'avenue_opacity')>=0
 record['bundle'][str(n)]=dict(sha=digest,version=info['CFBundleShortVersionString'],diagnosticSymbols=result,size=exe.stat().st_size)
for n,p in [(233,OUT/'Dev-233/MacOSX/SkyArc Dev.app'),(234,OUT/'A1-234/MacOSX/SkyArc Apple.app')]:
 subprocess.run(['codesign','--verify','--strict',p],check=True)
 info=plistlib.loads((p/'Contents/Info.plist').read_bytes())
 assert info['CFBundleShortVersionString']=='0.10.39' and info['CFBundleVersion']==str(n)
 binfile=p/'Contents/MacOS'/info['CFBundleExecutable']
 assert 'swift' not in subprocess.check_output(['otool','-L',binfile],text=True).lower()
 record['bundle'][str(n)]['mac']=sha(binfile)
for name in ['mac-changes','mac-park','mac-photos','mac-paired','mac-return','mac-timing']:
 assert (D/'checks'/(name+'.csv')).is_file()
for k in ['neon1','neon2']:
 record[k]=sha(D/'jobs/review'/(k+'.md'))
record['installer']=sha(Path('/Volumes/SkyArcStorage/Workspace/SkyArcEngine/platform/Apple/install-duo.py'))
(D/'checks/approved.json').write_text(json.dumps(record,indent=2))
for n,b in record['bundle'].items():
 f=D/'checks'/f'approved-{n}.sha256'
 if f.exists():assert f.read_text().strip()==b['sha']
 else:f.write_text(b['sha']+'\n')
 print('checked',n,b['sha'][:15])
