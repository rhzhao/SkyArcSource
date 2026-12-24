"""Package for the same identity-checked signing path as A1. Keep original binary bytes."""
import os,plistlib,shutil,hashlib
from pathlib import Path
src=Path(os.environ['X'])/'out/iphone/SkyArc.app'
dst=Path(os.environ['E'])/'Build183/iPhoneOS/SkyArc Apple.app'
info=plistlib.loads((src/'Info.plist').read_bytes())
assert info['CFBundleVersion']=='159' and info['CFBundleIdentifier']=='org.skyarc.flightlab'
assert info['CFBundleSupportedPlatforms']==['iPhoneOS']
shutil.copytree(src,dst)
(dst/'SkyArc').rename(dst/'SkyArcApple')
info.update(CFBundleVersion='183',CFBundleExecutable='SkyArcApple',CFBundleIdentifier='org.skyarc.flightlab.apple',CFBundleDisplayName='SkyArc 159.1')
(dst/'Info.plist').write_bytes(plistlib.dumps(info))
def digest(f):return hashlib.sha256(f.read_bytes()).hexdigest()
assert digest(src/'SkyArc')==digest(dst/'SkyArcApple')
print('159.1',digest(dst/'SkyArcApple'))
