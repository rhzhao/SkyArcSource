"""Real local child and real synthetic ledgers. No device command is executable.
The generated record() sees two substitutes: an inert clock and LocalTransport.
The child writes the prepared marker bytes and signals readiness through a pipe.
"""
import ast
import hashlib
import json
import os
from pathlib import Path
import runpy
import signal
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import zlib

import collector
import frames
from check_cpu import HERE,stub
from check_collect import FLIGHT,MODE,PREFIX,SEAL,RUN,receipt

CHILD=r'''
import os,signal,sys
kind=sys.argv[1]
if kind=='catch':
    signal.signal(signal.SIGTERM,lambda *_:os._exit(0))
if kind=='ignore':
    signal.signal(signal.SIGTERM,signal.SIG_IGN)
while True:
    chunk=sys.stdin.buffer.read(65536)
    if not chunk: break
    sys.stdout.buffer.write(chunk)
sys.stdout.buffer.flush()
os.write(int(sys.argv[2]),b'R')
if kind in ('term','external','catch','ignore'):
    while True: signal.pause()
sys.exit(1 if kind=='failed' else 0)
'''


def content(path,rev,mode):
    path.mkdir()
    stub(path,'VO',MODE,'ok')
    meta=path/'nora219.json'
    doc=json.loads(meta.read_bytes())
    doc.update(run=RUN,build='221',schema=1,period=1,quality=1,recovery=False)
    doc['lab'].update(content='8'*16,resources='9'*16,schema=1,seal=SEAL,seal_version=2,
                      build_scope='strict',build_manifest='4'*64)
    meta.write_text(json.dumps(doc))
    rows=[frames.HEADER]
    for i in range(1,691):
        active=int(i>39)
        rows.append(','.join(map(str,(i,'VO',23,22,*([active]*6),'1'*16,'2'*16,'3'*16,'3'*16,1))))
    (path/'v1.frames.csv').write_text('\n'.join(rows)+'\n')
    (path/'stages.csv').write_text('data\n')
    for label in ('controls','frames','pages','rows','groups'):
        (path/('v3.'+label+'.csv')).write_text('fixture\n')
    (path/'v3.seal').write_text('VO,690,'+RUN+'\n')
    parts=[]
    for name in ('V1','V3'):
        items=[]
        for f in sorted(path.glob(name.lower()+'.*')):
            raw=f.read_bytes()
            items.append(dict(file=f.name,bytes=len(raw),crc32=f'{zlib.crc32(raw):08x}'))
        parts.append(dict(name=name,ok=True,artifacts=items))
    if mode=='empty':
        for p in parts: p['artifacts']=[]
    if mode=='partial': parts[1]['artifacts']=[]
    if mode=='wrong-crc': parts[0]['artifacts'][0]['crc32']='deadbeef'
    if mode=='wrong-length': parts[1]['artifacts'][0]['bytes']+=1
    if mode=='wrong-run': doc['run']='other'
    if mode=='wrong-seal': doc['lab']['seal']='0'*16
    meta.write_text(json.dumps(doc))
    tail=receipt(parts=parts,**({'unexpected':[]} if rev==6 else {}))
    return (PREFIX+('' if mode=='no-close' else tail)).encode()


def extract(source):
    tree=ast.parse(source)
    tree.body=[n for n in tree.body if isinstance(n,ast.FunctionDef) and (
        n.name in ('record','_i2_check','_i2_files','_v219_only','_v_prefix') or n.name.startswith('ledger_'))]
    return compile(tree,'local-child-only','exec')


def one(root,program,owner,rev,mode):
    folder=root/f'{owner}-{rev}-{mode}'
    folder.mkdir()
    data=folder/'data'
    lines=content(data,rev,mode)
    events=[]
    child=None
    class Endpoint:
        def __init__(self): self.polls=0
        def poll(self):
            self.polls+=1
            if self.polls==3:
                if mode=='late-file': (data/'stages.csv').write_bytes(b'evil\n')
                if mode=='late-log':
                    with (folder/'launch.log').open('ab') as f: f.write(b'V3 INVALID after copy\n')
                if mode=='late-crc': (data/'v3.rows.csv').write_text('changed\n')
                if mode=='replacement':
                    other=folder/'other'
                    other.write_bytes((data/'stages.csv').read_bytes())
                    os.replace(other,data/'stages.csv')
            return child.poll()
        def terminate(self):
            events.append('terminate')
            child.terminate()
        def kill(self):
            events.append('kill')
            child.kill()
        def wait(self,timeout):
            assert timeout==15
            events.append('wait')
            # A real TimeoutExpired from a nonblocking wait. No delay or measurement.
            if mode=='ignore' and 'kill' not in events:
                try: child.wait(timeout=0)
                except subprocess.TimeoutExpired:
                    events.append('timeout')
                    raise
                raise AssertionError('SIGTERM ignored child disappeared')
            return child.wait(timeout=timeout)

    class LocalTransport:
        STDOUT=None
        @staticmethod
        def Popen(unused,stdout,stderr):
            nonlocal child
            assert child is None
            r,w=os.pipe()
            try:
                child=subprocess.Popen([sys.executable,'-B','-I','-S','-c',CHILD,mode,str(w)],
                        cwd=folder,pass_fds=(w,),stdin=subprocess.PIPE,stdout=stdout,stderr=subprocess.PIPE)
                os.close(w)
                w=None
                child.stdin.write(lines)
                child.stdin.close()
                assert os.read(r,1)==b'R'
            finally:
                os.close(r)
                if w is not None: os.close(w)
            if mode not in ('term','catch','ignore','external'):
                assert child.wait(timeout=15)==int(mode=='failed')
            return Endpoint()
        @staticmethod
        def run(unused,check):
            assert check and child is not None
            events.append('copy')
            if mode=='external':
                # Only our private child. The termination occurs outside record's cleanup.
                child.send_signal(signal.SIGTERM)
                assert child.wait(timeout=15)==-signal.SIGTERM
    scope=dict(BUNDLE='mock',subprocess=LocalTransport,time=SimpleNamespace(monotonic=lambda:0,sleep=lambda _:None))
    exec(program,scope)
    opts=SimpleNamespace(arm='VO',mode=MODE,v3_proof=True,photo_weather=False,quality=1,
                         full_mirror=False,mist_test=None,period=1,shot=None)
    accepted=False
    try:
        try:
            rc=scope['record']('local',folder,RUN,opts)
        except (RuntimeError,ValueError,TimeoutError) as exc:
            reason=str(exc)
        else:
            assert type(rc) is int and rc==0
            accepted=True
            reason='synthetic intake only'
        assert child is not None and child.returncode is not None and child.stderr.read()==b''
        status=getattr(opts,owner.lower()+'_console_exit')
        cause,code=status
        expected={'term':('cleanup_terminate',-15),'catch':('cleanup_terminate',0),
                  'ignore':('cleanup_kill',-9),'external':('observed',-15),
                  'failed':('observed',1)}.get(mode,('observed',0))
        assert status==expected and child.returncode==code,(mode,status,expected)
        assert accepted==(mode=='ok'),(mode,reason)
        assert events.count('copy')==int(mode not in ('failed','no-close'))
        if mode=='ignore': assert events==['copy','terminate','wait','timeout','kill','wait']
        if mode in ('term','catch'): assert events==['copy','terminate','wait']
        if mode=='external': assert events==['copy']
        print(owner,rev,mode,cause,code,'ACCEPT' if accepted else 'REJECT',reason)
        return accepted,status,events
    finally:
        if child is not None:
            if child.poll() is None: child.kill()
            child.wait(timeout=15)
            if child.stdin and not child.stdin.closed: child.stdin.close()
            child.stderr.close()


def main():
    peer=runpy.run_path(str(HERE.parent/'V3/host_hooks.py'))
    raw=FLIGHT.with_name('duo-nora.py').read_text()
    _,src=peer['forward'](raw,FLIGHT.read_text())
    print('V3 host SHA256',hashlib.sha256((HERE.parent/'V3/host_hooks.py').read_bytes()).hexdigest())
    with tempfile.TemporaryDirectory(dir=HERE/'tmp') as work:
        for rev in (5,6):
            programs={name:extract(make(src,c03=rev)) for name,make in [('V1',collector.after_flush),('V3',peer['after_flush'])]}
            for mode in ('ok','failed','external','term','catch','ignore','no-close','empty','partial',
                         'wrong-length','wrong-crc','wrong-run','wrong-seal','late-log','late-crc','late-file','replacement'):
                results=[one(Path(work),program,owner,rev,mode) for owner,program in programs.items()]
                assert results[0]==results[1],(mode,results)
    print('2 owners x 2 protocols x 17 real local children, all reaped. No live device, detach protocol or actual producer proof.')


if __name__=='__main__':
    if not __debug__ or not sys.dont_write_bytecode: raise SystemExit('python3 -B check_process.py')
    main()
