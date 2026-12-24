"""Prepare the B217 audit file set. Leave private signing and device records outside it."""
import csv, hashlib, json, os, plistlib, re, shutil, sys
from pathlib import Path
D=Path('/Volumes/SkyArcStorage/Diagnostics/Sprint217')
P=D/'phone217'
K=Path(__file__).resolve().parent
R=Path('/Volumes/SkyArcStorage/Deliveries/Sprint217')
Q=R/'Build'
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def cp(f,to):
    to.parent.mkdir(exist_ok=True,parents=True)
    if not to.exists():shutil.copyfile(f,to)
    assert digest(f)==digest(to),(f,to)
def save_csv(to,rows):
    assert rows
    with to.open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
def official():
    Q.mkdir(exist_ok=True)
    assert all(x.endswith(': OK') for x in (P/'check-final-source.log').read_text().splitlines())
    records=(P/'packages-3.log').read_text()
    builds=[]
    for platform in ['MacOSX','iPhoneSimulator','iPhoneOS']:
        a=P/'build'/platform/'SkyArc Apple.app'
        if platform=='MacOSX':a=a/'Contents'
        meta=plistlib.loads((a/'Info.plist').read_bytes())
        exe=a/'MacOS'/meta['CFBundleExecutable'] if platform=='MacOSX' else a/meta['CFBundleExecutable']
        assert meta['CFBundleVersion']=='217' and meta['CFBundleShortVersionString']=='0.10.30'
        sha=digest(exe)
        assert f'{platform} 0.10.30 217 {exe.stat().st_size} {sha}' in records
        builds.append(dict(platform=platform,build=217,version='0.10.30',kind='native before device signing',size=exe.stat().st_size,sha256=sha))
    save_csv(Q/'Artifacts.csv',builds)
    for f in ('src.sha256','packages-3.log','check-final-source.log'):
        cp(P/f,Q/f)
    checks=[]
    for x in ('normal','dev','orig','native','base','flight'):
        f=P/f'check-final-{x}.log'
        rc=re.findall(r'test result: ok\. (\d+) passed; (\d+) failed; (\d+) ignored;',f.read_text())
        assert rc and 'FAILED' not in f.read_text(),x
        passed,failed,ignored=map(sum,zip(*[map(int,r) for r in rc]))
        checks.append(dict(mode=x,passed=passed,failed=failed,ignored=ignored,sha256=digest(f)))
    save_csv(Q/'Verification.csv',checks)
    device=None
    readback=[]
    for name,expected in [('before',216),('after',217),('final',217),('closing',217)]:
        f=P/(name+'.json')
        if name in ('final','closing') and not f.exists():continue
        record=json.loads(f.read_text()); app,=record['result']['apps']
        assert app['bundleIdentifier']=='org.skyarc.flightlab' and record['info']['outcome']=='success'
        assert int(app['bundleVersion'])==expected
        device=device or record['result']['deviceIdentifier']
        assert device and device==record['result']['deviceIdentifier']
        readback.append(dict(stage=name,same_device=True,bundle=app['bundleIdentifier'],build=app['bundleVersion'],version=app['version'],sha256=digest(f)))
    save_csv(Q/'Readback.csv',readback)
    tour=(P/'tour217/tour.log').read_text()
    planes=re.findall('SkyArc selected aircraft=(\\w+)',tour)
    assert planes==['Arc07','Arc49','Arc49','Quad','Arc07'],planes
    (Q/'Tour.txt').write_text(' → '.join(planes)+'\n'+''.join(s+'\n' for s in tour.splitlines() if s.startswith('Apple tour ')))
    print(len((P/'src.sha256').read_text().splitlines()),'sources, tests',[(x['mode'],x['passed']) for x in checks])
if __name__=='__main__':official()
