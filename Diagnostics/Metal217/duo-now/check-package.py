import plistlib,mmap,hashlib,subprocess,sys,os
from pathlib import Path
d=Path(__file__).resolve().parent
for platform in sys.argv[1:]:
 p=d/'build'/platform/'SkyArc Apple.app'
 if platform=='MacOSX':p=p/'Contents'
 info=plistlib.loads((p/'Info.plist').read_bytes())
 assert info['CFBundleIdentifier']=='org.skyarc.flightlab.apple'
 assert info['CFBundleVersion']=='218' and info['CFBundleShortVersionString']=='0.10.31'
 assert info['CFBundleSupportedPlatforms']==[platform]
 target=(p/'MacOS' if platform=='MacOSX' else p)/info['CFBundleExecutable']
 with target.open('rb') as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ) as m:
  print(platform,info['CFBundleShortVersionString'],info['CFBundleVersion'],len(m),hashlib.sha256(m).hexdigest())
  assets=d/'src218/graphics/assets'
  for suffix in ['.mesh','-lod1.mesh','-lod2.mesh','-outfit.mesh','-cabin.mesh','.rgba8']:
   a=assets/('arc49'+suffix)
   off=m.find(a.read_bytes())
   print(a.name,off)
   assert off>=0
  for a in ['arc09.mesh','arc09-lod1.mesh','arc09-lod2.mesh','cabin.mesh','outfit.mesh']:
   off=m.find((assets/a).read_bytes())
   print(a,off)
   assert off>=0
  for key in [b'Nora-01',b'Nora-04', b'Duo218 arm=', b'route218.csv',b'Duo aircraft=',b'Nora startup_ms',b'gear,shot,aircraft,throttle']:
   assert m.find(key)>=0,key
  assert m.find(b'Arc49 cockpit')>=0
 deps=subprocess.check_output(['otool','-L',target]).lower()
 assert b'libswift' not in deps and b'metal.framework' in deps
 print('Embedded model, cabin, outfit, levels, paint match. Metal yes, Swift runtime dependency absent.')
