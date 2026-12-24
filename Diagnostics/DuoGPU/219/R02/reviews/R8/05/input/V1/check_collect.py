"""Synthetic logs, counters and files only. Host I/O is replaced before any call."""
import ast
import hashlib
import io
import json
from pathlib import Path
import runpy
import sys
import tempfile
from types import SimpleNamespace
import zlib

from check_cpu import D, HERE, stub
import collector
import frames

I2=D/'reviews/R6/01/input/I2'
I27=D/'reviews/R7/01/input/I2'
FLIGHT=I27/'full/platform/Apple/duo-flight.py'
MODE='nora-stages'
RUN='cpu-test'
START=f'Duo start mode={MODE} run={RUN} legs=1\n'
DONE='Duo done rows=690 interrupted=false\n'
CLOSE='V219 closed valid=true\n'
SEAL='7'*16


def receipt(arm='VO',proof=True,**changes):
    names=['V1']+(['V3'] if proof else [])
    state=dict(schema=2,valid=True,lock='ok',registered=len(names),expected=names,
               missing=[],duplicate=[],late=[],parts=[dict(name=n,ok=True,artifacts=[]) for n in names],
               requested=arm,actual=arm,seal=SEAL)
    return 'Duo219 closed '+json.dumps(state|changes,separators=(',',':'))+'\n'


PUBLIC=receipt()
PREFIX=START+DONE+CLOSE
LOG=PREFIX+PUBLIC


def reject(call,*a,**kw):
    try:
        call(*a,**kw)
    except (ValueError,RuntimeError,TimeoutError,OSError):
        return
    raise AssertionError('unexpected acceptance '+str(call)+' '+repr(a)[:120])


def host_stub(text,steps,pulls,good,proof=True,statuses=(),wait_status=0,legacy=False,fail_files=None):
    # Extract only pure checks and the transformed record function. No real
    # imports of launch code, clock or subprocess enter the test namespace.
    tree=ast.parse(text)
    names={'ledger_close_console','ledger_inspect','ledger_snapshot','record','ledger_receipt','ledger_json','ledger_state','ledger_files',
           'ledger_variant','ledger_artifacts','_i2_check','_v219_only','_i2_files',
           '_v_prefix','_i2_receipt','ledger_revision','ledger_verdict','_v_prefix','_check_receipt'}
    tree.body=[f for f in tree.body if isinstance(f,ast.FunctionDef) and f.name in names]
    ticks=iter(range(50))
    snapshots=iter(x.encode() for x in steps)
    events=[]
    polls=iter(statuses)
    class Fake:
        def __truediv__(self,n): return self
        def open(self,mode):
            assert mode=='xb'
            return io.BytesIO()
        def read_bytes(self):
            events.append('read')
            return next(snapshots)
        def poll(self): return next(polls,None)
        def wait(self,timeout):
            events.append('wait')
            if wait_status in ('timeout','unreaped'):
                import subprocess
                if wait_status=='unreaped' or events.count('wait')==1:
                    raise subprocess.TimeoutExpired('local-test',timeout)
                return -9
            return wait_status
        def terminate(self): events.append('detach')
        def kill(self): events.append('kill')
    def fake_copy(*a,**kw): events.append('copy')
    class FakeProc:
        STDOUT=None
        @staticmethod
        def Popen(args,**kw):
            assert ('--v3-proof' in args)==proof
            return Fake()
        run=staticmethod(fake_copy)
    ctx=dict(BUNDLE='mock',time=SimpleNamespace(monotonic=ticks.__next__,sleep=lambda _:None),subprocess=FakeProc)
    exec(compile(tree,'offline-host-only','exec'),ctx)
    def fake_files(*args):
        events.append('files')
        if events.count('files')==fail_files:
            raise ValueError('missing signed data')
    ctx['ledger_files']=fake_files
    ctx['ledger_snapshot']=lambda *_: ('synthetic',)
    opts=SimpleNamespace(arm='VO',mode=MODE,v3_proof=proof,photo_weather=False,
                         full_mirror=False,mist_test=None,period=1,shot=None)
    call=ctx['record'] if good else lambda *a:reject(ctx['record'],*a)
    result=call('stub',Fake(),RUN,opts)
    assert events.count('copy')==pulls,events
    if good:
        expected=['read']*(len(steps)-2)+['copy','read','files']
        if not statuses or statuses[-1] is None: expected+=['detach','wait']
        expected+=['read']
        if not legacy:
            assert type(result) is int and result==0
            expected+=['files']
        assert events==expected,events
    assert next(snapshots,None) is None,events
    if 'def ledger_close_console(' in text:
        exitinfo=getattr(opts,'v1_console_exit',getattr(opts,'v3_console_exit',None))
        if wait_status in ('timeout','unreaped'):
            assert events.count('kill')==1 and events.count('wait')==2
            assert exitinfo==(('cleanup_kill',-9) if wait_status=='timeout' else ('cleanup_unreaped',None))
        elif 'detach' in events:
            assert exitinfo==('cleanup_terminate',wait_status) and not good
        elif good:
            assert exitinfo==('observed',0)


def test_gate():
    source=FLIGHT.read_text()
    assert frames.load_v3()['I2_SHA']==frames.I2_SHA
    reject(frames.load_v3,D/'reviews/R7/05/input/V3')
    print('R8 V3 verifier, inventory and host pinned. R7 verifier rejected.')
    raw=(I2/'duo-nora.py').read_bytes()
    assert hashlib.sha256(raw).hexdigest()==frames.I2_SHA
    assert FLIGHT.with_name('duo-nora.py').read_bytes()==raw
    peer=runpy.run_path(str(HERE.parent/'V3/host_hooks.py'))
    assert peer['PINS']['duo-nora.py']==frames.I2_SHA
    _,forward=peer['forward'](raw.decode(),source)
    text=collector.after_flush(forward,c03=5)
    assert collector.transform(text,True,c03=5)==forward
    assert text.count('def ledger_receipt(')==1
    reject(collector.after_flush,text,c03=5)
    reject(collector.after_flush,source.replace(' + 700',' + 701'),c03=5)
    joint=peer['after_flush'](forward,c03=5)
    reject(collector.after_flush,joint,c03=5)
    reject(peer['after_flush'],text,c03=5)
    raw_guard=runpy.run_path(str(I2/'ledger_guard.py'))
    raw_opts=SimpleNamespace(arm='VO',mode=MODE,v3_proof=True)
    import inspect
    for api in (collector.barrier,collector.after_flush,collector.transform,frames.preflight,frames.verify,
                peer['barrier'],peer['after_flush']):
        assert inspect.signature(api).parameters['c03'].default is inspect.Parameter.empty
    for api in (collector.ledger_receipt,peer['ledger_receipt']):
        reject(api,LOG.encode(),raw_opts,RUN,0)
        reject(api,b'',raw_opts,RUN,0)
    raw_opts.v3_c03_revision=5
    for step,tick,stop in [(START+DONE,3,None),(PREFIX,5,8),(LOG,7,8)]:
        raw_step=step.encode()
        actual=collector.ledger_receipt(raw_step,raw_opts,RUN,tick,stop)
        assert actual==raw_guard['ledger_receipt'](raw_step,raw_opts,RUN,tick,stop)
    faults=[
        (DONE+CLOSE+PUBLIC,0,None,False),(START+CLOSE+PUBLIC,0,None,False),
        (LOG.replace('690','689'),0,None,False),(LOG.replace('cpu-test','other'),0,None,False),
        (LOG.replace('nora-stages','nora-photos'),0,None,False),(LOG.replace('legs=1','legs=5'),0,None,False),
        (START+LOG,0,None,False),(LOG+DONE,0,None,False),(LOG+CLOSE,0,None,False),
        (LOG.replace('valid=true','valid=false'),0,None,False),
        (LOG.replace('interrupted=false','interrupted=true'),0,None,False),
        (START+DONE,8,8,False),(LOG,8,8,False),(LOG,2,8,False),
        (START+DONE,4,8,True),(START,4,8,False),(START,4,None,True),
        (LOG,float('nan'),None,False),(LOG,4,float('inf'),False),(LOG[:-1],2,None,True),
        (PREFIX,4,8,True),(PREFIX,8,8,False),(PREFIX+PUBLIC,9,8,False),
        (START+DONE+PUBLIC+CLOSE,0,None,False),(LOG+PUBLIC,0,None,False),
        (LOG+'Duo219 stale close_part name=V3 ok=true after close\n',0,None,False),
        (LOG.replace('"schema":2','"schema":2,"schema":2'),0,None,False),
        (LOG.replace('Duo219 closed','xDuo219 closed'),0,None,False),
        (LOG+'partial',0,None,False),(PREFIX+'Duo219 closed {}\n',0,None,False)]
    parts=collector.ledger_state(LOG.encode())['parts']
    for change in (dict(schema=True),dict(schema=3),dict(valid=False),dict(valid=1),
                   dict(lock='poisoned'),dict(missing=['V1']),dict(unexpected=['V2']),
                   dict(unexpected=None),dict(extra=[]),dict(duplicate=['V1']),dict(late=['V3']),
                   dict(registered=True),dict(registered=1),dict(expected=['V3','V1']),
                   dict(parts=parts[::-1]),dict(parts=[parts[0],parts[0]]),
                   dict(parts=[dict(parts[0],ok=False),parts[1]]),dict(parts=[parts[0]],registered=1),
                   dict(parts=[dict(parts[0],artifacts=[{}]),parts[1]]),
                   dict(seal='Z'*16),dict(actual='VS'),dict(requested='A')):
        faults.append((PREFIX+receipt(**change),0,None,False))
    for prefix in ('V3 INVALID','V1 invalid','V1 staging rejected','V1 receipt unavailable','V1 plan rejected',
                   'Duo capture allocation failed','Duo save error','Duo photo error','Duo219 stale',
                   'Metal submission error','Metal render target allocation failed'):
        faults.append((LOG+prefix+' forced\n',0,None,False))
    i2next=runpy.run_path(str(I2/'ledger_guard.py'))
    next_transform=runpy.run_path(str(I2/'ledger_patch.py'))['after_flush']
    for rev in (5,6):
        guarded=next_transform(forward,c03=rev)
        reject(collector.after_flush,guarded,c03=rev)
        reject(next_transform,collector.after_flush(forward,c03=rev),c03=rev)
    latest=runpy.run_path(str(I27/'ledger_patch.py'))
    for rev in (5,6):
        host=latest['transform'](forward,c03=rev)
        assert latest['transform'](host,True,c03=rev)==forward
        reject(collector.after_flush,host,c03=rev)
        reject(latest['after_flush'],collector.after_flush(forward,c03=rev),c03=rev)
    print('I2 R6/R7 and V1 guarded collectors reject stacking in either order. I2 R7 reversible.')
    def next_gate(text,mode,run,now,expires=None,exited=False,*,arm,proof=False,hiz=False,merge=False,c03=None):
        opts=SimpleNamespace(mode=mode,arm=arm,v3_proof=proof,v3_hiz=hiz,v3_merge=merge,v3_c03_revision=c03)
        seal,stop=i2next['ledger_receipt'](text.encode(),opts,run,now,expires,exited)
        return seal is not None,stop
    for gate in (collector.barrier,peer['barrier'],next_gate):
        def run(s,*a,**kw):
            return gate(s,MODE,RUN,*a,**({'arm':'VO','proof':True,'c03':5}|kw))
        for args in faults: reject(run,*args)
        assert run('',1)==(False,None) and run(START,2)==(False,None)
        assert run(START+DONE[:-1],3)==(False,8)
        assert run(START+DONE,3)==(False,8) and run(PREFIX,4,8)==(False,8)
        assert run(LOG[:-1],6,8)==(False,8)
        assert run(LOG,7,8)==(True,8)
        assert run(PREFIX+receipt(unexpected=[]),7,8,c03=6)==(True,8)
        assert run(LOG.replace('\n','\r\n'),7,8)==(True,8)
        assert run(PREFIX+receipt('VS',False),7,8,arm='VS',proof=False)==(True,8)
        assert run(PREFIX+receipt('VO',False),7,8,proof=False)==(True,8)
        reject(run,LOG,7,8,proof=False)
        reject(run,PREFIX+receipt('VO',False),7,8)
        reject(run,LOG,7,8,hiz=True,merge=True)
        reject(run,LOG,7,8,arm='VS')
        reject(run,LOG,7,8,proof=1)
        reject(run,LOG,7,8,arm='A')
        assert run(LOG,7,8,c03=5)==(True,8)
        assert run(PREFIX+receipt(unexpected=[]),7,8,c03=6)==(True,8)
        reject(run,LOG,7,8,c03=6)
        reject(run,PREFIX+receipt(unexpected=[]),7,8,c03=5)
        reject(run,LOG,7,8,c03=5.0)
        reject(run,PREFIX+receipt(unexpected=['V2']),7,8,c03=6)
        if gate is not next_gate:
            reject(run,LOG,7,8,c03=None)
            reject(run,LOG,7,8,c03=True)
    print('V1 R8, V3 R8 and R6 I2 agree on R5/R6 success, one fixed deadline, CRLF, split lines and',len(faults)+10,'faults each')
    print('I2 R6 prefix and completed receipts agree. I2 forward reversible. Mixed or repeated hooks rejected.')
    parents=D/'reviews/R6/05/input'
    old=runpy.run_path(str(parents/'V3/host_hooks.py'))
    old2=runpy.run_path(str(parents/'V2/cohort/V1/collector.py'))
    success=[START+DONE,PREFIX,LOG,LOG,LOG]
    for make in (old['after_flush'],old2['after_flush']):
        host_stub(make(forward,c03=5),success,1,True,wait_status=-15,legacy=True)
    assert old['barrier'](LOG,MODE,RUN,0,arm='VO',proof=True)[0]
    print('Reproduced frozen R6 V3 / V2-cohort V1 wait=-15 false accept and V3 unpinned acceptance.')
    for producer in ('V1/collector.py','V3/host_hooks.py'):
        frozen=runpy.run_path(str(D/'reviews/R7/05/input'/producer))
        host_stub(frozen['after_flush'](forward,c03=5),success,1,True)
    print('R7 poll=None -> terminate -> 0 was a non-representative positive. File check replaced only in loop tests.')
    for make in (collector.after_flush,peer['after_flush']):
        for bad in (7,5.0,None,True): reject(make,forward,c03=bad)
        for rev,ok,bad in [(5,LOG,PREFIX+receipt(unexpected=[])),(6,PREFIX+receipt(unexpected=[]),LOG)]:
            program=make(forward,c03=rev)
            stale=ok+'Duo219 stale close_part name=V1 ok=true after close\n'
            host_stub(program,[START+DONE,PREFIX,ok,ok,ok],1,True,statuses=(None,None,None,None,0))
            host_stub(program,[ok,ok,ok],1,True,statuses=(0,0,0))
            host_stub(program,[ok,ok,ok],1,True,statuses=(None,None,0))
            host_stub(program,[bad],0,False)
            host_stub(program,[PREFIX,PREFIX+receipt(valid=False)],0,False)
            host_stub(program,[PREFIX]*4,0,False)
            host_stub(program,[PREFIX,'dropped\n'+ok],0,False)
            host_stub(program,[ok,stale],1,False)
            for final in (stale,ok+PUBLIC,ok[:-1],ok+'Duo save error failed\n',ok+'V3 INVALID\n'):
                host_stub(program,[ok,ok,final],1,False,statuses=(None,None,0))
            for code in (-15,1,False,0.0):
                host_stub(program,[],0,False,statuses=(code,code))
                host_stub(program,[ok,ok],1,False,statuses=(None,code,code))
                host_stub(program,[ok,ok,ok],1,False,statuses=(None,None,code))
            for code in (0,-15,1,None,False,0.0):
                host_stub(program,[ok,ok,ok],1,False,wait_status=code)
            for mode in ('timeout','unreaped'):
                host_stub(program,[ok,ok,ok],1,False,wait_status=mode)
            host_stub(program,[ok,ok],1,False,fail_files=1)
            host_stub(program,[ok,ok,ok],1,False,fail_files=2,statuses=(None,None,0))
            print('R8','V1' if make is collector.after_flush else 'V3',rev,'full record incl finally, 3 observed accepts, 32 refusals. Both poll/wait, timeout and both file checks.')
    for rev,public in ((5,receipt('VO',False)),(6,receipt('VO',False,unexpected=[]))):
        whole=PREFIX+public
        plain=collector.after_flush(source,c03=rev)
        host_stub(plain,[START+DONE,PREFIX,whole,whole,whole],1,True,proof=False,statuses=(None,None,None,None,0))
    print('Standalone without V3 forwarding validates both revisions, unconditional automatic downgrade forbidden.')


def test_local(root,arm,mode,unprobed=False,quality=1,period=1):
    def preflight(run):
        return frames.preflight(run,unprobed=unprobed,c03=6)
    run=root/(arm+'-'+mode+('-plain' if unprobed else ''))
    data=run/'data'
    data.mkdir(parents=True)
    stub(data,arm,mode,'zero-display',quality,period)
    path=data/'nora219.json'
    app=json.loads(path.read_bytes())
    app.update(run=RUN,build='221',schema=1,period=period,quality=quality,recovery=False)
    app['lab'].update(content='8'*16,resources='9'*16,schema=1,seal=SEAL,seal_version=2,build_scope='strict',build_manifest='4'*64)
    path.write_text(json.dumps(app))
    base=dict(run=RUN,build=221,mode=mode,arm=arm,quality=quality,period=period,model='Arc07',
              library_sha256='synthetic',resources=None,weather=0,content=None)
    (run/'run.json').write_text(json.dumps(base))
    v3=arm=='VO' and mode==MODE and not unprobed
    log=PREFIX.replace(MODE,mode)+receipt(arm,v3,unexpected=[])
    (run/'launch.log').write_text(log)
    if mode==MODE: (data/'stages.csv').write_bytes(b'fixture\n')
    else:
        for i in range(1,6): (data/f'Nora-{i:02}.png').write_bytes(b'fixture')
    if v3:
        for label in ('controls','frames','pages','rows','groups'):
            (data/('v3.'+label+'.csv')).write_bytes(b'fixture\n')
    if v3: (data/'v3.seal').write_text('VO,690,'+RUN+'\n')
    table=[frames.HEADER]
    for i in range(1,691):
        active=int(i>39)
        proposed=active*int(arm=='VO')
        table.append(','.join(map(str,(i,arm,23,22,active,active,active,proposed,active,proposed,
                                        '1'*16,'2'*16,'3'*16,'3'*16,1))))
    (data/'v1.frames.csv').write_text('\n'.join(table)+'\n')
    names=[p for p in run.rglob('*') if p.is_file()]
    original={p:p.read_bytes() for p in names}
    def sign():
        sums={str(p.relative_to(run)):hashlib.sha256(p.read_bytes()).hexdigest() for p in names if p.exists()}
        (run/'complete.json').write_text(json.dumps(dict(run=RUN,hashes=sums)))
    sign()
    clean=preflight(run)
    assert clean==frames.preflight(run,unprobed=unprobed,c03=6)
    reject(frames.preflight,run,unprobed=unprobed,c03=5)
    assert clean[0]['empty_frames']==39 and clean[0]['slots']==651
    # Passing local preflight must not itself authorize a proof.
    try: frames.verify(run,FLIGHT,unprobed=unprobed,c03=6)
    except ValueError as exc: assert str(exc)=='missing terminal file binding',exc
    else: raise AssertionError('unbound verification')
    reject(frames.preflight,run,unprobed=unprobed,c03=None)
    guards=[collector.ledger_files,runpy.run_path(str(HERE.parent/'V3/host_hooks.py'))['guard']()['ledger_files']]
    for guard in guards:
        opts=SimpleNamespace(arm=arm,mode=mode,v3_proof=v3,v3_c03_revision=6)
        state=collector.ledger_state(log.encode())
        reject(guard,data,opts,RUN,SEAL,state)
        for slot in state['parts']:
            for f in sorted(data.glob(slot['name'].lower()+'.*')):
                raw=f.read_bytes()
                slot['artifacts'].append(dict(file=f.name,bytes=len(raw),crc32=f'{zlib.crc32(raw):08x}'))
        guard(data,opts,RUN,SEAL,state)
        for rev in (None,5,True):
            opts.v3_c03_revision=rev
            reject(guard,data,opts,RUN,SEAL,state)
        opts.v3_c03_revision=6
        for version in (None,1,2.0,True):
            edited=json.loads(original[path])
            if version is None: del edited['lab']['seal_version']
            else: edited['lab']['seal_version']=version
            path.write_text(json.dumps(edited))
            reject(guard,data,opts,RUN,SEAL,state)
        path.write_bytes(original[path])
        for f in list(data.iterdir()):
            detached=run/'detached-file'
            f.rename(detached)
            try: reject(guard,data,opts,RUN,SEAL,state)
            finally: detached.rename(f)
    n=0
    def corrupt(p,raw,redo=True):
        nonlocal n
        old=p.read_bytes()
        p.write_bytes(raw)
        if redo: sign()
        reject(preflight,run)
        p.write_bytes(old)
        sign()
        n+=1
    for k in ('stages.csv' if mode==MODE else 'Nora-01.png', 'v3.controls.csv' if v3 else 'v1.frames.csv'):
        idx=run/'complete.json'
        rec=json.loads(idx.read_text())
        del rec['hashes']['data/'+k]
        idx.write_text(json.dumps(rec))
        reject(preflight,run)
        sign()
        n+=1
    console=run/'launch.log'
    def item(name):
        raw=original[data/name]
        return dict(file=name,bytes=len(raw),crc32=f'{zlib.crc32(raw):08x}')
    part=dict(name='V1',ok=True,artifacts=[item('v1.frames.csv')])
    extras=[dict(name='V3',ok=True,artifacts=[item(f.name) for f in sorted(data.glob('v3.*'))])] if v3 else []
    def annotated(p):
        return (PREFIX.replace(MODE,mode)+receipt(arm,v3,unexpected=[],parts=[p]+extras)).encode()
    console.write_bytes(annotated(part))
    sign()
    bound=preflight(run)
    assert not clean[0]['artifact_bound'] and bound[0]['artifact_bound']
    assert bound==(clean[0]|{'artifact_bound':True},*clean[1:])
    reject(frames.verify,run,FLIGHT,unprobed=unprobed,c03=6)
    actual=runpy.run_path(str(I27/'ledger_guard.py'))
    for rev in (5,6):
        opts=SimpleNamespace(mode=mode,arm=arm,v3_proof=v3,v3_c03_revision=rev,quality=quality,period=period)
        for use_files in (True,False):
            parts=[part]+extras if use_files else [dict(row,artifacts=[]) for row in [part]+extras]
            state=collector.ledger_state((PREFIX.replace(MODE,mode)+receipt(arm,v3,parts=parts,
                                         **({'unexpected':[]} if rev==6 else {}))).encode())
            if not use_files:
                for gate in guards+[actual['ledger_files']]: reject(gate,data,opts,RUN,SEAL,state)
                continue
            actual['ledger_files'](data,opts,RUN,SEAL,state)
            for slot in state['parts']:
                files=slot['artifacts']
                slot['artifacts']=[]
                for gate in guards+[actual['ledger_files']]: reject(gate,data,opts,RUN,SEAL,state)
                slot['artifacts']=files
                for entry in files:
                    crc=entry['crc32']
                    entry['crc32']=f'{int(crc,16)^1:08x}'
                    for gate in (actual['ledger_files'],collector.ledger_files):
                        reject(gate,data,opts,RUN,SEAL,state)
                    entry['crc32']=crc
    if v3:
        sealfile=data/'v3.seal'
        for variant,extra in [('VB','vb'),('VM','merge')]:
            variant_file=data/f'v3.{extra}.csv'
            variant_file.write_bytes(b'fixture\n')
            sealfile.write_text(f'{variant},690,{RUN}\n')
            def current(f):
                raw=f.read_bytes()
                return dict(file=f.name,bytes=len(raw),crc32=f'{zlib.crc32(raw):08x}')
            opts=SimpleNamespace(arm=arm,mode=mode,v3_proof=True,v3_c03_revision=6,
                                 v3_hiz=variant=='VB',v3_merge=variant=='VM')
            declared=[part,dict(name='V3',ok=True,artifacts=[current(f) for f in sorted(data.glob('v3.*'))])]
            state=collector.ledger_state(receipt(arm,True,unexpected=[],parts=declared).encode())
            for gate in guards+[actual['ledger_files']]:
                gate(data,opts,RUN,SEAL,state)
                reject(gate,data,opts,RUN,SEAL,collector.ledger_state(annotated(part)))
                detached=run/'wrong-variant'
                variant_file.rename(detached)
                try: reject(gate,data,opts,RUN,SEAL,state)
                finally: detached.rename(variant_file)
            variant_file.unlink()
            sealfile.write_bytes(original[sealfile])
        print('VM and VB exact auxiliary inventories, stale lists and missing variant rejected by V1/V3/I2 R7')
    console.write_bytes(original[console])
    sign()
    for edit in ({'bytes':1},{'crc32':'notcrc32'},{'crc32':'00000000'},{'file':'v3.seal'}):
        entry=part['artifacts'][0]
        assert any(entry[k]!=v for k,v in edit.items())
        corrupt(console,annotated(dict(part,artifacts=[entry|edit])))
    corrupt(console,original[console]+b'extra\n',False)
    corrupt(console,original[console][:-len(CLOSE)])
    corrupt(console,original[console][:-1])
    corrupt(console,original[console]+CLOSE.encode())
    corrupt(run/'run.json',json.dumps(dict(base,recovery=True)).encode())
    corrupt(path,json.dumps(dict(app,lab=dict(app['lab'],requested='A'))).encode())
    corrupt(path,json.dumps(dict(app,files_crc32=dict(app['files_crc32'],**{'nora.csv':'bad'}))).encode())
    corrupt(console,PREFIX.replace(MODE,mode).encode())
    corrupt(console,log.replace(SEAL,'0'*16).encode())
    for change in (dict(seal='0'*16),dict(seal_version=1),dict(seal_version=2.0),dict(build_manifest='x'),dict(build_scope='unknown')):
        corrupt(path,json.dumps(dict(app,lab=app['lab']|change)).encode())
    for change in (dict(build='222'),dict(quality=3-quality),dict(period=1-period)):
        corrupt(path,json.dumps(app|change).encode())
    corrupt(path,original[path].replace(b'"schema": 1',b'"schema": 1, "schema": 1'))
    for file in ('flight.csv','route218.csv','nora.csv','v1.frames.csv'):
        p=data/file
        corrupt(p,original[p][:-1])
    if v3:
        seal=data/'v3.seal'
        corrupt(seal,b'VB,690,cpu-test\n')
        corrupt(seal,b'VO,690,wrong\n')
        seal.rename(run/'detached')
        sign()
        reject(preflight,run)
        (run/'detached').rename(seal)
        sign()
        n+=1
    for name in ('v1.frames.csv.part','v3.seal.part','v3.invalid'):
        p=data/name
        p.touch()
        reject(preflight,run)
        p.unlink()
        n+=1
    for p in (run/'run.json',run/'launch.log',data/'nora.csv'):
        other=p.with_suffix('.foreign')
        p.rename(other)
        p.symlink_to(other)
        reject(preflight,run)
        p.unlink()
        other.rename(p)
        n+=1
    # Mutate the last row even after recomputing outer hashes and inner CRC.
    for file,field,bad in [('flight.csv','status','3'),('flight.csv','gpu_start_s','nan'),
                           ('flight.csv','period',str(1-period)),('flight.csv','quality',str(3-quality)),
                           ('nora.csv','present_seen','0'),('nora.csv','submit_s','1'),
                           ('nora.csv','displayed','1'),('nora.csv','id','9'),
                           ('route218.csv','charged','10'),('route218.csv','library_origin','F'),
                           ('route218.csv','serial','1'),('route218.csv','actual','A'),
                           ('v1.frames.csv','uploads','0'*16),('v1.frames.csv','merged_hash','0'*16),
                           ('v1.frames.csv','valid','0'),('v1.frames.csv','tris','01')]:
        p=data/file
        lines=original[p].decode().splitlines()
        last=lines[-1].split(',')
        last[lines[0].split(',').index(field)]=bad
        lines[-1]=','.join(last)
        raw=('\n'.join(lines)+'\n').encode()
        p.write_bytes(raw)
        if file!='v1.frames.csv':
            edited=json.loads(original[path])
            edited['files_crc32'][file]=f'{zlib.crc32(raw):08x}'
            path.write_text(json.dumps(edited))
        sign()
        reject(preflight,run)
        p.write_bytes(original[p])
        path.write_bytes(original[path])
        sign()
        n+=1
    assert clean==preflight(run)
    print(arm,mode,'q'+str(quality),'p'+str(period),'proof' if v3 else 'unprobed','synthetic local preflight, rejected',n,'mutations including 16 recomputed final rows')
    reject(frames.compare,clean,bound)
    return bound


if __name__=='__main__':
    if not __debug__ or not sys.dont_write_bytecode: raise SystemExit('python3 -B check_collect.py')
    test_gate()
    root=Path(tempfile.mkdtemp(dir=HERE/'tmp',prefix='host-'))
    clean=test_local(root,'VS',MODE)
    other=test_local(root,'VO',MODE)
    frames.compare(clean,other)
    plain=test_local(root,'VO',MODE,True)
    reject(frames.compare,clean,plain)
    reject(frames.preflight,root/'VO-nora-stages-plain',c03=6)
    reject(frames.preflight,root/'VO-nora-stages',unprobed=True,c03=6)
    for key,bad in [('content','0'*16),('resources','1'*16),('c03_revision',5)]:
        old=other[0][key]
        other[0][key]=bad
        reject(frames.compare,clean,other)
        other[0][key]=old
    other[0]['build_manifest']='5'*64
    reject(frames.compare,clean,other)
    other[0]['build_manifest']='4'*64
    other[2]['period']=0
    reject(frames.compare,clean,other)
    test_local(root,'VS','nora-photos')
    test_local(root,'VO','nora-photos')
    native=root/'native'
    native.mkdir()
    first=test_local(native,'VS',MODE,quality=2,period=0)
    second=test_local(native,'VO',MODE,quality=2,period=0)
    frames.compare(first,second)
    reject(frames.compare,clean,second)
    print('I2 R7 real file gate: each version x 7 inventories accepts complete lists, rejects empty or wrong CRC per ledger. V1 unbound inspection only.')
    print('Synthetic pair agrees, cross-period rejected. No real I2/V3 proof consumed.')
