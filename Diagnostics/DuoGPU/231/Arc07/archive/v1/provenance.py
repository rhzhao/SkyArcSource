"""One device. Explicit locally authorized builds. Never uninstall or change user defaults."""
from common import *
import mmap
P=Path(os.environ['P']); W=Path(os.environ['W']); H=Path(os.environ['H'])
AUTH=P/'device/authorization.md'
def version(n):
    return '0.10.33' if n==225 else f'0.10.{35+n-228}'
def source(n):
    return P/'work'/f'f{n}'
def snap(n):
    return P/'snapshots'/f'b{n}'
def current():
    assert not (P/'STOP').exists() or __name__!='__main__'
    n=230
    for b in (231,232):
        p=P/'device'/f'installed-{b}.json'
        if p.exists():
            x=load(p)
            require(x['old']==n and x['build']==b and x['verified'] and x['audit']==sha(snap(b)/'audit.json') and x['after']==sha(p.parent/f'readback-{b}.json'),'receipt')
            n=b
    return n
def spec(n):
    return load(snap(n)/'spec.json')
def verify_build(n,out):
    devs=tool('list','devices')['devices']
    d,u=host()['select_device'](devs)
    require(digest((d+u).encode())==load(BEFORE)['duo'],'wrong device')
    device=next(x for x in devs if x['identifier']==d)
    link=(device.get('connectionProperties') or device['properties']['connection'])['transportType']
    require(link =='wired','connection')
    result=tool('device','info','apps','--device',d,'--bundle-id',BUNDLE,'--include-default-apps')
    require(result['deviceIdentifier'] in (d,u) and len(result['apps'])==1,'app')
    app=result['apps'][0]
    require((app['bundleIdentifier'],app['version'],str(app['bundleVersion']))==(BUNDLE,version(n),str(n)),'wrong build')
    put(out,dict(at=now(),version=version(n),build=n,matched=True,connection=link,bundle=BUNDLE,pin=sha(BEFORE)))
    return d,link
def controls(n,sp):
    import shutil
    logs=P/'logs'
    files=[logs/f'{k}-b{n}.log' for k in ('ios','mac','cpu')]+[logs/f'link-{n}-{k}.log' for k in ('F',*sp['arms'])]
    if n==231:
        files.append(logs/'link-231-diag.log')
    for name,arch in [('ios','aarch64-apple-ios/'),('mac','')]:
        dest=logs/f'manifest-{name}-b{n}.txt'
        if not dest.is_file():
            key=digest((str(source(n).resolve())+'\n').encode())[:20]
            candidates=list((P/'target'/('native-'+key)).glob(arch+'release/build/sky-arc/*/out/lab219_manifest.txt'))
            require(candidates and len({sha(p) for p in candidates})==1,'ambiguous manifest')
            src=candidates[0]
            shutil.copyfile(src,dest)
        lines=dest.read_text().splitlines()
        require(lines[0]=='state on' and all(z.startswith(('A ','accept ')) and 'warn:' not in z and 'reject' not in z for z in lines[1:]),'manifest error')
        for lib,arms in sp['libs'].items():
            for arm,h in arms.items():
                require(lines.count(('' if arm=='A' else 'accept ')+f'{arm} {lib} {h}')==1,'manifest hash')
        for lib in ('apple','post'):
            require(lines.count('A '+lib+' '+sha(H/'baseline/A1'/(lib+'.metal')))==1,'A extra')
        files.append(dest)
    return {p.name:sha(p) for p in files}
def audit(n):
    cert=snap(n); root=P/'packages'/f'b{n}'
    sp=spec(n)
    require(sp['version']==version(n) and sp['build']==n,'source id')
    require((cert/'source.sha256').read_text()==manifest(source(n)),'source changed')
    require((H/'packages/b225/source.sha256').read_text()==manifest(W),'input changed')
    require(all(sha(P/p)==sig for p,sig in sp['scripts'].items()),'source generation script changed')
    paths={}
    if n==231:
        diag=(P/'logs/link-231-diag.log').read_text()
        require(set(sp['diag'])=={'FK','FRQ','FTW'},'diagnostic set')
        for key,h in sp['diag'].items():
            path=source(n)/'graphics/src/apple/diag231'/(key+'.metal')
            require(sha(path)==h and diag.count('diag231/'+key+'.metal facade_fs OK')==1,'PSO')
            paths['diag/'+key]=path
    for lib,arms in sp['libs'].items():
        for arm,sig in arms.items():
            base=H/'baseline/A1' if arm=='A' else source(n)/'graphics/src/apple/bench219'/arm
            file=base/(lib+'.metal')
            require(sha(file)==sig,'shader source')
            if arm not in ('F','A'):
                require((sig!=arms['F'])==(lib in ['daylight','clear_dusk']),'scope')
            paths[arm+'/'+lib]=file
    for k in ('apple','post'):paths['A/'+k]=H/'baseline/A1'/(k+'.metal')
    for arm in ['F',*sp['arms']]:
        log=(P/'logs'/f'link-{n}-{arm}.log').read_text()
        for k in sp['libs']:
            for frag in ('facade_fs','facade_clip_fs'):
                require(f'{arm}/{k}.metal {frag} OK' in log,'missing links')
    cpu=(P/'logs'/f'cpu-b{n}.log').read_text()
    require('test result: ok.' in cpu and '; 0 failed;' in cpu and 'normal_launch_cannot_override ... ok' in cpu and (n!=231 or 'nora_231_only ... ok' in cpu),'normal boot tests')
    data=dict(build=n,version=version(n),spec=sha(cert/'spec.json'),source=sha(cert/'source.sha256'),installer=sha(AP/'install-duo.py'),authority=sha(AUTH),at=now(),scripts=sp['scripts'])
    data['logs']=controls(n,sp)
    for key,plat in [('ios','iPhoneOS'),('mac','MacOSX')]:
        log=(P/'logs'/f'{key}-b{n}.log').read_text()
        require('Finished ' in log and 'Duo219 reject' not in log and not re.search('^error',log,re.M),'unsuccessful build')
        mac=key=='mac'
        app=root/plat/'SkyArc Apple.app'; c=app/'Contents' if mac else app
        exe=c/('MacOS/SkyArcApple' if mac else 'SkyArcApple')
        info=plistlib.loads((c/'Info.plist').read_bytes())
        require(all(info['CFBundle'+k]==v for k,v in [('Version',str(n)),('ShortVersionString',version(n)),('Identifier',BUNDLE+'.apple'),('SupportedPlatforms',[plat]),('Executable','SkyArcApple')]),'plist')
        if mac:subprocess.run(['codesign','--verify','--strict',app],check=True)
        deps=subprocess.check_output(['otool','-L',exe],text=True)
        require('libswift' not in deps.lower() and 'Metal.framework/' in deps,'dependencies')
        libs={}
        with exe.open('rb')as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ)as mm:
            for k,v in paths.items():
                found=mm.find(v.read_bytes())>=0
                require(found or (mac and k in ('A/night','A/nocturnal')),'exe lacks '+k)
                libs[k]=dict(sha=sha(v),found=found)
        data[key]=dict(app=str(app),tree=tree(app),exe=sha(exe),libs=libs,size=exe.stat().st_size)
        print(n,key,sha(exe)[:12],sum(v['found'] for v in libs.values()),len(paths))
    put(cert/'audit.json',data)
def install(n):
    require(AUTH.exists() and not (P/'STOP').exists() and not (P/'device/CRITICAL').exists(),'stopped')
    with (SCOPE/'exclusive.lock').open('r') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        cert=snap(n); root=P/'device'; c=load(cert/'audit.json'); old=current()
        require(n in (231,232) and old+1==n and len(list(root.glob('installed-*.json')))<2,'count/old')
        require(c['spec']==sha(cert/'spec.json') and (cert/'source.sha256').read_text()==manifest(source(n)) and c['source']==sha(cert/'source.sha256'),'mutated source')
        require(c['authority']==sha(AUTH) and c['installer']==sha(AP/'install-duo.py'),'authorization')
        require(controls(n,spec(n))==c['logs'],'build log changed')
        require(len(list(root.glob('submitted-*.json')))<2,'install limit')
        path=Path(c['ios']['app'])
        require(tree(path)==c['ios']['tree'],'app changes')
        gatefile=load(cert/'allow.json')
        require(gatefile['allow'] and gatefile['audit']==sha(cert/'audit.json') and gatefile['arms']==list(spec(n)['arms']) and all(sha(P/p)==h for p,h in gatefile['reviews'].items()) and len(gatefile['reviews'])>0,'review')
        require(gatefile['build']==n and gatefile['tools']=={k:sha(P/k) for k in gatefile['tools']} and 'collect.py' in gatefile['tools'] and 'provenance.py' in gatefile['tools'],'tools or build changed')
        require(time.time() < datetime.datetime.fromisoformat('2026-12-21T04:35:00-08:00').timestamp(),'build freeze ended')
        dest=root/('attempt-'+str(n)+'-'+stamp());dest.mkdir()
        pair=verify_build(old,dest/'before.json')
        d,u=host()['duo']()
        require(pair[0]==d,'device')
        validate_signing(u)
        log=dest/'installer.log'
        print('Installing',old,'->',n,now(),flush=True)
        put(root/f'submitted-{n}.json',dict(at=now(),prior=old,attempt=dest.name,build=n,exe=c['ios']['exe']))
        with log.open('xb')as f:
            res=subprocess.run([sys.executable,'-Bu',AP/'install-duo.py','--install-only','--native-app',path,'--native-sha256',c['ios']['exe']],cwd=S,env=dict(os.environ,SKYARC_SIGNED_DIGEST='1'),stdout=f,stderr=subprocess.STDOUT,timeout=245)
        raw=log.read_text(errors='replace')
        signed=re.search(r'^Signed executable SHA256 ([a-f0-9]{64})$',raw,re.M)
        require(res.returncode==0 and signed and f'开发签名，准备更新到 {n}' in raw and f'{old} → {n}' in raw,'installer receipt')
        after=dest/'after.json'
        require(verify_build(n,after)==pair,'device changed')
        put(root/('readback-'+str(n)+'.json'),load(after))
        put(root/('installed-'+str(n)+'.json'),dict(build=n,old=old,version=version(n),bundle=BUNDLE,verified=True,request=sha(AUTH),review=sha(cert/'allow.json'),before=sha(dest/'before.json'),after=sha(after),log=sha(log),input_exe=c['ios']['exe'],signed_exe=signed.group(1),audit=sha(cert/'audit.json'),at=now()))
        print('verified',current(),pair[1],version(n),signed.group(1)[:14])
if __name__=='__main__':
    cmd,b=sys.argv[1:];{'audit':audit,'install':install}[cmd](int(b))
