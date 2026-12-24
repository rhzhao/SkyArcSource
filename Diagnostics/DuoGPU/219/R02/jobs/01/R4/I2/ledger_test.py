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
    start=f'Duo start mode={mode} run={label} legs=5\n'.encode()
    done=b'Duo done rows=690 interrupted=false\n'
    closed=b'V219 closed valid=true\n'
    parts=[dict(name=k,ok=True) for k in (['V1','V3'] if proof else ['V1'])]
    final=b'Duo219 closed '+json.dumps(dict(schema=1,registered=len(parts),parts=parts,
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
    assert check(ok.replace(b'\n',b'\r\n'),opts,label,14,15)[0]==seal
    for bad in [both+final+final,both+final+closed,prefix+final,closed+prefix+final,
                ok.replace(b'valid=true',b'valid=false'),ok.replace(b'690',b'689'),start+ok,
                ok.replace(b'one-run',b'wrong'),ok.replace(b'interrupted=false',b'interrupted=true'),
                ok.replace(b'"ok": true',b'"ok": false'),ok.replace(b'"V1"',b'"V4"'),
                ok.replace(b'"schema": 1',b'"schema": 1,"schema": 1'),ok+b'V3 INVALID x\n',
                ok.replace(b'valid=true\n',b'valid=true\r\r\n'),ok+b'Duo done']:
        reject(check,bad,opts,label,10)
    reject(check,both,opts,label,15,15)
    empty=b'Duo219 closed '+json.dumps(dict(schema=1,registered=0,parts=[],valid=True,
                       requested=opts.arm,actual=opts.arm,seal=seal)).encode()+b'\n'
    reject(check,both+empty,opts,label,10)
    reject(check,ok,opts,label,15,15)
    reject(check,prefix,opts,label,10,None,True)
    reject(check,start,opts,label,11,15)
    if opts.v3_proof:
        reject(check,ok.replace(b'"V3"',b'"V1"'),opts,label,10)


def files(path,opts):
    path.mkdir()
    body=b'a\n'*691
    hashes={}
    for k in ('flight','nora','route218'):
        name=k+'.csv'
        (path/name).write_bytes(body)
        hashes[name]=f'{zlib.crc32(body):08x}'
    meta=dict(run=label,mode=opts.mode,rows=690,interrupted=False,recovery=False,files_crc32=hashes,
              lab=dict(requested=opts.arm,actual=opts.arm,partial='',seal=seal))
    (path/'nora219.json').write_text(json.dumps(meta))
    header='serial,arm,pages,compact,parents,draws,batches,candidates,tris,candidate_tris,uploads,parent_hash,a_hash,merged_hash,valid\n'
    (path/'v1.frames.csv').write_text(header+''.join(f'{i},{opts.arm},'+12*'0,'+'1\n' for i in range(1,691)))
    if opts.v3_proof:
        for k in ('controls','frames','pages','rows','groups'):
            (path/('v3.'+k+'.csv')).write_text('fixture\n')
        (path/'v3.seal').write_text(f'VO,690,{label}\n')
    guard.ledger_files(path,opts,label,seal)
    reject(guard.ledger_files,path,opts,label,'f'*16)
    for name in ['flight.csv','v1.frames.csv','v3.seal','v1.frames.csv.part','v3.invalid']:
        p=path/name
        old=p.read_bytes() if p.exists() else None
        p.write_bytes(b'bad')
        reject(guard.ledger_files,path,opts,label,seal)
        if old is None: p.unlink()
        else: p.write_bytes(old)


def host():
    base=(HERE/'full'/lp.FLIGHT).read_text()
    nora=(HERE/'duo-nora.py').read_text()
    g,v=[runpy.run_path(str(lp.D/'jobs'/k/'host_hooks.py')) for k in ('02/R4/G1','05/R5/V3')]
    for first in [False,True]:
        a,b=g['forward'](nora,base) if first else (nora,base)
        a,b=v['forward'](a,b)
        compile(a,'duo-nora.py','exec')
        guarded=lp.after_flush(b)
        assert lp.transform(guarded,True)==b
        reject(lp.after_flush,guarded)
        reject(lp.after_flush,v['after_flush'](b))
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
        for code,logs,allowed in [(base,[],False),(guarded,[prefix,prefix+closed,ok,ok],True),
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
                cp.side_effect=lambda *a,**kw:order.append('copy')
                ctx['ledger_files']=lambda *a:order.append('files')
                args=('mock',Path(dest),label,opts)
                if allowed:
                    ctx['record'](*args)
                    assert order==['log']*3+['copy','log','files']
                else:
                    reject(ctx['record'],*args)
                    if order and 'copy' in order:
                        assert order==['log','copy','log']
                    else:
                        assert not cp.called
                    if code==base:
                        assert not proc.called


if __name__=='__main__':
    for mode in ('nora-stages','nora-photos'):
        for arm,proof in [('VS',False),('VO',False),('VO',True)]:
            if proof and mode!='nora-stages': continue
            args=sample(arm,mode,proof)
            trace(*args)
            with tempfile.TemporaryDirectory(dir=HERE/'tmp') as d:
                files(Path(d)/'data',args[0])
    host()
    print('Fixed VS/VO x stages/photos, VO proof, dual verdict, LF, no premature copy, missing/late/exit, replay changed, 690 rows, CRC, tail, .part, G1/V3 forward and rollback OK. Mock I/O only.')
