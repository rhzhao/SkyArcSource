"""Small CPU fixtures. All synthetic tag folders are disposable, never under real frames/."""
from collections import Counter
from pathlib import Path
from types import SimpleNamespace
from tempfile import TemporaryDirectory
from unittest.mock import patch
from copy import deepcopy
import json
import runpy
import struct
import zlib

HERE=Path(__file__).resolve().parent
g=SimpleNamespace(**runpy.run_path(str(HERE/'guard.py')))
v,c,fr=g.protocols()
proof=g.parent(v)
samples=g.C/'samples'
denied=[]


def blocked(label,call,contains=None):
    try:call()
    except (ValueError,RuntimeError,KeyError,OSError) as e:
        if contains: assert contains in str(e),(label,str(e),contains)
        denied.append(label)
    else:raise AssertionError(label)


def load(name):
    return c.load((samples/name).read_text(),name)


def c01_cases():
    counts=Counter()
    cases=v.obj(g.pinned(samples/'manifest.json','2906c063c7e63b6d6f03fe6dfd9e3c5d6cf9e74b17b81e34975b29fafa426dce'))['cases']
    base=load('base.log')
    for name,case in cases.items():
        report=c.compare(base,load(name),load(case["like"]) if "like" in case else None)
        assert report.verdict()==case['verdict'] and all(report.has(*item) for item in case['must']),name
        counts[report.verdict()]+=1
    print('C01 compare222 original fixtures (no images)',dict(counts))
    assert g.published(base)==g.published(load('undo.log'))==g.published(load('reject.log'))
    assert g.published(load('move.log'))==g.published(load('redo.log'))
    assert base[-1]['pub']!=load('undo.log')[-1]['pub']
    assert g.active(base)==[None]*6
    for row in base:
        if row['kind']=='content' and row['what']=='triangles':
            row['regions']['rest']['n']+=1
            break
    blocked('out-of-region residue',lambda:g.region_counts(base))
    stream=dict(kind='stream',ch='stream',name='active',pending=False,uploaded=[0,0],all=v.digest([b'x']))
    full=[r for row in base if row['kind']=='shot' for r in (row,dict(stream))]
    assert len(g.active(full))==6
    blocked('partial observed streams',lambda:g.active(full[:-1]))
    full[-1]['pending']=True
    blocked('pending stream',lambda:g.active(full))


def cohorts():
    # Reuse the frozen I2 generator for selectors, projection, state, CRC, CSV and its
    # tiny 2x2 PNG byte fixtures. No I2 test driver, real release, build or full-size images.
    text=g.pinned(g.I/'tests_cpu.py','76210162d5225d42296d7fcb04c7ba315d5fd23c51fb3396b97d90028c94f902').decode()
    script=text[text.index('def compact('):text.index('def test_patch(')]+text[text.index('def tile('):text.index('def test_intake(')]
    script=script.replace("label = 'mock-'+path.name","label = f'D222-{p}-{q}-{arm}-{mode}-'+v.sha(str(path).encode())[:14]")
    script=script.replace('    return v.intake(path,cert)','    return label')
    scope=dict(struct=struct,json=json,zlib=zlib,v=v,D=g.D)
    exec(compile(script,'I2 selected fixture functions','exec'),scope)
    events={}
    raw=g.pinned(g.D/'jobs/CORE/R4dyn/C05/evidence/real-test.log','5e6beed72f2bf90011ef5adbe6f7274ff3561aa18ee3f27b642db3c36cc65013')
    packets=[v.obj(line.split(b'DYN219 ',1)[1]) for line in raw.splitlines() if b'DYN219 {' in line]
    for i in range(0,len(packets),7):
        packet=packets[i:i+7]
        if packet[-1]['ok']:
            mode=packet[0]['mode']
            v.revision(packet,mode)
            events[mode]=packet
    assert set(events)==set(g.MODES)
    libs=v.obj(g.pinned(g.D/'packages/dev221c/proof/valid.json',g.LOCK))['libs']
    cert=dict(libs=libs,parent=libs,pin='f'*64,lock='a'*64,tag='synthetic',signed='e'*64,
              exe='c'*64,source='d'*64,versions={})
    return scope['synth'],events,cert


def put(path,obj):
    path.write_text(json.dumps(obj,separators=(',',':')))


def merge_pub(part,mode,events):
    # Toy geometry from C01, C05 recorded box locations, I2 synthetic cameras and headers.
    path=part/'launch.log'
    lines=path.read_text().splitlines()
    original=c.load('\n'.join(lines),mode)
    sample=load(mode+'.log')
    regions=[]
    for name,m,field in [('old','base','old_box'),('near','move','new_box'),('far','rebuild','new_box')]:
        box=events[m][2][field]
        regions.append(dict(name=name,lo=box[:3],hi=box[3:]))
    content=[x for x in sample if x['kind']=='content' and x['ch']!='light']
    content.extend(x for x in original if x['kind']=='content' and x['ch']=='light')
    # The I2 light table inputs are stable for both arms and every edit.
    for x in content:
        if x['ch']=='light': x['all']=v.digest([b'base'])
    before=[dict(original[0],regions=regions)]+content
    before.extend(x for x in sample if x['kind']=='expect')
    before.extend(dict(x,dims=[0,0]) if x['kind']=='gpu' else x for x in original if x['kind'] in ('view','gpu'))
    raw=[]
    def emit(x):
        x=dict(x,seq=len(raw),edit=mode,build=222)
        raw.append('PUB219 '+json.dumps(x,separators=(',',':')))
    for x in before:emit(x)
    stamp=c.seal(raw[1:1+len(content)])
    for x in original:
        if x['kind']!='shot':continue
        for ch,regions in x['in_frustum'].items():
            for zone in regions:
                total=sum(r['regions'][zone]['n'] for r in content if r['ch']==ch and r['what']=='triangles')
                regions[zone]=[total,total]
        emit(dict(x,pub=stamp))
    emit(dict(kind='end',pub=stamp,shots=6,lines=len(raw),content=len(content),all=c.seal(raw)))
    data=[x for x in lines if not x.startswith('PUB219 ')]
    data[-1:-1]=raw
    path.write_text('\n'.join(data)+'\n')


def tag(root,key,period,q,arm,modes,fixture):
    synth,events,cert=fixture
    folder=root/'frames/b222/dynamic'/key
    folder.mkdir(parents=True)
    put(folder/'plan.json',dict(build=222,period=period,quality=q,mode='photos',arm=arm,order=v.LABELS,
                                modes=modes,script=g.TAKE,lock=cert['lock']))
    put(folder/'park.json',dict(build=222,arguments=[],same_usb=True))
    hashes=[]
    for i,mode in enumerate(modes,1):
        part=folder/f'{i:02}-{mode}'
        label=synth(part,cert,events,mode,q,period,arm)
        merge_pub(part,mode,events)
        if i==1: (folder/'before.json').write_bytes((part/'before.json').read_bytes())
        files={str(f.relative_to(part)):g.sha(f.read_bytes()) for f in part.rglob('*') if f.is_file()}
        put(part/'complete.json',dict(run=label,hashes=files))
        hashes.append(g.sha((part/'complete.json').read_bytes()))
    put(folder/'finished.json',dict(runs=hashes))
    return folder


def mutate(path,fn,action,label,reason=None):
    data=path.read_bytes()
    x=v.obj(data)
    fn(x)
    put(path,x)
    try:blocked(label,action,reason)
    finally:path.write_bytes(data)


def suite(root):
    fixture=cohorts()
    cert=fixture[-1]
    requests={0:['dayEdits','dayBase','dayA'],1:['duskBase','duskEdits']}
    for key,p,q,arm,modes in [('dayBase',0,1,'F',['base']),('dayEdits',0,1,'F',g.MODES[1:][::-1]),
                              ('dayA',0,1,'A',g.MODES),('duskBase',1,2,'F',['base']),
                              ('duskEdits',1,2,'F',g.MODES[1:])]:
        tag(root,key,p,q,arm,modes,fixture)
    def release(d):
        assert d==root,'release must receive D itself'
        return cert
    def run(request=requests,deny=()):
        return g.Batch().consume(g.inspect_batch,request,proof,v,c,fr,deny)
    # Only test globals are substituted. Real CLI has no root, size, certificate or reader override.
    with patch.dict(g.tagdir.__globals__,D=root),patch.object(v,'release',release):
        result=run()
        day=result['periods']['day']['quality']['1']
        dusk=result['periods']['dusk']['quality']['2']
        assert result['status']=='INPUT_CHECKS_ONLY' and day['status']=='PAIRED_INPUTS_ONLY'
        assert len(day['c01'])==14 and len(dusk['c01'])==7 and dusk['status']=='F_RESTORATION_ONLY'
        assert all(not dif for item in (day,dusk) for links in item['png_byte_differences'].values() for dif in links.values())
        sample=day['groups']['F']['base']
        assert sample['tag']=='dayBase' and sample['resident']=='UNOBSERVED'
        print('Synthetic only: 5 tags, day q1 F+A, dusk q2 F, 24 runs, 144 tiny files, 21 C01 joins')
        print('Real I2 intake/cohort and C01 compare/frame; synthetic release and 2x2 size only')
        path=g.tagdir('dayBase')
        part=path/'01-base'
        edits=g.tagdir('dayEdits')
        day_only=lambda:run({0:requests[0][:2]})
        blocked('tag escape',lambda:run({0:['../dayBase']}))
        blocked('duplicate tag',lambda:run({0:['dayBase','DAYBASE']}))
        blocked('wrong period',lambda:run({0:requests[1]}),'period')
        blocked('missing base',lambda:run({0:['dayEdits']}),'eight modes')
        blocked('missing seven',lambda:run({0:['dayBase']}),'eight modes')
        blocked('A without F',lambda:run({0:['dayA']}),'missing F')
        alias=path.with_name('symlink')
        alias.symlink_to(path)
        blocked('linked tag',lambda:run({0:['symlink','dayEdits']}),'unsafe')
        copy=path.with_name('repeat')
        import shutil
        shutil.copytree(path,copy)
        blocked('two bases',lambda:run({0:['dayBase','repeat','dayEdits']}),'ambiguous')
        for k,z in [('script','f'*64),('build',221),('order',[]),('lock','e'*64),('quality',True),('modes',['base','base'])]:
            mutate(path/'plan.json',lambda x:x.update({k:z}),day_only,'plan '+k)
        mutate(path/'finished.json',lambda x:x.update(runs=[]),day_only,'finished')
        mutate(path/'park.json',lambda x:x.update(arguments=['--run']),day_only,'park')
        mutate(part/'complete.json',lambda x:x.update(run='forged'),day_only,'swapped receipt','hash mismatch')
        mutate(path/'before.json',lambda x:x.update(devicePin='c'*64),day_only,'tag identity')
        file=part/'data/DYN-03.png'
        raw=file.read_bytes()
        file.write_bytes(raw[:-1])
        try:blocked('truncated photo',day_only)
        finally:file.write_bytes(raw)
        (path/'finished.json').rename(path/'unfinished')
        try:blocked('absent finished',day_only)
        finally:(path/'unfinished').rename(path/'finished.json')
        for key in (sample['run'].upper(),sample['complete'],g.sha((part/'launch.log').read_bytes()),
                    g.sha((part/'data/dynamic219.json').read_bytes())):
            blocked('quarantined',lambda:run({0:requests[0][:2]},[key]))
        for key in ('scene','execution','frames','receipt','run','uploads'):
            broken=deepcopy(day['groups']['F'])
            broken['redo'][key]=broken['move'][key] if key in ('receipt','run') else 'drift'
            blocked('redo '+key,lambda:g.check_links(broken))
        broken=deepcopy(day['groups']['F'])
        broken['undo']['images'][2]='different'
        assert g.check_links(broken)['undo']==['DYN-03']
        denied_batch=g.Batch()
        blocked('initial failure',lambda:denied_batch.consume(lambda _:g.need(False,'rejected')))
        blocked('late retry',lambda:denied_batch.consume(lambda _:True))
        assert day_only()['status']=='INPUT_CHECKS_ONLY'
        assert run({0:requests[0][::-1]})['periods']['day']==result['periods']['day']
        # Mutation on the second release read tests the final multi-period recheck.
        seq=[]
        def changed(d):
            seq.append(d)
            return cert if len(seq)==1 else dict(cert,source='a'*64)
        with patch.object(v,'release',changed):
            blocked('new build mid-read',day_only,'release changed')
        assert seq==[root,root]
        seq.clear()
        def touched(d):
            seq.append(d)
            if len(seq)==2:file.write_bytes(raw[:-1])
            return cert
        try:
            with patch.object(v,'release',touched):
                blocked('late photo replacement',day_only,'changed during comparison')
        finally:file.write_bytes(raw)
        # CLI parsing and output only, still the synthetic root and certificate.
        from contextlib import redirect_stdout
        from io import StringIO
        import sys
        with patch.dict(g.main.__globals__,protocols=lambda:(v,c,fr),parent=lambda _:proof):
            with patch.object(sys,'argv',['guard.py','--day','dayEdits','--day','dayBase',
                                          '--dusk','duskBase','duskEdits']),redirect_stdout(StringIO()) as text:
                assert g.main()==0
            output=json.loads(text.getvalue())
            assert set(output['periods'])=={'day','dusk'} and not output['image_approval']
            assert [a['id'] for a in output['periods']['day']['quality']['1']['groups']['F']['redo']['views']]==list(v.IDS)
        # An intact receipt and a completely re-hashed failure log still cannot pass.
        idx=path/'finished.json'
        cover=part/'complete.json'
        console=part/'launch.log'
        keep=[(x,x.read_bytes()) for x in (idx,cover,console)]
        try:
            console.write_bytes(console.read_bytes()+b'Metal submission error\n')
            signed=v.obj(cover.read_bytes())
            signed['hashes']['launch.log']=v.sha(console.read_bytes())
            put(cover,signed)
            put(idx,dict(runs=[v.sha(cover.read_bytes())]))
            blocked('resealed failed run',day_only,'failed launch')
        finally:
            for x,y in keep:x.write_bytes(y)
        print('Tag order independent; joined CLI preserves DYN-01..06. Late mutations blocked.')


if __name__=='__main__':
    assert v.obj((HERE/'parent.json').read_bytes())['parent']==g.fingerprint(proof)
    c01_cases()
    assert v.SIZE==(2853,2007)
    (HERE/'tmp').mkdir(exist_ok=True)
    with TemporaryDirectory(dir=HERE/'tmp') as scratch,patch.object(v,'SIZE',(2,2)),patch.dict(v.intake.__globals__,SIZE=(2,2)):
        suite(Path(scratch))
    assert v.SIZE==(2853,2007)
    print('Blocked',len(denied),denied)
    print('No device, real release or measured 222 data. No approval.')
