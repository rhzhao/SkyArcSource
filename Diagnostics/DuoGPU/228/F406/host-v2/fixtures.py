"""Isolated relabelled replays only. No hardware. Never use their timing as new evidence."""
import tempfile, shutil, contextlib, io, copy
from unittest.mock import patch
from common import *
import group as g
real=g.P
O=Path(os.environ['O'])
def write(path,item):
    path.write_text(json.dumps(item,ensure_ascii=False,indent=2))
def fail(fn,why):
    try:fn()
    except (AssertionError, ValueError, RuntimeError, KeyError) as exc:
        print('caught',why,str(exc))
        return
    raise AssertionError('missed '+why)
def change(root,t):
    d=load(root/'before.json')
    d['at']=datetime.datetime.fromtimestamp(t).astimezone().isoformat(timespec='milliseconds')
    write(root/'before.json',d)
    z=load(root/'checked.json')
    z['files']['before.json']=sha(root/'before.json')
    write(root/'checked.json',z)
def temp_meter(tag,source):
    origin,=(O/'device').glob(source+'-*')
    folder=g.P/'device'/(tag+'-fixture')
    shutil.copytree(origin,folder)
    z=load(folder/'checked.json')
    z['tag']=tag
    write(folder/'checked.json',z)
    return folder
def trial():
    global G,X
    jobs=g.P/'jobs/E2'
    jobs.mkdir(parents=True)
    shutil.copyfile(real/'jobs/E2/independent.py',jobs/'independent.py')
    (g.P/'results').mkdir(); (g.P/'device').mkdir()
    # Replay the old package clock records. No write to a real trial, no mock marked as a 228 flight.
    tag='fixture'; arms=list('AFFA')
    names=[tag+'-'+str(i)+'-'+a for i,a in enumerate(arms,1)]
    temp_meter(tag+'-begin','begin')
    temp_meter(tag+'-end','end')
    old=O/'runs'
    X={}
    for i,(n,a) in enumerate(zip(names,arms),1):
        ref='r3-'+str(i)+a
        temp_meter('pre-'+n,'pre-'+ref)
        shutil.copytree(old/ref,g.P/'runs'/n)
        x=load(O/'results'/(ref+'.json'))
        x['build']=225;x['name']=n
        X[n]=x
        e=g.recheck(n,x)
        put(g.P/'results'/(n+'.json'),x)
        put(g.P/'results'/(n+'-e2.json'),e)
    cert=g.P/'dummy'
    cert.mkdir()
    put(cert/'audit.json',dict(dummy=True))
    record=dict(tag=tag,build=225,arms=arms,names=names,period=0,runner=sha(Path(g.__file__)),cert=sha(cert/'audit.json'))
    ip=g.P/'results'/(tag+'-intent.json')
    put(ip,record)
    put(ip.with_suffix('.pin'),dict(sha=sha(ip)))
    with patch.object(g.prov,'snap',return_value=cert),patch.object(g.flight,'one',side_effect=lambda n:X[n]),patch.object(g,'receipt',return_value=None):
        # negative and boundary tests. Use real quick checks from before and after 227.
        name=names[1]; pre=g.P/'device'/('pre-'+name+'-fixture')
        t=g.timestamp(names[0],'after')
        change(pre,t+179.9)
        fail(lambda:g.score_group(tag),'179.9 gap')
        change(pre,t+180.1)
        write(ip,dict(record,period=1))
        fail(lambda:g.score_group(tag),'altered plan')
        write(ip,record)
        eb=g.P/'results'/(name+'-e2.json'); before=load(eb)
        write(eb,dict(before,ok=False))
        fail(lambda:g.score_group(tag),'E2 changed')
        write(eb,before)
        old_meter=g.meter
        with patch.object(g,'meter',side_effect=lambda q:dict(old_meter(q),seal=q)):
            fail(lambda:g.score_group(tag),'different meter')
        g.score_group(tag)
        g.score_group(tag)
        print('replay+180.1 ok')
        fake=g.P/'device'/'extra-01';fake.mkdir()
        for x in ('before.json','after.json'):shutil.copyfile(pre/x,fake/x)
        fail(lambda:g.score_group(tag),'interleaving')
    # synthetic scheduling, never installs or launches
    G=dict(same=True,issues=[],delta=dict(town=.3,dome=-.2,east=.2,route=.01))
    with patch.object(g.prov,'current',return_value=228),patch.object(g.prov,'snap',return_value=cert),patch.object(g.evidence,'snapcheck',return_value=None),patch.object(g,'certified',return_value={'arms':['FB','FR']}),patch.object(g.fixed,'checked',return_value={'battery':[3]}),patch.object(g.fixed,'diff',side_effect=lambda *args:G):
        def play(v):return g.lock_group('trial',4,0,v)
        play(['FR','F','F','FR'])
        fail(lambda:play(['FR','F','FR','F']),'order')
        fail(lambda:play(['FR','A','A','FR']),'no F')
        fail(lambda:play(['FS','F','F','FS']),'arm')
        G['same']=False
        fail(lambda:play(['FR','F','F','FR']),'images')
        G['same']=True;G['issues']=['drift']
        fail(lambda:play(['FR','F','F','FR']),'heat')
        G['issues']=[];G['delta']=dict.fromkeys(G['delta'],-.15)
        fail(lambda:play(['FR','F','F','FR']),'all slow')
        play(list('AFFA'));play(list('FFFF'))
        print('ABBA, same code and new multi-character labels ok')
    independent=runpy.run_path(str(jobs/'independent.py'))
    m=load(old/'r3-2F/data/nora219.json')
    m['build']='228'
    lab=m['lab']
    lab.update(requested='FR',actual='FR')
    for v in lab['libs'].values():
        if v['origin']=='F':v['origin']='FR'
    lab['seal']=independent['generation'](lab)
    assert independent['identity'](m,{})['requested']=='FR'
    lab['seal']='bad'
    fail(lambda:independent['identity'](m,{}),'E2 mixed')
with tempfile.TemporaryDirectory(dir=real/'tmp') as tmp:
    g.P=Path(tmp)
    trial()
print('group mock OK. No device calls.')
