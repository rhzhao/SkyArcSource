import os,sys,plistlib,hashlib,subprocess,pathlib
root=pathlib.Path(os.environ['D'])
target=pathlib.Path(os.environ['CARGO_TARGET_DIR'])
sha=lambda data:hashlib.sha256(data).hexdigest()
def read_shaders(p, file, names):
 dirs=[i.parent for i in p.glob('*/**/hardware.metal') if b'get_candidate_triangle_distance' in i.read_bytes()]
 assert dirs, p
 d=max(dirs,key=lambda i:(i/'hardware.metal').stat().st_mtime)
 result={}
 for name in names:
    src=(d/(name+'.metal')).read_bytes()
    if name not in ('apple','post'):assert b'get_candidate_triangle_distance' in src and b'__attribute__((noinline))' in src
    assert src in file,(name,d)
    result[name]=sha(src)
 return result
base=read_shaders(target/'release/build', (root/'edge206.test').read_bytes(), ('apple','hardware','daylight','clear_dusk','nocturnal','night','post'))
print('Test',base)
native=target/('native-'+sha((os.path.realpath(os.getcwd())+'\n').encode())[:20])
for plat,sub in [('iPhoneOS','aarch64-apple-ios'),('MacOSX',''),('iPhoneSimulator','aarch64-apple-ios-sim')]:
 if plat not in sys.argv:continue
 path=root/'build206'/plat/'SkyArc Apple.app'
 info=path/'Contents' if not sub else path
 p=plistlib.loads((info/'Info.plist').read_bytes())
 assert p['CFBundleShortVersionString']=='0.10.24' and p['CFBundleVersion']=='206'
 exe=info/('MacOS/SkyArcApple' if not sub else 'SkyArcApple')
 b=exe.read_bytes()
 print(plat,p['CFBundleShortVersionString'],p['CFBundleVersion'],sha(b))
 assert 'swift' not in subprocess.check_output(['otool','-L',str(exe)],text=True).lower()
 shaders=read_shaders(native/sub/'release/build',b,['apple','post'] if plat=='iPhoneSimulator' else base.keys() if sub else ['apple','hardware','daylight','clear_dusk','post'])
 assert all(base[k]==v for k,v in shaders.items())
 print(plat,'matches',list(shaders))
