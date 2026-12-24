"""Fail closed for this release, including previously linked experiment payloads."""
import hashlib,os,plistlib,sys,subprocess
from pathlib import Path
def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()
e,r=Path(os.environ['E']),Path(os.environ['R'])
build=int(sys.argv[1])
out=[]
assert build==185, 'release control restricted to the reviewed build'
freeze=e/'frozen'
for name in ['Cargo.lock','graphics/Cargo.toml']:
    original=(freeze/name).read_bytes()
    assert original.count(b'version = "0.10.14"')==1
    assert Path(name).read_bytes()==original.replace(b'version = "0.10.14"',b'version = "0.10.16"')
pack=Path('platform/Apple/build-native.sh')
assert digest(pack)=='c58520e97365f332bcf169ea723bcdfb3acd53579b338f52b57c818cda589baf'
prev=e/'src182'
for root in [Path('crates'),Path('graphics/assets'),Path('fixtures'),Path('vendor')]:
    sources=lambda base: {p.relative_to(base) for p in (base/root).rglob('*') if p.is_file()}
    files=sources(Path('.'))
    assert files==sources(prev),root
    for file in sorted(files):
        h=digest(file)
        assert h==digest(prev/file),file
        out.append(h+'  '+str(file))
assert digest(Path('Cargo.toml'))==digest(prev/'Cargo.toml')
out.append(digest(Path('Cargo.toml'))+'  Cargo.toml')

for line in (e/'180-source.sha256').read_text().splitlines():
    expected,name=line.split(None,1)
    if name not in ('./graphics/Cargo.toml','./Cargo.lock','./platform/Apple/build-native.sh'):
        assert digest(Path(name))==expected,name
    out.append(digest(Path(name))+'  '+name)
for platform,suffix in [('iPhoneOS','SkyArcApple'),('MacOSX','Contents/MacOS/SkyArcApple')]:
    app=r/f'Build{build}/{platform}/SkyArc Apple.app'
    exe=app/suffix
    info=plistlib.loads((app/('Contents/' if platform=='MacOSX' else '')/'Info.plist').read_bytes())
    print(platform,info['CFBundleShortVersionString'],info['CFBundleVersion'])
    assert info['CFBundleVersion']==str(build)
    assert info['CFBundleShortVersionString']=='0.10.16'
    libs=subprocess.check_output(['otool','-L',exe]).lower()
    assert b'libswift' not in libs
    data=exe.read_bytes()
    assert b'__swift5_' not in data
    from check_rebuild import verify
    verify(exe,e/'packaging-check'/platform/'SkyArc Apple.app'/suffix)
    assert (e/'A.metal').read_bytes() in data
    deny=[b'Solar refined cells',b'Solar contact records',b'diagnostic inputs do not match',b'--urban-arm',
          (e/'primary.metal').read_bytes(),(e/'reach.metal').read_bytes()]
    if any(m in data for m in deny):raise SystemExit(f'{platform} diagnostic payload in build {build}')
    out.append(digest(exe)+'  '+str(exe))
(e/f'{build}.sha256').write_text('\n'.join(out)+'\n')
