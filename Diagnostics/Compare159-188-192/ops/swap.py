from pathlib import Path
import os,sys,runpy,subprocess,datetime,json,fcntl,hashlib,shutil,plistlib
d=Path(os.environ['D']); root=Path(os.environ['W'])/'platform/Apple'
cli=root/'install-duo.py'
hashes={188:'6697b60656e608cf9be2247d9f957e61d0265748f64d0b7cae436a93081d8a7c',192:'eb4d2623974cd3e2b79deac8294bfb3c9a69830bcb7d4fe682f0fc3a0a954cc6',159:'7f9598fc14b2d602206e2463eb55982109a7fbc3f0212fa8956333f4b1127e2f'}
def check(exe,v):
    h=hashlib.sha256(exe.read_bytes()).hexdigest()
    assert h==hashes[v],(exe,h)
def date():return datetime.datetime.now().isoformat(timespec='seconds')
def prepare(v,n):
    src=Path(os.environ['SSD'])/'Applications/SkyArc-Apple'/f'Build{v}/iPhoneOS/SkyArc Apple.app' if v!=159 else d/'packages/159final-unsigned/iphone/SkyArc.app'
    out=d/'packages'/f'install{n}'
    pkg=out/'SkyArc Apple.app'
    info=plistlib.loads((src/'Info.plist').read_bytes())
    assert str(info['CFBundleVersion'])==str(v) and info['CFBundleSupportedPlatforms']==['iPhoneOS']
    check(src/info['CFBundleExecutable'],v)
    if not pkg.exists():
        shutil.copytree(src,pkg)
        if v==159:
            assert info['CFBundleIdentifier']=='org.skyarc.flightlab'
            (pkg/'SkyArc').rename(pkg/'SkyArcApple')
            info.update(CFBundleDisplayName='SkyArc 159 对照',CFBundleIdentifier='org.skyarc.flightlab.apple',CFBundleExecutable='SkyArcApple')
        info.update(CFBundleVersion=str(n))
        (pkg/'Info.plist').write_bytes(plistlib.dumps(info))
        (out/'source.json').write_text(json.dumps(dict(source=str(src),source_build=v,install_build=n,sha256=hashes[v],prepared=date()),indent=2))
    assert plistlib.loads((pkg/'Info.plist').read_bytes())['CFBundleVersion']==str(n)
    check(pkg/'SkyArcApple',v)
    print(v,n,hashes[v],flush=True)
    return out,pkg
def install(v,n,expected):
    out,pkg=prepare(v,n)
    with (d/'ops/device.lock').open('a') as f:
        fcntl.flock(f,fcntl.LOCK_EX)
        h=runpy.run_path(str(cli))
        def current():return int(h['device_build'](h['duo']()[0]))
        before=current()
        assert before==expected and before<n,(before,expected,n)
        started=date()
        subprocess.run([sys.executable,cli,'--install-only','--native-app',pkg,'--native-sha256',hashes[v]],check=True)
        after=current()
        assert after==n
        meta=json.loads((out/'source.json').read_text())
        meta.update(before=before,after=after,started=started,finished=date())
        (out/'verified.json').write_text(json.dumps(meta,indent=2))
        print(started,date(),'verified',v,'as',n)
if __name__=='__main__':
    if sys.argv[1]=='prepare':
        for v,n in [(188,193),(159,194),(192,195)]:prepare(v,n)
    else:
        source,target,old=map(int,sys.argv[1:])
        if source==159 and old==193:
            subprocess.run([sys.executable, d/'ops/selftest.py','188','193'],check=True)
        install(source,target,old)
