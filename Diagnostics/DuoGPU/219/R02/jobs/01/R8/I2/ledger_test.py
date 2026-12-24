"""CPU-only. All process, sleep, copy and clock calls are replaced."""
import json,runpy,subprocess,tempfile,zlib
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch as mock
import ledger_patch as lp
import ledger_guard as guard

HERE=lp.HERE
label='one-run'
seal='7'*16


def reject(fn,*args):
    try:
        fn(*args)
    except (ValueError,RuntimeError,TimeoutError,KeyError):
        return
    raise AssertionError('Unexpected acceptance')


def sample(arm,mode,proof):
    opts=SimpleNamespace(mode=mode,arm=arm,v3_proof=proof,photo_weather=0,period=1,quality=1,
                         full_mirror=False,shot=None,mist_test=None)
    start=f'Duo start mode={mode} run={label} legs=1\n'.encode()
    done=b'Duo done rows=690 interrupted=false\n'
    closed=b'V219 closed valid=true\n'
    parts=[dict(name=k,ok=True,artifacts=[]) for k in (['V1','V3'] if proof else ['V1'])]
    final=b'Duo219 closed '+json.dumps(dict(schema=2,lock='ok',missing=[],unexpected=[],duplicate=[],late=[],expected=[p['name'] for p in parts],registered=len(parts),parts=parts,
                    requested=arm,actual=arm,seal=seal,valid=True)).encode()+b'\n'
    return opts,start,done,closed,final


def trace(opts,start,done,closed,final):
    check=guard.ledger_receipt
    prefix=start+done
    both=prefix+closed
    ok=both+final
    assert check(prefix[:-1],opts,label,10)==(None,15)
    reject(check,prefix[:-1],opts,label,15,15)
    assert check(prefix,opts,label,10)==(None,15)
    assert check(both,opts,label,11,15)==(None,15)
    assert check(both,opts,label,11)==(None,16)
    assert check(ok[:-1]+b'\r',opts,label,14,15)==(None,15)
    assert check(ok,opts,label,14,15)[0]==seal
    assert check(ok,opts,label,14,15,True)[0]==seal
    assert guard.ledger_state(ok)['seal']==seal
    legacy=guard.ledger_state(ok)
    del legacy['unexpected']
    old=both+b'Duo219 closed '+json.dumps(legacy).encode()+b'\n'
    opts.v3_c03_revision=5
    assert check(old,opts,label,14,15)[0]==seal
    reject(check,ok,opts,label,14,15)
    opts.v3_c03_revision=6
    reject(check,old,opts,label,14,15)
    for suffix in (b'Duo219 stale close_part',b'Duo219 stale close_part x\n',b'Duo219 unbound {}\n',b'Duo start',b'V1 invalid'):
        reject(check,ok+suffix,opts,label,10,None,True)
    for key,value in [('unexpected',['unknown']),('unexpected',None),('bogus',[]),('schema',1),('lock','poisoned'),('late',['V1']),('missing',['V1']),('duplicate',['V3']),
                      ('expected',[]),('parts',[])]:
        state=dict(guard.ledger_state(ok),**{key:value})
        reject(check,both+b'Duo219 closed '+json.dumps(state).encode()+b'\n',opts,label,10,None,True)
    missing=dict(guard.ledger_state(ok),registered=0,missing=['V1'],parts=[],valid=False)
    reject(check,both+b'Duo219 closed '+json.dumps(missing).encode()+b'\n',opts,label,10,None,True)
    reject(check,ok+b'preamble Duo219 stale close_part V3\n',opts,label,10,None,True)
    reject(check,both,opts,label,10,None,True)
    assert check(ok.replace(b'\n',b'\r\n'),opts,label,14,15)[0]==seal
    for bad in [both+final+final,both+final+closed,prefix+final,closed+prefix+final,
                ok.replace(b'valid=true',b'valid=false'),ok.replace(b'690',b'689'),start+ok,
                ok.replace(b'one-run',b'wrong'),ok.replace(b'interrupted=false',b'interrupted=true'),
                ok.replace(b'"ok": true',b'"ok": false'),ok.replace(b'"V1"',b'"V4"'),
                ok.replace(b'"schema": 2',b'"schema": 1,"schema": 1'),ok+b'V3 INVALID x\n',
                ok.replace(b'valid=true\n',b'valid=true\r\r\n'),ok+b'Duo done']:
        reject(check,bad,opts,label,10)
    reject(check,both,opts,label,15,15)
    empty=b'Duo219 closed '+json.dumps(dict(schema=1,registered=0,parts=[],valid=True,
                       requested=opts.arm,actual=opts.arm,seal=seal)).encode()+b'\n'
    reject(check,both+empty,opts,label,10)
    reject(check,ok,opts,label,15,15)
    reject(check,ok.replace(b'legs=1',b'legs=5'),opts,label,14,15)
    reject(check,prefix,opts,label,10,None,True)
    reject(check,start,opts,label,11,15)
    if opts.v3_proof:
        reject(check,ok.replace(b'"V3"',b'"V1"'),opts,label,10)
        for key in ('expected','parts'):
            reversed_state=guard.ledger_state(ok)
            reversed_state[key].reverse()
            reject(check,both+b'Duo219 closed '+json.dumps(reversed_state).encode()+b'\n',opts,label,10)


def files(path,opts):
    path.mkdir()
    bodies={'flight':b'status,present_s\n'+690*b'4,1.0\n',
            'route218':('serial\n'+''.join(f'{i}\n' for i in range(1,691))).encode(),
            'nora':('serial,present_seen,displayed\n'+''.join(f'{i},1,1\n' for i in range(1,691))).encode()}
    hashes={}
    for k in ('flight','nora','route218'):
        body=bodies[k]
        name=k+'.csv'
        (path/name).write_bytes(body)
        hashes[name]=f'{zlib.crc32(body):08x}'
    if opts.mode=='nora-stages':
        (path/'stages.csv').write_bytes(body)
    else:
        for i in range(1,6):
            (path/f'Nora-{i:02}.png').write_bytes(b'fixture')
    meta=dict(run=label,mode=opts.mode,rows=690,interrupted=False,recovery=False,files_crc32=hashes,
              lab=dict(seal_version=2,build_manifest='4'*64,build_scope='strict',requested=opts.arm,actual=opts.arm,partial='',seal=seal))
    (path/'nora219.json').write_text(json.dumps(meta))
    header='serial,arm,pages,compact,parents,draws,batches,candidates,tris,candidate_tris,uploads,parent_hash,a_hash,merged_hash,valid\n'
    (path/'v1.frames.csv').write_text(header+''.join(f'{i},{opts.arm},'+8*'0,'+4*('0'*16+',')+'1\n' for i in range(1,691)))
    if opts.v3_proof:
        for k in ('controls','frames','pages','rows','groups'):
            (path/('v3.'+k+'.csv')).write_text('fixture\n')
        (path/'v3.seal').write_text(f'VO,690,{label}\n')
    reject(guard.ledger_files,path,opts,label,seal)
    # Registration permits reading. Without actual digests no copied part can pass.
    _,_,_,_,public=sample(opts.arm,opts.mode,opts.v3_proof)
    state=guard.ledger_state(public)
    reject(guard.ledger_files,path,opts,label,seal,state)
    for part in state['parts']:
        for f in path.glob(part['name'].lower()+'.*'):
            data=f.read_bytes()
            part['artifacts'].append(dict(file=f.name,bytes=len(data),crc32=f'{zlib.crc32(data):08x}'))
    guard.ledger_files(path,opts,label,seal,state)
    for part in state['parts']:
        first=part['artifacts'][0]
        first['bytes']+=1
        reject(guard.ledger_files,path,opts,label,seal,state)
        first['bytes']-=1
        first=part['artifacts'].pop()
        reject(guard.ledger_files,path,opts,label,seal,state)
        part['artifacts'].append(first)
    reject(guard.ledger_files,path,opts,label,'f'*16,state)
    for k,bad in [('flight',b'5,1.0'),('route218',b'689'),('nora',b'690,0,1')]:
        name=k+'.csv'
        raw=bodies[k]
        changed=raw.rsplit(b'\n',2)[0]+b'\n'+bad+b'\n'
        (path/name).write_bytes(changed)
        hashes[name]=f'{zlib.crc32(changed):08x}'
        (path/'nora219.json').write_text(json.dumps(meta))
        reject(guard.ledger_files,path,opts,label,seal,state)
        (path/name).write_bytes(raw)
        hashes[name]=f'{zlib.crc32(raw):08x}'
        (path/'nora219.json').write_text(json.dumps(meta))
    v1=path/'v1.frames.csv'
    original=v1.read_bytes()
    for slot,bad in ((2,'unknown'),(6,str(1<<32)),(9,'-1'),(10,'0'),(13,'g'*16)):
        lines=original.decode().splitlines()
        parts=lines[-1].split(',')
        parts[slot]=bad
        lines[-1]=','.join(parts)
        v1.write_text('\n'.join(lines)+'\n')
        data=v1.read_bytes()
        state['parts'][0]['artifacts'][0].update(bytes=len(data),crc32=f'{zlib.crc32(data):08x}')
        reject(guard.ledger_files,path,opts,label,seal,state)
    v1.write_bytes(original)
    state['parts'][0]['artifacts'][0].update(bytes=len(original),crc32=f'{zlib.crc32(original):08x}')
    guard.ledger_files(path,opts,label,seal,state)
    for name in ['flight.csv' ,'v1.frames.csv','v3.seal','v1.frames.csv.part','v3.invalid','extra.csv']:
        p=path/name
        old=p.read_bytes() if p.exists() else None
        p.write_bytes(b'bad')
        reject(guard.ledger_files,path,opts,label,seal,state)
        if old is None: p.unlink()
        else: p.write_bytes(old)


def host():
    base=(HERE/'full'/lp.FLIGHT).read_text()
    nora=(HERE/'duo-nora.py').read_text()
    g,v=[runpy.run_path(str(lp.D/'jobs'/k/'host_hooks.py')) for k in ('02/R5/G1','05/R6/V3')]
    reject(v['forward'],*g['forward'](nora,base))
    for gp,merge in [(False,True),(True,True),(False,False),(True,False)]:
        a,b=v['forward'](nora,base,merge=merge)
        if gp:
            a,b=g['forward'](a,b)
        compile(a,'duo-nora.py','exec')
        for rev in [5,6]:
            pinned=lp.after_flush(b,c03=rev)
            assert lp.transform(pinned,True,c03=rev)==b
        guarded=lp.after_flush(b)
        assert lp.transform(guarded,True)==b
        reject(lp.after_flush,guarded)
        reject(lp.after_flush,v['after_flush'](b))
        reject(v['after_flush'],guarded)
    opts,start,done,closed,final=sample('VO','nora-stages',True)
    prefix=start+done
    ok=prefix+closed+final
    with tempfile.TemporaryDirectory(dir=HERE/'tmp') as tmp,mock.object(lp,'D',Path(tmp)):
        root=Path(tmp)/'work/fixture'
        src=root/lp.FLIGHT
        src.parent.mkdir(parents=True)
        src.write_text(b)
        lp.apply(root)
        assert src.read_text()==guarded
        lp.revert(root)
        assert src.read_text()==b
        for code,logs,allowed in [(base,[],False),(guarded,[prefix,prefix+closed,ok,ok,ok],True),
                                  (guarded,[prefix,prefix],False),(guarded,[prefix+final],False),(guarded,[ok,ok+final],False)]:
            ctx=dict(__file__=str(src),__name__='mock')
            exec(code,ctx)
            order=[]
            def read(p):
                order.append('log')
                return logs.pop(0)
            with tempfile.TemporaryDirectory(dir=tmp) as dest,mock.object(Path,'read_bytes',read), \
                 mock.object(subprocess,'Popen') as proc,mock.object(subprocess,'run') as cp, \
                 mock('time.sleep'),mock('time.monotonic',side_effect=[0,0,1,1,7] if not allowed else [0]*9):
                proc.return_value.poll.return_value=None
                proc.return_value.wait.return_value=0
                cp.side_effect=lambda *a,**kw:order.append('copy')
                ctx['ledger_files']=lambda *a:order.append('files')
                args=('mock',Path(dest),label,opts)
                if allowed:
                    ctx['record'](*args)
                    assert order==['log']*3+['copy','log','files','log']
                else:
                    reject(ctx['record'],*args)
                    if order and 'copy' in order:
                        assert order==['log','copy','log']
                    else:
                        assert not cp.called
                    if code==base:
                        assert not proc.called


def published_files():
    """Generated host, validated file outputs. Only the process and transfer are fake."""
    flight=HERE/'ledger/full'/lp.FLIGHT
    ctx=dict(__file__=str(flight),__name__='mock')
    exec(flight.read_text(),ctx)
    opts,start,done,v,public=sample('VO','nora-stages',True)
    with tempfile.TemporaryDirectory(dir=HERE/'tmp') as tmp:
        folder=Path(tmp)
        source=folder/'source'
        files(source,opts)
        for fault in ('ok','empty','missing','changed','legacy','stale'):
            dest=folder/fault
            dest.mkdir()
            state=guard.ledger_state(public)
            if fault=='legacy': del state['unexpected']
            for part in state['parts']:
                if fault=='empty': continue
                for p in sorted(source.glob(part['name'].lower()+'.*')):
                    b=p.read_bytes()
                    part['artifacts'].append(dict(file=p.name,bytes=len(b),crc32=f'{zlib.crc32(b):08x}'))
            def spawn(*args,stdout,**kw):
                stdout.write(start+done+v+b'Duo219 closed '+json.dumps(state).encode()+b'\n')
                stdout.flush()
                class Logger:
                    def poll(self): return 0
                return Logger()
            def transfer(*args,**kw):
                target=dest/'data'
                target.mkdir()
                for p in source.iterdir():
                    if fault=='missing' and p.name=='v3.pages.csv': continue
                    raw=p.read_bytes()
                    if fault=='changed' and p.name=='v3.frames.csv': raw=b'X'+raw[1:]
                    (target/p.name).write_bytes(raw)
                if fault=='stale':
                    with (dest/'launch.log').open('ab') as f:
                        f.write(b'Duo219 stale expect_part name=x after close\n')
            with mock.object(subprocess,'Popen',side_effect=spawn),mock.object(subprocess,'run',side_effect=transfer) as cp, \
                    mock('time.sleep',side_effect=AssertionError),mock('time.monotonic',return_value=0):
                args=('mock',dest,label,opts)
                if fault=='ok': ctx['record'](*args)
                else: reject(ctx['record'],*args)
                assert cp.call_count==int(fault!='legacy')
        print('Generated record and ledger_files: valid published parts only. Empty, missing, mutated, wrong revision and late lines rejected.')


if __name__=='__main__':
    for mode in ('nora-stages','nora-photos'):
        for arm,proof in [('VS',False),('VO',False),('VO',True)]:
            if proof and mode!='nora-stages': continue
            args=sample(arm,mode,proof)
            trace(*args)
            with tempfile.TemporaryDirectory(dir=HERE/'tmp') as d:
                files(Path(d)/'data',args[0])
    host()
    published_files()
    print('Fixed VS/VO x stages/photos, VO proof, dual verdict, LF, no premature copy, missing/late/exit, replay changed, 690 rows, CRC, missing/empty/wrong part digests, tail, .part, G1/V3 forward and rollback OK. Mock I/O only.')
