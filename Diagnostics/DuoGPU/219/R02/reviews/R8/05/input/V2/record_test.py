"""Run the entire selected record AST, with an inert transport and synthetic inputs."""
import ast
import difflib
import io
import json
import runpy
import zlib
from types import SimpleNamespace as NS
import pins
import child_test
import file_test
from collector_profile import OWNERS, inspect_record, wiring

RUN='cpu6'
SEAL='0123456789abcdef'
STALE=b'Duo219 stale close_part V1 after close\n'

def scope(text):
    tree=ast.parse(text)
    names={'record','_i2_check','_i2_receipt','_i2_files','_v219_only','_v_prefix','barrier'}
    tree.body=[n for n in tree.body if isinstance(n,ast.FunctionDef) and
               (n.name.startswith('ledger_') or n.name in names)]
    env={}
    exec(compile(tree,'inert-collector','exec'),env)
    return env

def opts(rev,variant='VB'):
    return NS(mode='nora-stages',arm='VO',v3_proof=True,v3_hiz=variant=='VB',
              v3_merge=variant=='VM',v3_c03_revision=rev,period=1,quality=1,shot=None,
              full_mirror=False,mist_test=None,photo_weather=None)

def reject(f,*a,**kw):
    try: f(*a,**kw)
    except (ValueError,RuntimeError,TimeoutError,TypeError): return
    raise AssertionError('unexpected acceptance '+str(f))

def files(data,variant,period=1):
    data.mkdir()
    crc={}
    for name,header,row in [('flight','quality,period,status,present_s',f'1,{period},4,0'),
                             ('nora','serial,present_seen,displayed','{},1,0'),
                             ('route218','serial','{}')]:
        body=(header+'\n'+''.join(row.format(i)+'\n' for i in range(1,691))).encode()
        (data/(name+'.csv')).write_bytes(body)
        crc[name+'.csv']=f'{zlib.crc32(body):08x}'
    header='serial,arm,pages,compact,parents,draws,batches,candidates,tris,candidate_tris,uploads,parent_hash,a_hash,merged_hash,valid\n'
    (data/'v1.frames.csv').write_text(header+''.join(str(i)+',VO,'+'0,'*8+('0'*16+',')*4+'1\n' for i in range(1,691)))
    meta=dict(schema=1,quality=1,period=period,run=RUN,mode='nora-stages',rows=690,build='221',
              recovery=False,interrupted=False,files_crc32=crc,
              lab=dict(schema=1,seal_version=2,seal=SEAL,requested='VO',actual='VO',
                       partial='',build_scope='legacy',build_manifest='1'*64))
    (data/'nora219.json').write_text(json.dumps(meta))
    (data/'v3.seal').write_text(f'{variant},690,{RUN}\n')
    # Transport inventory only. Placeholder CSVs are not a V3 proof.
    for name in ['stages','v3.controls','v3.frames','v3.pages','v3.rows','v3.groups']+{
                 'VO':[],'VM':['v3.merge'],'VB':['v3.vb']}[variant]:
        (data/(name+'.csv')).write_bytes(b'fixture\n')
    return meta

def invoke(env,good,data,rev,*,poll=None,wait=0,initial=None,after=None,first=None,
           during=None,final=None,accept=False,copies=1,old=False,variant='VB',late_file=None):
    reads=iter([good if v is None else v for v in (first,during,final)])
    statuses=iter([initial,after,poll])
    events=[]
    class Transport:
        def __truediv__(self,key):
            assert key in ('data','launch.log')
            return data if key=='data' else self
        def open(self,mode):
            assert mode=='xb'
            return io.BytesIO()
        def read_bytes(self):
            events.append('read')
            return next(reads)
        def poll(self):
            events.append('poll')
            if poll==0 and late_file and events.count('poll')==3:
                late_file.write_bytes(b'changed after inventory')
            return next(statuses)
        def terminate(self): events.append('detach')
        def wait(self,timeout):
            assert timeout==15
            events.append('wait')
            if late_file: late_file.write_bytes(b'changed')
            if wait=='timeout': raise TimeoutError('synthetic timeout')
            return wait
        def copy(self,args,check):
            assert args[2:5]==['device','copy','from'] and check
            events.append('copy')
    t=Transport()
    def no_sleep(*args): raise AssertionError('unexpected incomplete receipt')
    env.update(BUNDLE='fixture',subprocess=NS(Popen=lambda *a,**kw:t,STDOUT=None,run=t.copy),
               time=NS(monotonic=lambda:1,sleep=no_sleep))
    try:
        result=env['record']('stub',t,RUN,opts(rev,variant))
    except (ValueError,RuntimeError,TimeoutError):
        if accept: raise
    else:
        assert accept, (poll,wait,events)
        assert old or (type(result) is int and result==0)
        assert events==['poll','read','copy','poll','read','poll']+(['detach','wait'] if poll is None else [])+['read'],events
    assert events.count('copy')==copies,events
    if copies and first is None and during is None and after is None:
        assert events.count('wait')==int(poll is None),events

def listed(good,data):
    # Counterfactual: never use this as a substitute for an actual device registration.
    prefix,body=good.split(b'Duo219 closed ')
    state=json.loads(body)
    for part in state['parts']:
        assert not part['artifacts']
        for file in sorted(data.glob(part['name'].lower()+'.*')):
            blob=file.read_bytes()
            part['artifacts'].append(dict(file=file.name,bytes=len(blob),crc32=f'{zlib.crc32(blob):08x}'))
    return prefix+b'Duo219 closed '+json.dumps(state).encode()+b'\n'

def exercise(folder,good,rev,owner,flight,text,env):
    data=folder/(owner+'-VB')
    meta=files(data,'VB')
    state=env['ledger_state'](good)
    verify=env['ledger_files']
    def check(): verify(data,opts(rev),RUN,SEAL,state)
    check()
    for value in [None,True,2.0,1,3,'2','absent']:
        lab=meta['lab'].copy()
        if value=='absent': del lab['seal_version']
        else: lab['seal_version']=value
        (data/'nora219.json').write_text(json.dumps(dict(meta,lab=lab)))
        reject(check)
    (data/'nora219.json').write_text(json.dumps(meta))
    for file in list(data.iterdir()):
        alt=file.with_name('omitted-'+file.name)
        file.rename(alt.parent.parent/alt.name)
        reject(check)
        (alt.parent.parent/alt.name).rename(file)
    for variant in ('VO','VM','VB'):
        dest=folder/(owner+'-'+variant) if variant!='VB' else data
        if dest!=data: files(dest,variant)
        for asked in ('VO','VM','VB'):
            args=(dest,opts(rev,asked),RUN,SEAL,state)
            if asked==variant: verify(*args)
            else: reject(verify,*args)
    for key in ['v3.merge.csv','unrelated.csv']:
        extra=data/key
        extra.write_bytes(b'extra\n')
        reject(check)
        extra.unlink()
    source=data/'v3.seal'
    for fault in [b'VB,690,other\n',b'VM,690,cpu6\n',b'VB,689,cpu6\n']:
        source.write_bytes(fault)
        reject(check)
    source.write_bytes(b'VB,690,cpu6\n')
    for wrong in [None,True,6.0,11-rev]:
        reject(verify,data,opts(wrong),RUN,SEAL,state)
        reject(env['ledger_receipt'],good,opts(wrong),RUN,1)
    reject(verify,data,opts(rev),RUN,'a'*16,state)
    for name in OWNERS.values():
        hook=runpy.run_path(str(pins.J/'receivers'/name))['after_flush']
        reject(hook,flight)
        reject(hook,text,c03=rev)
        for bad in [None,False,5.0,'6',7]: reject(hook,flight,c03=bad)
    reject(inspect_record,text.replace('console_status=proc.wait','proc.wait'),rev)
    reject(inspect_record,text,11-rev)
    def run(**kw): invoke(env,good,data,rev,**kw)
    run(poll=0,accept=True)
    run(initial=0,after=0,poll=0,accept=True)
    run(wait=0,accept=True)  # Historical R7 simulation, not evidence of natural exit.
    for bad in (1,-15,False,0.0):
        run(initial=bad,copies=0)
        run(after=bad)
        run(poll=bad)
        run(wait=bad)
    for bad in (None,'timeout'): run(wait=bad)
    run(first=good+STALE,copies=0)
    for bad in [good+STALE,good+b'V219 closed valid=true\n',good[:-1],b'replaced\n'+good]:
        run(during=bad)
        run(final=bad)
    run(late_file=source)
    source.write_bytes(b'VB,690,cpu6\n')
    check()
    print(owner,rev,'R7 historical record: simulated wait=0 nonrepresentative, two poll=0 cases, 28 failures rejected; 13 absent files, 6 wrong variants, 7 bad seal versions rejected')
    if owner=='V3':
        # Compare the generated patch against the actual handoff, not a guessed revision.
        nora=runpy.run_path(str(pins.J/'receivers/V3/host_hooks.py'))['forward']
        root=pins.HOST6/'I2/full/platform/Apple'
        before={n:(root/n).read_text() for n in ('duo-flight.py','duo-nora.py')}
        after={'duo-nora.py':nora(before['duo-nora.py'],before['duo-flight.py'])[0],'duo-flight.py':text}
        diff=[]
        for name in sorted(after):
            rel='platform/Apple/'+name
            diff.extend(difflib.unified_diff(before[name].splitlines(True),after[name].splitlines(True),
                                            fromfile='a/'+rel,tofile='b/'+rel))
        package=pins.J/'receivers/V3'/('c03-r7' if rev==6 else '')/'collector.patch'
        assert ''.join(diff).encode()==package.read_bytes()
        print('V3 delivered collector patch exact, protocol',rev)
    bound=file_test.exercise(good,listed,data,rev,opts,RUN,SEAL,reject)
    if folder.name=='C7-G5-registry':
        child_test.exercise(owner,env,bound,data,opts(rev),RUN,r8=False)
    if folder.name!='C6-off-registry':
        nora,plain,current=wiring(owner,c03=rev)
        if owner=='V3':
            patch8=pins.J/'owners8/V3'/('c03-r7' if rev==6 else '')/'collector.patch'
            expected=[]
            for name,value in [('duo-flight.py',current),('duo-nora.py',nora)]:
                rel='platform/Apple/'+name
                original=(pins.OPS/'I2/full'/rel).read_text()
                expected.extend(difflib.unified_diff(original.splitlines(True),value.splitlines(True),
                                                    fromfile='a/'+rel,tofile='b/'+rel))
            assert ''.join(expected).encode()==patch8.read_bytes()
            print('R8 V3 delivered collector patch exact, protocol',rev)
        now=scope(current)
        verify8=now['ledger_files']
        reject(verify8,data,opts(rev),RUN,SEAL,state)
        verify8(data,opts(rev),RUN,SEAL,now['ledger_state'](bound))
        invoke(now,good,data,rev,poll=0)
        invoke(now,bound,data,rev,poll=0,accept=True)
        invoke(now,bound,data,rev,wait=0)
        invoke(now,bound,data,rev,final=bound+STALE,poll=0)
        for path in [data/'stages.csv',data/'v3.rows.csv']:
            original=path.read_bytes()
            invoke(now,bound,data,rev,poll=0,late_file=path)
            path.write_bytes(original)
        day=folder/(owner+'-VB-day')
        files(day,'VB',period=0)
        file_test.daylight(day,listed(good,day),opts,rev,RUN,SEAL,reject)
        events=[]
        class Unreaped:
            def poll(self): return None
            def terminate(self): events.append('stop')
            def kill(self): events.append('kill')
            def wait(self,timeout):
                events.append('wait')
                raise TimeoutError('unreaped fixture')
        assert now['ledger_close_console'](Unreaped())==('cleanup_unreaped',None)
        assert events==['stop','wait','kill','wait']
        print(owner,rev,'R8 late V3 and I2 file changes rejected, unreaped timeout refused, day/dusk isolated')
        for bad in [False,0.0,1,-15]:
            invoke(now,bound,data,rev,initial=bad,copies=0)
            invoke(now,bound,data,rev,after=bad)
            invoke(now,bound,data,rev,poll=bad)
        for bad in (None,False,0.0,1,-15):
            invoke(now,bound,data,rev,wait=bad)
        for name in OWNERS.values():
            cook=runpy.run_path(str(pins.J/'owners8'/name))['after_flush']
            reject(cook,current,c03=rev)
            reject(cook,plain)
        print('R8',owner,rev,'empty actual registration, local wait=0, stale close and stacked collectors rejected')
        child_test.exercise(owner,now,bound,data,opts(rev),RUN,r8=True)
    if owner=='V3' and rev==6:
        i2=runpy.run_path(str(pins.J/'compat7/I2/ledger_patch.py'))['after_flush'](flight,c03=rev)
        reject(inspect_record,i2,rev)
        invoke(scope(i2),good,data,rev)
        invoke(scope(i2),bound,data,rev,wait=0,old=True,accept=True)
        for status in (1,-15,None,False):
            invoke(scope(i2),bound,data,rev,wait=status)
        print('R7 I2 raw wait gate rejects errors. No explicit final file recheck in this take: not selected.')
        legacy=runpy.run_path(str(pins.PEERS/'V3/host_hooks.py'))['after_flush'](flight,c03=rev)
        reject(inspect_record,legacy,rev)
        for status in (1,-15):
            invoke(scope(legacy),good,data,rev,wait=status,accept=True,old=True)
        print('R6 V3 defect reproduced in isolation: wait 1 and -15 accepted. R7 blocks both.')
