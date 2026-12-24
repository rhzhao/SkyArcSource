"""Reconcile host checks, two signed updates and the patch replay without touching a device."""
from duo223 import *
import zlib
L=Path(os.environ['L'])
def confirm_host():
    require(b==225,'wrong version')
    tests=H/'tests';logs=H/'logs'
    recorded=load(L/'source/replayed.json')
    official=verified()
    for suffix,source in [('assembled',H/'assembled'),('input',inputs),('input',Path(os.environ['I'])),('source',W),('source',Path(recorded['location']))]:
        fp=L/f'source/{suffix}.sha256'
        require(sha(fp)==recorded['applied' if suffix=='source'else suffix]and fp.read_text()==manifest(source),'changed '+suffix)
    require(sha(L/'source/R31-to-225.patch')==recorded['patch'] and recorded['applied']==official['source'] and sha(cert)==recorded['bundle'],'source/input identity')
    require(manifest(H/'baseline/A1')==(H/'baseline/A1.sha256').read_text(),'baseline changed')
    require(official['pin']==sha(Y/'libraries223.json'),'libraries')
    for key,platform in [('ios','iPhoneOS'),('mac','MacOSX')]:
        bundle=check_bundle(platform)
        require(bundle==official[key],'bundle or library mismatch')
        require('Finished ' in(logs/f'{key}-b225.log').read_text(),'build status')
    points=tests/'mobile-f32x3.bin'
    xyz=points.read_bytes()
    require(sha(points)==(tests/'points.sha256').read_text().split()[0] and len(xyz)==3720158*36 and zlib.crc32(xyz)==0x8a730206,'fixture')
    for entry in (tests/'flight-analysis-before.sha256').read_text().splitlines():
        sig,name=entry.split('  ')
        require(sha(Z/name)==sig,'preflight text '+name)
    for name,subdirs in [('metal2',['S07','S07S']),('proofmetal225',['S07P'])]:
        lines=(logs/name).read_text().splitlines()
        require(len(lines)==3*len(subdirs),'metal count')
        for k in subdirs:
            for lib in ('hardware','daylight','clear_dusk'):
                ln=next(v for v in lines if v.endswith(f'/{k}/{lib}.metal compile ok 53 entry points'))
                f=Y/k/(lib+'.metal')
                require(sha(Path(ln.split(' compile ok ')[0]))==sha(f),'MSL mismatch')
    controls=[]
    for p in sorted(logs.glob('smoke-final225-*.log')):
        s=p.read_text();nm=p.stem.split('final225-')[1]
        require('1 passed; 0 failed;' in s,'smoke error')
        role='initial' if nm in ('day','dusk') else 'fault' if '-' in nm else 'off_or_refused'
        if role=='fault':
            require('S07_TEST injected' in s and 'Rejected(Budget)'in s and 'original hardware RT'in s,'fault not seen')
            if 'second' in nm:require('at_wait=true'in s,'no wait')
        require(('active snapshot='in s)==(role=='initial'),'wrong activation')
        controls.append(dict(name=nm,role=role,file=p.name,sha=sha(p)))
    require(len(controls)==24 and sum(v['role']=='fault' for v in controls)==18,'control groups')
    for name,num in [('cpu-final225',94),('flight-host225',31),('flight-metal225',3)]:
        s=(logs/(name+'.log')).read_text()
        require(f'test result: ok. {num} passed; 0 failed;'in s,'failed '+name)
    held=[];unique=set()
    for rev,before in [(223,222),(225,223)]:
        r=load(H/f'device/b{rev}/receipt.json')
        pkg=H/f'packages/b{rev}/audit.json'
        area=Path(r['installation'])
        check=load(pkg)
        require(r['verified']and r['build']==rev and r['old']==before and r['input_exe']==check['ios']['exe'] and r['package']==sha(pkg),'wrong installation')
        require(r['before']==sha(area/'before.json') and r['after']==sha(area/'after.json') and r['log']==sha(area/'installer.log') and r['signed_exe']in (area/'installer.log').read_text(),'installation hash')
        for phase,count in [('before',before),('after',rev)]:
            proof=load(area/(phase+'.json'))
            require(proof['matched'] and proof['transport']=='wired'and int(proof['app']['bundleVersion'])==count and proof['app']['bundleIdentifier']==c.BUNDLE,'device check')
            unique.add(proof['devicePin'])
            if phase=='after':require(proof==r['device'] and proof['app']['version']==r['version'],'mismatch')
        held.append(dict(replaces=before,installed=rev,version=r['version'],at=r['at'],product=proof['product'],os=proof['os'],osBuild=proof['osBuild'],verified=r['verified'],bundle=c.BUNDLE,source_sha=check['source'],input_sha=r['input_exe'],signed_sha=r['signed_exe'],audit_sha=r['package'],record=sha(H/f'device/b{rev}/receipt.json')))
    require(len(unique)==1,'wrong device')
    print('84 inputs verified, 824 files replayed, package identity and signed device receipts checked, 94 + 31 + 3 host tests and 24 controls, 9 Metal source validations')
    return {'host-checks':controls,'installations':held}
if __name__=='__main__':
    for k,rs in confirm_host().items():
        if 'export' in sys.argv:c.output(L/(k+'.csv'),rs)
