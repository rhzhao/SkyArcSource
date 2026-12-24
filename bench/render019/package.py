"""Recreate device test and fallback separately. No automatic installation."""
from pathlib import Path
import sys,os,hashlib,plistlib,subprocess
root=Path(os.environ['X']).resolve()
assert root == Path('/Volumes/SkyArcStorage/Diagnostics/0.10.19/metal')
version=int(sys.argv[2])
assert version in (189,190) and __debug__
snapshot=root/'frozen'
lab=root/('phone189' if version==189 else 'release190')
out=(root if version==189 else Path(os.environ['SSD'])/'Applications/SkyArc-Apple')/f'Build{version}'
expected={'graphics/Cargo.toml':('0.10.18','0.10.19'),'Cargo.lock':('0.10.18','0.10.19'),'platform/Apple/build-native.sh':('CFBundleVersion="188"',f'CFBundleVersion="{version}"')}
def digest(f):return hashlib.sha256(f.read_bytes()).hexdigest()
def clone():
    assert not lab.exists() and not out.exists()
    subprocess.run(['cp','-cR',snapshot,lab],check=True)
    for rel,(old,new) in expected.items():
        p=lab/rel
        src=p.read_text()
        assert src.count(old)==1
        p.write_text(src.replace(old,new))
def verify():
    listed=[]
    manifest=Path(os.environ["E"])/"188.sha256"
    for line in manifest.read_text().splitlines():
        sha,name=line.split(None,1)
        if Path(name).is_absolute(): continue
        p=lab/name
        assert digest(snapshot/name)==sha
        if version==190:
            if name in expected:
                assert p.read_text()==(snapshot/name).read_text().replace(*expected[name])
            else: assert digest(p)==sha,name
        listed.append(digest(p)+'  '+name)
    if version==190:
        def walk(p):
            return {q.relative_to(p) for q in p.rglob('*') if q.is_file() and not q.name.startswith('._')}
        assert walk(snapshot)==walk(lab)
        for path in walk(snapshot):
            if str(path) not in expected: assert digest(snapshot/path)==digest(lab/path),path
    for plat,exe in [('iPhoneOS','SkyArcApple'),('MacOSX','Contents/MacOS/SkyArcApple')]:
        app=out/plat/'SkyArc Apple.app'
        bin=app/exe
        info=plistlib.loads((app/('Contents/' if plat=='MacOSX' else '')/'Info.plist').read_bytes())
        assert info['CFBundleVersion']==str(version) and info['CFBundleShortVersionString']=='0.10.19'
        assert info['CFBundleIdentifier']=='org.skyarc.flightlab.apple'
        if plat=='MacOSX':subprocess.run(['codesign','--verify','--deep','--strict',app],check=True)
        data=bin.read_bytes()
        assert (root/'variants/A.metal').read_bytes() in data
        assert b'libswift' not in subprocess.check_output(['otool','-L',bin]).lower()
        if version==190:
            assert ((Path(os.environ['E'])/'night.metal').read_bytes() in data)==(plat=='iPhoneOS')
            for token in (b'__swift5_',b'--traverse',b'--isolate',b'--flight-arm',b'--urban-arm',b'--lab-arms',b'SkyArc 019'):
                assert token not in data,token
            for source in (root/'variants').glob("*.metal"):
                if digest(source)!=digest(root/'variants/A.metal'):assert source.read_bytes() not in data
        elif plat=='iPhoneOS':
            # Short flag comparisons may be emitted as immediate instructions.
            assert b'--traverse' in data and b'ASGWIHBDFCVPUOZJLMQRTKYEX' in data and b'SkyArc 019' in data
            assert 'arg("--isolate")' in (lab/'graphics/src/apple/trial.rs').read_text()
            for source in (lab/'graphics/src/apple/lab019').glob('*.metal'):
                assert source.read_bytes() in data,source
        print(plat,version,info['CFBundleShortVersionString'],digest(bin))
        listed.append(digest(bin)+'  '+str(bin))
    (root/f'{version}.sha256').write_text('\n'.join(listed)+'\n')
if sys.argv[1]=='clone': clone()
if sys.argv[1]=='build':
    for platform in ('ios','mac'):
        with (root/f'{platform}{version}.log').open('w') as log:
            subprocess.run(['bash','platform/Apple/build-native.sh',platform],cwd=lab,env=dict(os.environ,SKYARC_NATIVE_OUT=str(out),SDKROOT=subprocess.check_output(['xcrun','--sdk',('iphoneos' if platform=='ios' else 'macosx'),'--show-sdk-path'],text=True).strip()),stdout=log,stderr=subprocess.STDOUT,check=True)
    verify()
if sys.argv[1]=='verify':verify()
