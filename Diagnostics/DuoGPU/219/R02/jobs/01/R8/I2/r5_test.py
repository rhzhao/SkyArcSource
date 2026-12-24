"""Isolated R5 negative controls. No live process, clock, capture or external output."""
from pathlib import Path
import json
import subprocess
import tempfile
from unittest.mock import patch as mock
import zlib
import binding as B
import ledger_patch as L
import ledger_test as LT
import map_replay as R
import map_test as T
import selftest as S

HERE=T.HERE
M=T.MAP
N=T.N
MAN=('state on\nscope strict\n'+''.join(f'A {name} {T.A1[name+".metal"]}\n' for name in (*N['LIBS'],'post'))).encode()


def reject(fn,*args):
    try:
        fn(*args)
    except (ValueError,KeyError,RuntimeError,OSError):
        return
    raise AssertionError('Accepted '+fn.__name__)


def fixed(d,arm='A',proof=False,fault=None,variant="VO"):
    meta,app,t=S.fixture('nora-stages',arm=arm)
    meta.update(build=223)
    app.update(build='223',interrupted=False,end_thermal=1,end_battery_state=2,end_low_power=0)
    lab=app['lab']
    lab.update(table='on',partial='',seal_version=2,content='1'*16,build_scope='strict',build_manifest=B.sha(MAN))
    lab['seal']=N['generation'](lab)
    if fault=='old':
        del lab['build_scope']
    for r,tr in zip(t['flight.csv'],t['nora.csv']):
        tr.update(displayed=str(int(float(r['present_s'])>0)),present_seen='1',in_flight='3')
    if fault in ('missing','zero'):
        t['flight.csv'][-1]['present_s']='-1' if fault=='missing' else '0'
        t['nora.csv'][-1].update(present_seen='0' if fault=='missing' else '1',displayed='0')
    data=d/'data'
    if arm!='A':
        opts,*_=LT.sample(arm,'nora-stages',proof)
        LT.files(data,opts)
        if proof:
            (data/'v3.seal').write_text(variant+',690,fixture\n')
            if variant!='VO':
                (data/('v3.vb.csv' if variant=='VB' else 'v3.merge.csv')).write_text('fixture\n')
    else:
        data.mkdir()
    for name,body in S.virtual(meta,app,t).items():
        ((d if name=='run.json' else data)/name).write_bytes(body)
    parts=[]
    for k in ([] if arm=='A' else ['V1','V3'] if proof else ['V1']):
        artifacts=[]
        for f in sorted(data.glob(k.lower()+'.*')):
            body=f.read_bytes()
            artifacts.append(dict(file=f.name,bytes=len(body),crc32=f'{zlib.crc32(body):08x}'))
        if fault=='crc':
            artifacts[0]['crc32']='00000000'
        parts.append(dict(name=k,ok=True,artifacts=[] if fault=='empty' else artifacts))
    state=dict(schema=2,valid=True,lock='ok',registered=len(parts),expected=[p['name'] for p in parts],
               missing=[],unexpected=[],duplicate=[],late=[],parts=parts,requested=arm,actual=arm,seal=lab['seal'])
    log='Duo start mode=nora-stages run=fixture legs=1\nDuo done rows=690 interrupted=false\n'
    if parts:
        log+='V219 closed valid=true\n'
    log+='Duo219 closed '+json.dumps(state)+'\n'
    (d/'launch.log').write_text(log)
    (d/'metrics.json').write_text(json.dumps(N['validate'](d)))
    if fault=='extra':
        (data/'stages.csv.part').write_bytes(b'unfinished')
    receipt={str(p.relative_to(d)):B.sha(p.read_bytes()) for p in d.rglob('*') if p.is_file()}
    (d/'complete.json').write_text(json.dumps(dict(run='fixture',hashes=receipt)))


def check_fixed(tmp,manifest):
    for arm,proof,fault in [('A',False,None),('VS',False,None),('VO',True,None),('VO',True,'crc'),
                            ('VS',False,'empty')]+[('A',False,k) for k in ('missing','zero','extra','old')]:
        with tempfile.TemporaryDirectory(dir=tmp) as p:
            d=Path(p)
            fixed(d,arm,proof,fault)
            args=(d,manifest,'strict','fixture',223,proof)
            if fault:
                reject(B.bind,*args)
                continue
            result=B.bind(*args)
            try: B.bind(*args,c03=5)
            except ValueError: pass
            else: raise AssertionError('Cross-revision binding')
            assert result['callbacks']==690 and result['acceptance'] is False and result['arm']==arm
            assert result['zero_serials'] and not result['all_displayed']
            reject(B.bind,d,manifest,'strict','fixture',223,not proof)
            (d/'launch.log').write_text('tampered')
            reject(B.bind,*args)
    for variant in ('VB','VM'):
        with tempfile.TemporaryDirectory(dir=tmp) as p:
            d=Path(p)
            fixed(d,'VO',True,variant=variant)
            args=(d,manifest,'strict','fixture',223,True)
            reject(B.bind,*args)
            reject(B.bind,*args,'VB' if variant=='VM' else 'VM')
            assert B.bind(*args,variant)['proof_variant']==variant
    print('Offline VO, VB, VM disjoint file sets and seals OK')
    print('Offline manifest + 690 callbacks A/VS/VO proof. Old fields, final zero, missing, partial, altered log, absent/wrong part CRC rejected')


def fixture(entry='flight'):
    meta,ev=T.fixture(2,entry=entry)
    if entry=='cold':
        ev[2].update(phase='read',bytes=11)
        ev.insert(3,dict(ev[2],phase='decode'))
        meta['run']='map-cold'
        for row in ev:
            row['run']=meta['run']
        T.identity(ev)
    meta['build']=ev[0]['build']=223
    lab=next(x['lab'] for x in ev if x['event']=='ready')
    lab.update(build_scope='strict',build_manifest=B.sha(MAN),resources='b7223c8befd5f07a',
               content='9000037dfb342b05',rt='name="Apple A20 Pro GPU" chip=mock apple9=true rt=true rt_render=true requested=true active=true reason="ok"')
    for item in lab['libs'].values():
        item['error']=''
    lab['seal']=N['generation'](lab)
    phases=next(x['detail']['phases'] for x in ev if x['event']=='load')
    phases[-2]['extra']='content='+lab['content']
    phases[-1]['extra']='res='+lab['resources']+' content='+lab['content']
    return meta,ev


def map_controls(tmp,manifest):
    for kind in ('ok','zero','late','dirty','partial','crc','mismatch','no-end','early','legacy','duplicate','unit'):
        meta,ev=fixture()
        if kind=='zero':
            ev[-3]['present_s']=0
            ev[-1]['stop']='unconfirmed'
            ev[-1]['handoff'].update(zero_present=1,confirmed=False)
        if kind=='late':
            ev[-3]['s']+=5
        if kind=='dirty':
            ev.insert(-4,dict(next(r for r in ev if r['event']=='request'),s=66.95))
            T.identity(ev)
        with tempfile.TemporaryDirectory(dir=tmp) as path:
            d=Path(path)
            sequence=[]
            def record(dev,m,root):
                assert not (root/'complete.json').exists()
                m['console']=dict(end=ev[-1]['stop'],exit_code=0,detached=False)
                sequence.append('record')
                text=T.log(ev)
                (root/'launch.log').write_text(text[:-10] if kind=='no-end' else text)
                return ev[-1]['stop'] if kind!='early' else 'console-exit'
            def copy(argv,check):
                assert check and sequence==['record'] and not (d/'complete.json').exists()
                assert argv[argv.index('--source')+1]=='Documents/SkyTrials/'+meta['run']
                assert argv[argv.index('--destination')+1]==str(d/'device')
                sequence.append('copy')
                T.device_pair(meta,ev,d)
                mark=d/'device'/M['COMMIT']
                if kind=='partial':
                    (mark.parent/'stale.part').touch()
                elif kind=='duplicate':
                    mark.write_text(mark.read_text().replace('{"schema"', '{"schema":2,"schema"'))
                elif kind in ('crc','legacy'):
                    state=json.loads(mark.read_text())
                    state.update({'schema':1} if kind=='legacy' else {'crc32':'00000000'})
                    mark.write_text(json.dumps(state))
                elif kind=='mismatch':
                    (d/'launch.log').write_text(T.log(ev).replace('66.27','66.28'))
            def unit():
                sequence.append('check')
                assert not (d/'complete.json').exists()
                return 'mock','different' if kind=='unit' else 'pin'
            with mock.dict(M['collect'].__globals__,record=record),mock.object(subprocess,'run',side_effect=copy):
                result=M['collect']({'duo':unit,'device_build':lambda _:223},'mock','pin',meta,d)
            if kind in ('no-end','early'):
                assert sequence==['record']
            if kind not in ('ok','zero','dirty','late'):
                assert not (d/'complete.json').exists() and result['status']=='incomplete',kind
                continue
            assert sequence==['record','copy','check'] and M['offline'](d)==result
            replay=R.replay(d)
            assert replay['acceptance'] is False and replay['export']['independent']['commit_verified'] is True
            args=(d,manifest,'strict',meta['run'],223)
            if kind!='ok':
                assert not replay['export']['qualified_source'] and not result['handoff_confirmed'],kind
                if kind=='late':
                    assert replay['callbacks'][-1]['presentation']=='positive_unbound'
                if kind=='zero':
                    assert replay['zero_present_map_serials']==[2] and result['zero_present']==['map-2']
                    assert replay['final_settled_display']=='unproven'
                reject(B.bind,*args)
                continue
            assert replay['export']['qualified_source'] and replay['final_settled_display']=='displayed',replay['issues']
            assert B.bind(*args)['callbacks']==3
            for extra in [('legacy',meta['run'],223),('strict','map-wrong',223),('strict',meta['run'],224)]:
                reject(B.bind,d,manifest,*extra)
            manifest.write_bytes(MAN+b'reject example\n')
            reject(B.bind,*args)
            manifest.write_bytes(MAN)
            (d/'device'/'part').touch()
            reject(M['offline'],d)
            (d/'device'/'part').unlink()
            (d/'device'/M['RAW']).write_bytes(b'broken')
            reject(R.replay,d)
    for key,value in [('drawable_id',-1),('epoch',2),('settle_epoch',1),('s',80.)]:
        m,e=fixture()
        e[-3][key]=value
        T.reject(m,e)
    for key in ('build_scope','build_manifest'):
        m,e=fixture()
        del next(x['lab'] for x in e if x['event']=='ready')[key]
        T.reject(m,e)
    m,e=fixture()
    del m['protocol']
    reject(T.analyze,m,e)
    print('Map end → pair → unit → closure. Synthetic independent replay and 12 collection paths. Wrong epoch/drawable, stale generation, legacy, partial, CRC and identity controls OK')


def exits(tmp):
    opts,start,done,close,public=LT.sample('VS','nora-stages',False)
    ok=start+done+close+public
    code=(HERE/'ledger/full'/L.FLIGHT).read_text()
    for status,raw,allow,copies in [([0],ok,True,1),([0],start+done+close,False,0),
                                    ([2],ok,False,0),([None,2],ok,False,1),([None,None,2],ok,False,1),
                                    ([None], [ok,ok,ok+b'Duo219 stale close_part V1\n'],False,1)]:
        ctx=dict(__file__=str(HERE/L.FLIGHT),__name__='mock')
        exec(code,ctx)
        ctx['ledger_files']=lambda *a:None
        with tempfile.TemporaryDirectory(dir=tmp) as p,mock.object(subprocess,'Popen') as pop, \
                mock.object(subprocess,'run') as cp,mock.object(Path,'read_bytes',side_effect=raw if isinstance(raw,list) else [raw]*3), \
                mock('time.sleep',side_effect=AssertionError),mock('time.monotonic',return_value=0):
            pop.return_value.poll.side_effect=status+[status[-1]]*3
            args=('mock',Path(p),LT.label,opts)
            if allow:
                ctx['record'](*args)
            else:
                reject(ctx['record'],*args)
            assert cp.call_count==copies
    for result in (None,-15,1,False,0):
        with tempfile.TemporaryDirectory(dir=tmp) as p,mock.object(subprocess,'Popen') as pop, \
                mock.object(subprocess,'run') as cp,mock.object(Path,'read_bytes',return_value=ok), \
                mock('time.sleep',side_effect=AssertionError),mock('time.monotonic',return_value=0):
            pop.return_value.poll.return_value=None
            pop.return_value.wait.return_value=result
            args=('mock',Path(p),LT.label,opts)
            if type(result) is int and result==0:
                ctx['record'](*args)
            else:
                reject(ctx['record'],*args)
            assert cp.call_count==1 and pop.return_value.wait.call_count==1
    print('Process exit with complete/partial seal, nonzero before/after copy, unknown/failed detach OK')


if __name__=='__main__':
    with tempfile.TemporaryDirectory(dir=HERE/'tmp') as p:
        path=Path(p)
        manifest=path/'lab219_manifest.txt'
        manifest.write_bytes(MAN)
        exits(path)
        map_controls(path,manifest)
        check_fixed(path,manifest)
