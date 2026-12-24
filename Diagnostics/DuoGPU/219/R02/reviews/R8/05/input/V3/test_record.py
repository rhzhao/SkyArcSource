"""Entire generated record(), including finally and the log context manager.
Only synthetic telemetry is read. Every external operation has a local double.
"""
import json, zlib, subprocess
from test_console import real_children
from types import SimpleNamespace
from unittest.mock import patch as mock
from test_host import after_flush, sources, trace
from host_hooks import guard, ledger_receipt


def make_record(version):
    text=after_flush(sources()[1],c03=version)
    start=text.index('def _v_prefix(')
    block=text[start:text.index('def main():',start)]
    assert block.count('def record(')==1
    assert block.count('cause,console_status=ledger_close_console(proc)')==1
    return compile(block,'full-record-fixture','exec')


def bound_trace(data, *, version=5, run='fixture', seal, proof=True, arm='VO', empty=False):
    # Synthetic fixture only. Never backfill a missing registry from an archive.
    first,done,v,public=trace(run=run,arm=arm,proof=proof,seal=seal)
    state=json.loads(public[14:])
    if version==6:state['unexpected']=[]
    for part in state['parts']:
        if empty:continue
        files=[data/'v1.frames.csv'] if part['name']=='V1' else sorted(data.glob('v3.*'))
        for f in files:
            body=f.read_bytes()
            part['artifacts'].append(dict(file=f.name,bytes=len(body),crc32=f'{zlib.crc32(body):08x}'))
    return first+done+v+b'Duo219 closed '+json.dumps(state).encode()+b'\n'


def check(data,seal):
    programs={v:make_record(v) for v in (5,6)}
    attempts=[]
    def simulate(*,version=5,shape=None,poll=0,wait=0,initial=None,mid=None,
                 close_append=b'',wait_append=b'',close_drop=None,swap=None,fail_copy=False,arm='VO',proof=True):
        raw=bound_trace(data,version=version if shape is None else shape,arm=arm,proof=proof,seal=seal)
        ops=[]
        attempts.append(ops)
        class Log:
            body=raw
            closed=False
            def open(self,mode):
                assert mode=='xb'
                return self
            def __enter__(self):return self
            def __exit__(self,*_):
                ops.append('close')
                self.closed=True
                self.body+=close_append
                if swap:
                    target=data/swap
                    temp=data/'same-bytes.tmp'
                    temp.write_bytes(target.read_bytes())
                    temp.replace(target)
            def read_bytes(self):
                ops.append('final' if self.closed else 'read')
                return self.body
        log=Log()
        class Directory:
            def __truediv__(self,k):
                assert k in ('launch.log','data')
                return log if k=='launch.log' else data
        answers=iter((initial,mid,poll))
        class Transport:
            STDOUT=object()
            def Popen(self,args,stdout,stderr):
                assert stdout is log and stderr is self.STDOUT
                assert ('--v3-proof' in args)==proof
                ops.append('start')
                return self
            def run(self,args,check):
                assert check and 'copy' in args and 'from' in args
                ops.append('copy')
                if fail_copy:raise RuntimeError('synthetic transfer failure')
            def poll(self):
                ops.append('poll')
                return next(answers)
            def terminate(self):ops.append('detach')
            def kill(self):ops.append('kill')
            def wait(self,timeout):
                assert timeout==15
                ops.append('wait')
                log.body+=wait_append
                if 'kill' in ops and wait!='unreaped':return -9
                if wait in ('timeout','unreaped'):raise subprocess.TimeoutExpired('inert',15)
                return wait
        env=dict(BUNDLE='offline',subprocess=Transport(),time=SimpleNamespace(monotonic=lambda:0))
        exec(programs[version],env)
        files=env['ledger_files']
        def observe(*args):
            ops.append('files')
            if log.closed and close_drop is not None:
                original=type(data).rglob
                with mock.object(type(data),'rglob',lambda p,k:(x for x in original(p,k) if x.name!=close_drop)):
                    return files(*args)
            return files(*args)
        env['ledger_files']=observe
        opts=SimpleNamespace(mode='nora-stages',arm=arm,v3_proof=proof,photo_weather=0,full_mirror=False,
                             period=1,quality=1,mist_test=None,shot=None)
        try:code=env['record']('fixture',Directory(),'fixture',opts)
        finally:
            if 'kill' in ops:
                assert opts.v3_console_exit==(('cleanup_unreaped',None) if wait=='unreaped' else ('cleanup_kill',-9))
            elif 'detach' in ops:assert opts.v3_console_exit==('cleanup_terminate',wait)
        assert opts.v3_console_exit==('observed',0)
        assert type(code) is int and code==0
        assert ops.count('copy')==1 and ops.count('files')==2 and ops[-3:]==['close','final','files']
        assert ops.count('wait')==ops.count('detach')==int(poll is None)
        assert opts.v3_c03_revision==version

    def refuse(**kw):
        try:simulate(**kw)
        except (ValueError,RuntimeError,TimeoutError):return
        raise AssertionError(('unexpected record success',kw))

    for rev in (5,6):
        simulate(version=rev,poll=0,initial=0,mid=0)
        refuse(version=rev,poll=None,wait=0)
        assert 'detach' in attempts[-1]
        real_children(programs[rev], [bound_trace(data,version=rev,seal=seal,empty=x) for x in (False,True)],data,rev)
        refuse(version=rev,shape=11-rev)
        assert 'copy' not in attempts[-1]
        for bad in (1,-15,False,0.0,'0'):
            refuse(version=rev,poll=bad)
            assert 'wait' not in attempts[-1] and 'final' in attempts[-1]
            refuse(version=rev,poll=None,wait=bad)
            assert 'wait' in attempts[-1] and 'final' in attempts[-1]
        for bad in (None,'timeout','unreaped'):
            refuse(version=rev,poll=None,wait=bad)
            assert 'wait' in attempts[-1] and 'close' in attempts[-1]
        for k in ('initial','mid'):
            for bad in (False,1,-15):
                refuse(version=rev,**{k:bad})
        for suffix in (b'Duo219 stale close_part name=V3 ok=true after close\n',
                       b'V219 closed valid=true\n',b'Duo219 stale expect_part name=V1 after close\n',
                       b'Verbose: Metal submission error\n',b'Duo219 closed'):
            refuse(version=rev,close_append=suffix)
            refuse(version=rev,poll=None,wait_append=suffix)
        refuse(version=rev,fail_copy=True)
        for name in ('stages.csv','v3.rows.csv'):
            refuse(version=rev,swap=name)
            assert attempts[-1][-3:]==['close','final','files']
        for name in ('nora.csv','v1.frames.csv','v3.frames.csv','stages.csv','v3.seal','v3.controls.csv',
                     'v3.pages.csv','v3.groups.csv','v3.rows.csv'):
            refuse(version=rev,close_drop=name)
            assert attempts[-1][-3:]==['close','final','files']
    opts=SimpleNamespace(mode='nora-stages',arm='VO',v3_proof=True)
    valid=b''.join(trace(seal=seal))
    for method in (ledger_receipt,guard()['ledger_receipt']):
        for text in (b'',valid):
            try:method(text,opts,'fixture',0)
            except ValueError:pass
            else:raise AssertionError('implicit version')
    meta=data/'nora219.json'
    saved=meta.read_bytes()
    try:
        for bad in ('absent',None,1,'2',True,2.0):
            obj=json.loads(saved)
            if bad=='absent':del obj['lab']['seal_version']
            else:obj['lab']['seal_version']=bad
            meta.write_text(json.dumps(obj))
            refuse()
            assert 'files' in attempts[-1]
    finally:
        meta.write_bytes(saved)
    print('Full record() with simulated transport, C03 5/6:',len(attempts),'cases, 2 accepted;',
          'poll/wait code, timeout, post-close log, file set and seal version checked')
