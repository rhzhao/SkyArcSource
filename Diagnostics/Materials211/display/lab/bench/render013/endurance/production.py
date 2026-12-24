"""Verify release inputs, exclude diagnostic runtimes, and verify both app bundles."""
import hashlib,os,plistlib,subprocess,sys
from pathlib import Path
def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()
e,r,o=map(lambda k: Path(os.environ[k]),('E','R','O'))
expected={'graphics/Cargo.toml':('0.10.16','0.10.18'),'Cargo.lock':('0.10.16','0.10.18'),'platform/Apple/build-native.sh':('CFBundleVersion="185"','CFBundleVersion="188"')}
for rel,(old,new) in expected.items():
    path=Path(rel)
    base=(e/'frozen'/rel).read_text()
    assert base.count(old)==1
    if sys.argv[1]=='version':
        assert path.read_text()==base
        path.write_text(base.replace(old,new))
    assert path.read_text()==base.replace(old,new)
if sys.argv[1]=='version':sys.exit(0)
assert sys.argv[1]=='guard'
changed={
    'graphics/native_shaders.rs':'63d70cb46f96ff1e7d2fc6c370c94bda4fed807706ce996190df46446381df2c',
    'graphics/src/apple/scene.rs':'bf1abeed6e4894a766fa55e88dd4c4ed94b30a197ecc36cad750dd5861aa8350',
    'graphics/src/apple/pipeline.rs':'77f09edd733deb5d872cfc9344e4bad88c1bc922f91d55039769b89d4884b72d',
    'graphics/src/apple/trial.rs':'d0f6e9dbc0a0ccacf3db41587bf67fd952a373cbbe9ef2db02172b356dcc843b',
}
for name,sha in changed.items():
    assert digest(Path(name))==sha,name
out=[]
for line in (o/'185.sha256').read_text().splitlines():
    h,name=line.split(None,1)
    path=Path(name)
    if path.is_absolute():continue
    assert digest(e/'frozen'/path)==h,name
    if str(path) not in expected:
        assert digest(path)==changed.get(str(path),h),name
    out.append(digest(path)+'  '+str(path))
for d in ['graphics/src','graphics/shaders','graphics/assets','crates','apps','fixtures','vendor','maps/02-Kovik-v5']:
    def sources(parent):
        return {f.relative_to(parent) for f in (parent/d).rglob('*') if f.is_file() and not f.name.startswith('._')}
    root=Path('.')
    snapshot=e/'frozen'
    paths=sources(root)
    assert paths==sources(snapshot),(d,paths^sources(snapshot))
    for p in sorted(paths):
        assert digest(p)==changed.get(str(p),digest(snapshot/p)),p
        if not any(row.endswith('  '+str(p)) for row in out):out.append(digest(p)+'  '+str(p))
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'solar'))
from check_rebuild import verify
for platform,suffix in [('iPhoneOS','SkyArcApple'),('MacOSX','Contents/MacOS/SkyArcApple')]:
    app=r/f'Build188/{platform}/SkyArc Apple.app'
    exe=app/suffix
    if platform=='MacOSX':
        subprocess.run(['codesign','--verify','--deep','--strict',app],check=True)
    info=plistlib.loads((app/('Contents/' if platform=='MacOSX' else '')/'Info.plist').read_bytes())
    assert info['CFBundleVersion']=='188' and info['CFBundleShortVersionString']=='0.10.18'
    assert info['CFBundleIdentifier']=='org.skyarc.flightlab.apple'
    print(platform,info['CFBundleVersion'],info['CFBundleShortVersionString'],digest(exe))
    data=exe.read_bytes()
    assert (o/'A.metal').read_bytes() in data
    assert digest(e/'night.metal')=='36e1f88d0f963785418b5c336d8f74fc5b5ea26eb88b9cd9a9de7643b2427c77'
    night=(e/'night.metal').read_bytes()
    assert (night in data)==(platform=='iPhoneOS')
    if platform=='iPhoneOS':
        assert night in (e/'Build187'/platform/'SkyArc Apple.app'/suffix).read_bytes()
    assert b'libswift' not in subprocess.check_output(['otool','-L',exe]).lower()
    assert not any(token in data for token in (b'__swift5_',b'--traverse',b'--isolate',b'--flight-arm',b'--urban-arm',b'NO_CARS',b'ISO {:02}'))
    verify(exe,e/'packaging-check'/platform/'SkyArc Apple.app'/suffix)
    out.append(digest(exe)+'  '+str(exe))
(e/'188.sha256').write_text('\n'.join(out)+'\n')
