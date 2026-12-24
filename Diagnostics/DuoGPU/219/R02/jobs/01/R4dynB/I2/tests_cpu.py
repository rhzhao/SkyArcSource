"""Small synthetic checks under I2/tmp. No launch, renderer, timers or full-size images."""
import copy
import importlib.util
import json
from pathlib import Path
import math
import struct
import tempfile
import zlib

HERE = Path(__file__).resolve().parent
D = HERE.parents[3]
BASE = D / 'packages/dev221c/proof'
K = D / 'jobs/CORE/R4dyn'
C = D / 'jobs/01/R4dynB/C03'


def module(path):
    spec = importlib.util.spec_from_file_location('offline', path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


v = module(HERE / 'full/platform/Apple/duo-dynamic.py')
patch = module(HERE / 'patch.py')
assert __debug__
rejected = []


def reject(title, callback):
    try:
        callback()
    except (ValueError, KeyError, OSError, zlib.error, struct.error):
        rejected.append(title)
    else:
        raise AssertionError('accepted ' + title)


def compact(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(',', ':'), allow_nan=False)


def put(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(compact(value))


def test_patch(tmp):
    reject('app', lambda: patch.target(D / 'work/app'))
    reject('proof', lambda: patch.target(BASE/'src'))
    reject('outside', lambda: patch.target(tmp))
    patch.WORK = tmp / 'work'
    clone = patch.WORK / 'clone'
    for name in patch.ANCHORS:
        (clone/name).parent.mkdir(exist_ok=True, parents=True)
        (clone/name).write_bytes((BASE/'src'/name).read_bytes())
    assert patch.apply_hooks(clone) == []
    patch.apply(clone)
    dst = clone/patch.REL
    assert dst.read_bytes() == (HERE/'full'/patch.REL).read_bytes()
    reject('double apply', lambda: patch.apply(clone))
    backup = dst.read_bytes()
    dst.write_bytes(b'edited')
    reject('edited revert', lambda: patch.revert(clone))
    dst.write_bytes(backup)
    patch.revert(clone)
    assert not dst.exists()
    dst.symlink_to(clone/'platform/Apple/duo-nora.py')
    reject('linked target', lambda: patch.apply(clone))
    dst.unlink()
    (clone/'graphics/src/apple/route.rs').write_bytes(b'drift')
    reject('anchor drift', lambda: patch.apply(clone))
    print('patch: 221c anchors, apply/revert, path and collision guards')


def test_release():
    # In-memory package read stub. Use actual parent manifest and C03/C05 anchor edits.
    root = HERE / 'tmp/mock'
    archive = {}
    paths = {}
    old = (D/'work/mix-dev221c/src.sha256').read_bytes()
    manifest = v.manifest(old, v.PARENT)
    glue = module(C/'patch.py')
    world = module(K/'C05/dynamic/patch.py')
    source = {}
    for rel, before, after in glue._edits():
        text = source.get(rel, (BASE/'src'/rel).read_text())
        assert text.count(before) == 1
        source[rel] = text.replace(before, after, 1)
    for rel, changes in ((world.WORLD, world.WORLD_EDITS), (world.KOVIK, world.KOVIK_EDITS)):
        text = (BASE/'src'/rel).read_text()
        for before, after in changes:
            assert text.count(before) == 1
            text = text.replace(before, after, 1)
        source[rel] = text
        source[rel+'.c05r4.orig'] = (BASE/'src'/rel).read_text()
    source[glue.GLUE] = (C/'src/dyn219.rs').read_text()
    source[glue.EVID] = (K/'C01/dyn219_evidence.rs').read_text()
    source[world.REL] = (K/'C05/dynamic/dyn219.rs').read_text()
    proof = root / 'packages/mocked222/proof'
    for name, (old_word,new_word) in v.VERSIONS.items():
        raw = (BASE/'src'/name).read_bytes()
        archive[root/'packages/dev221c/proof/src'/name] = raw
        assert raw.count(old_word) == 1 and new_word not in raw
        changed = raw.replace(old_word,new_word,1)
        assert changed.replace(new_word,old_word,1) == raw
        v.version_bytes(name,raw,changed)
        reject(name+' repeated original',lambda:v.version_bytes(name,raw+old_word,changed))
        reject(name+' repeated new',lambda:v.version_bytes(name,raw,changed+new_word))
        reject(name+' missing version',lambda:v.version_bytes(name,raw,raw))
        reject(name+' extra newline',lambda:v.version_bytes(name,raw,changed+b'\n'))
        source[name] = changed.decode()
    for rel, content in source.items():
        paths[proof/'src'/rel] = content.encode()
        manifest[rel] = v.sha(content.encode())
    archive[root/'packages/dev221c/proof/valid.json'] = (BASE/'valid.json').read_bytes()
    archive[root/'work/mix-dev221c/src.sha256'] = old
    archive[root/'device/at-start.json'] = (D/'device/at-start.json').read_bytes()
    archive.update(paths)
    base = json.loads((BASE/'valid.json').read_bytes())
    exe = v.sha(b'synthetic receipt fixture')
    def seal():
        data = ''.join(f'{h}  {k}\n' for k,h in sorted(manifest.items())).encode()
        archive[root/'work/mix-mocked222/src.sha256'] = data
        record = dict(tag='mocked222', source=v.sha(data), build=222, libs=base['libs'],
                      ios=dict(exe=exe, plist=[v.BUNDLE+'.apple','0.10.32','222','SkyArcApple',['iPhoneOS']]))
        raw = compact(record).encode()
        archive[proof/'valid.json'] = raw
        archive[root/'device/build-222/receipt.json'] = compact(dict(verified=True, tag=record['tag'],
                build=222, new=222, version='0.10.32', bundle=v.BUNDLE, attest=v.sha(raw),
                source=record['source'], input_exe=exe, signed_exe=v.sha(b'mock signed'))).encode()
    seal()
    original = v.read
    try:
        v.read = archive.__getitem__
        cert = v.release(root)
        assert cert['versions'] == {k:manifest[k] for k in v.VERSIONS}
        expected = {line.split('  ')[1]:line[:64] for line in (HERE/'expected222.sha256').read_text().splitlines()}
        assert all(manifest[k]==h for k,h in expected.items()) and len(expected)==11
        for name in (*v.VERSIONS, glue.GLUE):
            path = proof/'src'/name
            real = paths[path]
            archive[path] = real+b' '
            manifest[name] = v.sha(archive[path])
            seal()
            reject('re-attested drift: '+name,lambda:v.release(root))
            archive[path] = real
            manifest[name] = v.sha(real)
            seal()
        for name in v.VERSIONS:
            h = manifest[name]
            manifest[name] = v.sha(archive[root/'packages/dev221c/proof/src'/name])
            seal()
            reject('omitted version: '+name,lambda:v.release(root))
            manifest[name] = h
            seal()
        intake = Path(v.__file__)
        archive[intake] = intake.read_bytes()
        host = 'platform/Apple/duo-dynamic.py'
        archive[proof/'src'/host] = archive[intake]
        manifest[host] = v.sha(archive[intake])
        seal()
        assert v.release(root)['versions'] == cert['versions']
        manifest.pop(host)
        seal()
        key = root/'device/at-start.json'
        real = archive[key]
        archive[key] = b'another unit'
        reject('swapped archive pin',lambda:v.release(root))
        archive[key] = real
        archive[proof/'src'/glue.GLUE] += b'drift'
        reject('stale source',lambda:v.release(root))
        archive.update(paths)
        manifest['graphics/src/apple/route.rs'] = exe
        seal()
        reject('unrelated source edit',lambda:v.release(root))
    finally:
        v.read = original
    print('release: mocked receipt, actual 221c manifest, 9 diagnostic sources + 2 exact substitutions OK')
    return cert


def revisions():
    raw = (K/'C05/evidence/real-test.log').read_text().splitlines()
    events = [json.loads(line.split('DYN219 ',1)[1]) for line in raw if 'DYN219 {' in line]
    result = {}
    for i in range(0, len(events), 7):
        group = events[i:i+7]
        mode = group[0]['mode']
        if group[-1]['ok']:
            v.revision(group,mode)
            result[mode] = group
        else:
            reject('C05 refusal '+mode,lambda:v.revision(group,mode))
    assert set(result) == set(v.MODES)
    print('revision: 8 archived C05 packet cases plus refusal records')
    return result


def independent(cert):
    # Genuine prior archives validate field order; none serves as a 222 capture.
    seen = set()
    for p in (D/'frames/b221/images').glob('*/*/data/nora219.json'):
        app = json.loads(p.read_bytes())
        arm = app['lab']['requested']
        if arm in ('A','F') and arm not in seen:
            v.libraries(app['lab'],cert,arm,2+app['period'])
            assert v.summary(app['lab']) in (p.parents[1]/'launch.log').read_text().splitlines()
            seen.add(arm)
    assert seen == {'A','F'}
    lines = [x for x in (K/'C01/samples/base.log').read_text().splitlines() if x.startswith('PUB219 ')]
    end = v.obj(lines[-1][7:])
    assert end['all'] == v.digest(x.encode() for x in lines[:-1])
    assert end['pub'] == v.digest(x.encode() for x in lines if v.obj(x[7:])['kind']=='content')
    assert struct.pack('<f',v.obj('{"x":-0}')['x']) == bytes.fromhex('00000080')
    assert v.SIZE == (2853,2007)
    print('independent: 221c archived A/F seals, C01 raw PUB219 digests, signed zero')


def camera_check():
    # Independent of the projection implementation: the surveyed target must be in
    # front, on-axis, 70 m away. The local right vector must move toward positive X.
    p = [-7780.,816.,4410.]
    for i in range(6):
        e0,e1,e2,yaw,pitch,*target = v.frozen(i)
        e = [v.f32(a-b) for a,b in zip([e0,e1,e2],p)]
        r = [v.f32(a-b) for a,b in zip(target,p)]
        m = v.projection(e,r)
        def clip(point):
            return [sum(m[4*j+k]*x for j,x in enumerate(point+[1.])) for k in range(4)]
        x,y,z,w = clip(r)
        assert 0 < z < w and abs(w-70)<.003 and abs(z/w-.55/70)<1e-6
        assert max(abs(x/w),abs(y/w)) < .00003
        assert clip([r[0]+math.cos(yaw),r[1],r[2]+math.sin(yaw)])[0] > 1.7
        assert clip([r[0],r[1]+1,r[2]])[1] > 2.4
        assert clip([2*a-b for a,b in zip(e,r)])[3] < 0
        print(v.IDS[i],v.LABELS[i],'NDC',*[round(a/w,8) for a in (x,y,z)],'right/up/behind OK')


def tile(i):
    # 2x2 non-rendered PNG byte streams exercise the parser without image assets.
    def block(tag, payload):
        return struct.pack('>I',len(payload))+tag+payload+struct.pack('>I',zlib.crc32(tag+payload))
    scan = (bytes([0])+bytes([i])*8)*2
    return (bytes.fromhex('89504e470d0a1a0a') + block(b'IHDR',struct.pack('>IIBBBBB',2,2,8,6,0,0,0))
            +block(b'IDAT',zlib.compress(scan))+block(b'IEND',b''))


def synth(path, cert, events, mode, q=1, p=1, arm='A'):
    data = path/'data'
    data.mkdir(parents=True)
    label = 'mock-'+path.name
    args = ['--duo','photos','--run',label,'--dynamic219',mode,'--experiment219',arm,
            '--quality',str(q),'--only-period',str(p)]
    meta = dict(run=label, mode='photos', build=222, weather=0, arm=arm, quality=q, period=p,
                args=args, lock=cert['lock'], ids=list(v.IDS))
    put(path/'run.json',meta)
    for side in ('before','after'):
        put(path/(side+'.json'),dict(app=v.APP,matched=True,transport='wired',devicePin=cert['pin'],
                                     product='iPhone19,4',os='mock',osBuild='mockOS'))
    lab = json.loads((D/'frames/b221/images/nora02/02-A-d1q1/data/nora219.json').read_bytes())['lab']
    group = dict(undo='base',reject='base',redo='move').get(mode,mode)
    if group != 'base':
        lab['content'] = v.sha(group.encode())[:16]
    if arm == 'F':
        lab.update(actual=arm,requested=arm)
        for name in v.LIBS[1:]:
            if lab['libs'][name]['loaded']:
                lab['libs'][name].update(origin=arm,sha256=cert['libs']['bench219']['F/'+name]['sha256'])
    lab['seal'] = v.generation(lab)
    library = 2+p if q == 1 else 1
    shader = lab['libs'][v.LIBS[library]]['sha256']
    log = [f'Duo start mode=photos run={label} legs=6',
           f'Duo219 arm={arm} requested={arm} libraries={arm} table=on',
           'SkyArc219 device '+lab['rt'], 'SkyArc A1 Metal hardware RT • 3245 triangles']
    pub, frames, frows, rrows = [], [], [v.FLIGHT], [v.ROUTE]
    def say(seq, event, **kwargs):
        log.append('DYN219 '+compact(dict(src='C03',seq=seq,case=mode,event=event,**kwargs)))
    def publish(kind, **kwargs):
        pub.append('PUB219 '+compact(dict(seq=len(pub),edit=mode,build=222,kind=kind,**kwargs)))
        log.append(pub[-1])
    say(0,'armed',shots=6,saves='untouched')
    say(1,'build_start')
    log.extend('DYN219 '+compact(x) for x in events[mode])
    say(2,'revision',ok=True,pages=1,views=list(v.IDS))
    publish('start',schema=2,regions=[dict(name=k) for k in ('old','near','far')])
    for ch in ('main','mirror','shadow','blas','material'):
        publish('content',ch=ch,what='triangles' if ch!='material' else 'table',
                regions={key:dict(n=1) for key in ('old','near','far')},all=v.digest([group.encode()]))
    for name,stride in [('city/lights',16),('city/street_trees',44)]:
        publish('content',ch='light',what='table',name=name,row=stride,bytes=stride,all=v.digest([group.encode()]))
    stamp = v.digest(x.encode() for x in pub[1:])
    for i,k in enumerate(v.LABELS):
        e = v.frozen(i)
        publish('view',name='site/'+k,all=v.digest(struct.pack('<f',z) for z in e[:3]+e[5:]))
    publish('gpu',ch='blas',name='city+terrain',what='triangles',bytes=3245)
    say(3,'built')
    log.append(v.summary(lab))
    origin = [-7780.,816.,4410.]
    for i, name in enumerate(v.FILES):
        payload = tile(i+1)
        (data/name).write_bytes(payload)
        world = v.frozen(i)
        target = list(world[5:])
        eye = [v.f32(x-y) for x,y in zip(world,origin)]
        vp = v.projection(eye,[v.f32(x-y) for x,y in zip(target,origin)])
        frame = dict(serial=i+1,row=i,image=v.IDS[i],name=v.LABELS[i],file=name,origin=origin,eye=eye,
                     target=target,vp=vp,camera=8,period=p,q=q,rt=True,fx=q==1,library=library,
                     resources=lab['resources'],content=lab['content'],seal=lab['seal'],mirror=False,
                     crc32=v.crc(payload))
        frames.append(frame)
        obs = {'rt':dict(s='yes',n=3245),'library':dict(s='yes',n=library),'mirror/planar':dict(s='no')}
        obs.update({'shadow/rt':dict(s='yes',n=3245),'shadow/district':dict(s='no'),
                    'shadow/district_drawn':dict(s='no'),'shadow/foliage':dict(s='yes',n=0),
                    'shadow/foliage_drawn':dict(s='no'),'shadow/aircraft':dict(s='yes',n=0),
                    'light/cars':dict(s='no'),'light/sun':dict(s='yes',n=0),
                    'light/avenues':dict(s='yes',n=1),'light/beacons':dict(s='yes',n=1),
                    'light/flame':dict(s='unknown'),'light/lightning':dict(s='unknown'),
                    'fx':dict(s='yes',n=0) if q==1 else dict(s='no')})
        seen = {ch:{k:[0,1] for k in ('old','near','far')} for ch in ('main','shadow','blas')}
        publish('shot',image=i+1,serial=i,view=v.LABELS[i],crc32=v.crc(payload),in_frustum=seen,
                pose=v.digest(struct.pack('<f',x) for x in vp+eye),pose_floats=19,uniform_floats=192,
                uniforms=v.digest([b'abcd']*192),pub=stamp,obs=obs)
        say(4+i,'shot',**frame)
        f = dict.fromkeys(v.FLIGHT.split(','),'0')
        w,h = (1536,1081) if q==1 else v.SIZE
        scene = ('掠海进场','南部半岛','城区拉升','湖畔滚转','北城回航','低密度住宅')[i]
        f.update(id=v.IDS[i][-2:],period=p,quality=q,rt=1,fx=int(q==1),status=4,t=2,x=-7780,y=816,
                 z=4410,w=w,h=h,out_w=v.SIZE[0],out_h=v.SIZE[1],scene=scene,gpu_start_s=i+1,gpu_end_s=i+1.5)
        frows.append(','.join(map(str,f.values())))
        r = dict.fromkeys(v.ROUTE.split(','),'0')
        r.update(serial=i+1,arm=arm,library=library,requested=arm,actual=arm,library_sha256=shader,
                 library_origin=arm,resources=lab['resources'])
        rrows.append(','.join(map(str,r.values())))
    app = dict(schema=1,run=label,mode=mode,period=p,q=q,build=222,version='0.10.32',bundle_build='222',model='unavailable',
               os='unavailable',gpu='unavailable',lab=lab,frames=frames)
    put(data/'dynamic219.json',app)
    log.append('DYNPHOTO219 '+compact(dict(run=label,mode=mode,period=p,q=q,seal=lab['seal'],
               rows=6,crc32=v.crc((data/'dynamic219.json').read_bytes()))))
    publish('end',pub=stamp,shots=6,lines=len(pub),content=7,all=v.digest(x.encode() for x in pub))
    say(10,'sealed',why='six DYN photos written')
    log.append('Duo done rows=6 interrupted=false')
    (path/'launch.log').write_bytes(('\r\n'.join(log)+'\r\n').encode())
    (data/'flight.csv').write_text('\n'.join(frows))
    (data/'route218.csv').write_text('\n'.join(rrows))
    return v.intake(path,cert)


def test_intake(tmp,cert,events):
    reject('wrong full dimensions',lambda:v.png(tile(1)))
    # Only the imported test instance uses this scale. Production has no override.
    v.SIZE = (2,2)
    reports = [synth(tmp/m,cert,events,m) for m in v.MODES]
    assert v.cohort(reports)['intake'] == 'accepted'
    assert reports[0]['c01_missing'] == {}
    for p,q,arm in [(0,1,'F'),(1,2,'A'),(0,2,'F')]:
        r = synth(tmp/f'{p}{q}{arm}',cert,events,'base',q,p,arm)
        assert r['q']==q and r['period']==p and r['arm']==arm
    print('intake: synthetic 2x2 records, eight modes and both qualities/periods/arms')
    root = tmp/'base'
    def edited(rel,transform):
        f = root/rel
        old = f.read_bytes()
        try:
            altered = transform(old)
            assert altered != old,rel
            f.write_bytes(altered)
            reject(rel,lambda:v.intake(root,cert))
        finally:
            f.write_bytes(old)
    def replace(rel,s,t):
        edited(rel,lambda b:b.replace(s.encode(),t.encode(),1))
    replace('data/dynamic219.json','"version":"0.10.32"','"version":"unavailable"')
    replace('data/dynamic219.json','"bundle_build":"222"','"bundle_build":"221"')
    replace('data/dynamic219.json','"bundle_build":"222"','"bundle_build":222')
    replace('run.json','--dynamic219','--motion')
    replace('run.json','"photos"','"nora-photos"')
    replace('run.json','"arm":"A"','"arm":"GP"')
    replace('run.json','"period":1','"period":0')
    replace('run.json','"quality":1','"quality":2')
    replace('run.json','"build":222','"build":221')
    replace('run.json','"weather":0','"weather":0,"weather":0')
    replace('run.json','"args":[','"args":["--duo","photos",')
    replace('before.json',cert['pin'],'0'*64)
    replace('after.json','"matched":true','"matched":false')
    replace('launch.log','"event":"armed"','"event":"ignored"')
    replace('launch.log','"image":1','"image":5')
    replace('launch.log','"view":"old_front"','"view":"old_back"')
    replace('launch.log','"kind":"end"','"kind":"missing"')
    replace('launch.log','active=true','active=false')
    replace('launch.log','"seq":0','"seq":1')
    replace('launch.log','3245 triangles','3246 triangles')
    replace('launch.log','Duo219 arm=A','Duo219 arm=F')
    replace('launch.log','interrupted=false','interrupted=true')
    edited('launch.log',lambda b:b+b)
    edited('data/flight.csv',lambda b:b+b'\nshort')
    replace('data/route218.csv',reports[0]['frames'][0]['library_sha256'],'0'*64)
    replace('data/dynamic219.json','"q":1','"q":2')
    replace('data/dynamic219.json','"period":1','"period":0')
    replace('data/dynamic219.json','"rt":true','"rt":false')
    replace('data/dynamic219.json','"fx":true','"fx":false')
    edited('data/DYN-01.png',lambda b:b[:-1])
    edited('data/DYN-02.png',lambda b:b+b'trailing')
    edited('data/DYN-03.png',lambda b:tile(2))
    edited('data/DYN-04.png',lambda b:b[:30]+bytes([b[30]^1])+b[31:])
    (root/'data/01.png').write_bytes(tile(1))
    reject('ordinary photo',lambda:v.intake(root,cert))
    (root/'data/01.png').unlink()
    f=root/'data/DYN-06.png'
    f.rename(tmp/'missing')
    reject('missing photo',lambda:v.intake(root,cert))
    f.symlink_to(tmp/'missing')
    reject('linked photo',lambda:v.intake(root,cert))
    f.unlink()
    (tmp/'missing').rename(f)
    report=reports[0]
    obs = report['frames'][0]['states']
    def check(states):
        v.states(0,states,3245,{'light/beacons':1,'light/avenues':1},report['frames'][0])
    for key in obs:
        bad = copy.deepcopy(obs)
        bad.pop(key)
        reject('missing '+key,lambda:check(bad))
        if obs[key]['s'] != 'unknown':
            bad[key] = dict(s='unknown')
            reject('unknown '+key,lambda:check(bad))
    for key in ['shadow/rt','light/beacons','light/avenues','fx','library']:
        bad=copy.deepcopy(obs)
        bad[key]['n']+=1
        reject('wrong count '+key,lambda:check(bad))
    bad=copy.deepcopy(obs)
    bad['light/cars']=dict(s='yes',n=3)
    reject('non-night headlights',lambda:check(bad))
    bad=copy.deepcopy(obs)
    bad['shadow/district']=dict(s='yes',n=0)
    reject('stale shadow',lambda:check(bad))
    orig=(root/'launch.log').read_text().splitlines()
    def tamper(key,change):
        lines=[l for l in orig if l.startswith('PUB219 ')]
        for j,line in enumerate(lines):
            item=v.obj(line[7:])
            if item['kind']=='shot':
                change(item)
                lines[j]='PUB219 '+compact(item)
                break
        end=v.obj(lines[-1][7:])
        end['all']=v.digest(x.encode() for x in lines[:-1])
        lines[-1]='PUB219 '+compact(end)
        reject('resealed PUB219 '+key,lambda:v.publication(lines,'base',report['frames']))
    tamper('wrong label',lambda row:row.update(view='DYN-01'))
    tamper('wrong serial',lambda row:row.update(serial=1))
    tamper('missing lamp',lambda row:row['obs'].pop('light/beacons'))
    tamper('wrong AS count',lambda row:row['obs']['rt'].update(n=123))
    tamper('wrong frustum',lambda row:row['in_frustum']['main'].update(old=[0,2]))
    tamper('unobserved car',lambda row:row['obs'].update({'light/cars':dict(s='unknown')}))
    record=dict(run=report['run'],hashes=report['hashes'])
    put(root/'complete.json',record)
    assert v.intake(root,cert)['complete_checked']
    replace('complete.json',report['hashes']['before.json'],'3'*64)
    for key,value in [('run',report['run']),('mode',report['mode']),('devicePin','x'),
                      ('source','x'),('period',0),('q',2),('arm','F'),('signed_exe','x')]:
        bad=copy.deepcopy(reports[1])
        bad[key]=value
        reject('cohort '+key,lambda:v.cohort([report,bad]))
    bad=copy.deepcopy(reports[1])
    bad['frames'][0]['pose_sha256']='0'*64
    reject('cohort pose',lambda:v.cohort([report,bad]))
    bad=copy.deepcopy(reports[6])
    bad['lab']['content']='f'*16
    reject('redo differs from move',lambda:v.cohort([report,reports[2],bad]))
    bad=copy.deepcopy(reports[1])
    bad['publication_sha256']=report['publication_sha256']
    reject('stale publication',lambda:v.cohort([report,bad]))
    for k in ('eye','target','origin','vp'):
        bad=copy.deepcopy(report['frames'][0])
        bad[k][0]+=1
        shot=dict(pose=v.digest(struct.pack('<f',x) for x in bad['vp']+bad['eye']),pose_floats=19)
        reject('rehashed '+k,lambda:v.pose(0,events['base'][5]['views'][0],bad,shot))
    bad=copy.deepcopy(report['frames'][0])
    bad['vp'][3::4]=[-x for x in bad['vp'][3::4]]
    shot=dict(pose=v.digest(struct.pack('<f',x) for x in bad['vp']+bad['eye']),pose_floats=19)
    reject('negative clip.w',lambda:v.pose(0,events['base'][5]['views'][0],bad,shot))
    for field in ('post','content','rt','resources'):
        lab=copy.deepcopy(report['lab'])
        lab[field]='0'*len(lab[field])
        lab['seal']=v.generation(lab)
        reject('resealed '+field,lambda:v.libraries(lab,cert,'A',3))
    lab=copy.deepcopy(report['lab'])
    lab['libs']['clear_dusk']['sha256']='3'*64
    lab['seal']=v.generation(lab)
    reject('resealed library',lambda:v.libraries(lab,cert,'A',3))
    print('negative checks:',len(rejected),', '.join(sorted(set(rejected))))


if __name__ == '__main__':
    with tempfile.TemporaryDirectory(dir=HERE/'tmp') as tmp:
        test_patch(Path(tmp))
        cert=test_release()
        independent(cert)
        camera_check()
        test_intake(Path(tmp),cert,revisions())
    print('CPU fixtures only. No 222 package, device or image-quality conclusion.')
