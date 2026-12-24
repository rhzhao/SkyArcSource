"""One explicitly authorized flightlab update and one pinned, USB-only trial at a time."""
import sys,os,contextlib,mmap,hashlib,subprocess,plistlib,re,json,time,fcntl
from pathlib import Path
H=Path(os.environ['H'])
S=Path(os.environ['S'])
W=Path(os.environ['W'])
Y=Path(os.environ['Y'])
Z=Path(os.environ['Z'])
assert __debug__ and H==Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/223/Solar01')
sys.path.insert(0,os.environ['K'])
import common as c,phone as ph
from common import now,load,put,rows,sha,tree,manifest,require,stamp
b=int(os.getenv('SOLAR_BUILD','223'))
prev=223 if b==225 else b-1
assert b in (223,224,225)
c.version=lambda v:'0.10.33' if int(v)>=223 else '0.10.32'
inputs=H/'input'
root=H/'packages'/('b'+str(b))
cert=root/'audit.json'
devroot=H/'device'/('b'+str(b))
auth=H/'device'/'authorization-223.md'
def confirm(i,p=None):return c.confirm(i,p,closing=True)
@contextlib.contextmanager
def lock():
    require(auth.is_file() and not (H/'STOP').exists() and not (H/'device/CRITICAL').exists(),'paused')
    with (H/'device/duo.lock').open('a')as f,(c.SCOPE/'exclusive.lock').open('r')as common:
        for fp in (f,common):fcntl.flock(fp,fcntl.LOCK_EX|fcntl.LOCK_NB)
        yield
def check_bundle(platform):
    app=root/platform/'SkyArc Apple.app'
    mac=platform=='MacOSX'
    content=app/'Contents' if mac else app
    p=content/'Info.plist'
    meta=plistlib.loads(p.read_bytes())
    for k,v in [('Identifier',c.BUNDLE+'.apple'),('ShortVersionString',c.version(b)),('Version',str(b)),('Executable','SkyArcApple'),('SupportedPlatforms',[platform])]:
        require(meta['CFBundle'+k]==v,'wrong field '+k)
    exe=content/('MacOS/SkyArcApple' if mac else 'SkyArcApple')
    deps=subprocess.check_output(['otool','-L',exe],text=True)
    require('libswift' not in deps.lower() and 'Metal.framework/' in deps,'wrong native dependencies')
    require(not any(p.suffix in {'.dylib','.swift'} for p in app.rglob('*')),'external binary')
    if mac:subprocess.run(['codesign','--verify','--strict',str(app)],check=True)
    libraries={}
    roots=[H/'baseline/A1',Y/'S07',Y/'S07P']
    with exe.open('rb') as fh,mmap.mmap(fh.fileno(),0,access=mmap.ACCESS_READ)as mm:
        for sub in roots:
            for path in sorted(sub.glob('*.metal')):
                sig=sha(path)
                if path.parent.name=='A1':
                    require(sig+'  '+path.name in (H/'baseline/A1.sha256').read_text(),'wrong A1 pin')
                else:
                    require(load(Y/'libraries223.json')[path.stem][sub.name]==sig,'wrong 07 pin')
                embedded=mm.find(path.read_bytes())>=0
                require(embedded or (mac and path.stem in ['clear_dusk','daylight','night','nocturnal']),'not embedded '+str(path))
                libraries[str(sub.name+'/'+path.name)]=dict(sha=sig,embedded=embedded)
        for marker in [b'S07GPU serial=',b'S07Library lib=',b'S07Budget debit=',b'--solar07-budget-mib',b'Duo done rows=']:
            require(mm.find(marker)>=0,'missing executable marker '+marker.decode())
    return dict(path=str(app),version=c.version(b),build=b,exe=sha(exe),bytes=exe.stat().st_size,tree=tree(app),info=sha(p),linkage=deps,libraries=libraries)
def audit():
    m={}
    for key,platform in [('ios','iPhoneOS'),('mac','MacOSX')]:
        log=H/'logs'/f'{key}-b{b}.log'
        require('Finished ' in log.read_text() and not re.search('^error',log.read_text(),re.M),'build unfinished')
        m[key]=check_bundle(platform)
        print(key,m[key]['exe'],m[key]['bytes'],sum(v['embedded']for v in m[key]['libraries'].values()),'libraries',flush=True)
    t=os.getenv('SOLAR_CPU','wired2')
    require('94 passed; 0 failed;' in (H/'logs'/f'cpu-{t}.log').read_text(),'module tests')
    for name in ['day','dusk','tiny','ordinary','both','bad']:
        txt=(H/'logs'/f'smoke-{t}-{name}.log').read_text()
        require('1 passed; 0 failed;' in txt and ('frame table' in txt)==(name in ('day','dusk')),'smoke '+name)
        if name in ('day','dusk'):require('unmeasured: 0' in txt and 'complete: true' in txt,'incomplete proof')
    m.update(build=b,version=c.version(b),at=now(),authority=sha(auth),pin=sha(Y/'libraries223.json'),cpu=t)
    src=root/'source.sha256'
    if not src.exists():src.write_text(manifest(W))
    require(manifest(W)==src.read_text(),'inconsistent source')
    m['source']=sha(src)
    put(cert,m)
    print('audit ok',sha(cert),flush=True)
def install():
    with lock():
        data=load(cert)
        assert not (devroot/'receipt.json').exists()
        app=Path(data['ios']['path'])
        require(data['authority']==sha(auth) and tree(app)==data['ios']['tree'] and sha(root/'source.sha256')==data['source'],'package changed')
        require(manifest(W)==(root/'source.sha256').read_text(),'source changed')
        devroot.mkdir(exist_ok=True)
        attempt=devroot/('installation-'+stamp());attempt.mkdir()
        pair=confirm(prev,attempt/'before.json')
        c.validate_signing(pair[1]);require(c.host()['duo']()==pair,'device changed')
        log=attempt/'installer.log'
        print('Installing',prev,'->',b,now(),flush=True)
        with log.open('xb')as f:
            res=subprocess.run([sys.executable,'-Bu',c.AP/'install-duo.py','--install-only','--native-app',app,'--native-sha256',data['ios']['exe']],cwd=S,env=dict(os.environ,SKYARC_SIGNED_DIGEST='1'),stdout=f,stderr=subprocess.STDOUT,timeout=245)
        text=log.read_text(errors='replace')
        signed=re.search(r'^Signed executable SHA256 ([a-f0-9]{64})$',text,re.M)
        after=attempt/'after.json'
        require(confirm(b,after)==pair,'device changed')
        require(res.returncode==0 and signed and f'开发签名，准备更新到 {b}' in text and f'{prev} → {b}' in text,'installer receipt')
        receipt=dict(build=b,old=prev,at=now(),version=c.version(b),device=load(after),bundle=c.BUNDLE,verified=True,installer=sha(c.AP/'install-duo.py'),request=sha(auth),before=sha(attempt/'before.json'),after=sha(after),installation=str(attempt),log=sha(log),input_exe=data['ios']['exe'],signed_exe=signed.group(1),package=sha(cert))
        put(devroot/'receipt.json',receipt)
        print('verified',receipt['device']['app'],receipt['signed_exe'],flush=True)
def verified():
    receipt=load(devroot/'receipt.json')
    assert receipt['verified'] and receipt['build']==b and receipt['package']==sha(cert) and receipt['after']==sha(Path(receipt['installation'])/'after.json') and receipt['request']==sha(auth)
    return load(cert)
if __name__=='__main__':
    if sys.argv[1]=='audit':audit()
    elif sys.argv[1]=='install':install()
    elif sys.argv[1]=='park':
        with lock():
            verified()
            p=devroot/('ordinary-'+stamp());p.mkdir()
            c.park(b,p);confirm(b,p/'recheck.json')
            print('ordinary',b)
