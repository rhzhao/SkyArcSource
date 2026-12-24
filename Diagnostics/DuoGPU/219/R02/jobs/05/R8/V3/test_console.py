"""Use only children started by this fixture. No transport, app or physical clock."""
import signal
import subprocess
import sys
from types import SimpleNamespace

# One-byte handshake follows handler setup. The child can never execute a command.
CHILD = """
import os, signal, sys
kind=sys.argv[1]
if kind=='term-zero':
    signal.signal(signal.SIGTERM,lambda *_:os._exit(0))
elif kind=='ignore':
    signal.signal(signal.SIGTERM,signal.SIG_IGN)
else:
    signal.signal(signal.SIGTERM,signal.SIG_DFL)
os.write(1,b'R')
os.read(0,1)
os._exit(1 if kind=='exit-one' else 0)
"""


def real_children(program, raw, data, rev):
    cases=[
        ('natural','observed',0,True),
        ('exit-one','observed',1,False),
        ('external','observed',-signal.SIGTERM,False),
        ('local','cleanup_terminate',-signal.SIGTERM,False),
        ('term-zero','cleanup_terminate',0,False),
        ('ignore','cleanup_kill',-signal.SIGKILL,False),
        ('unbound','observed',0,False),
        ('late','observed',0,False),
    ]
    for kind,expected,status,should_collect in cases:
        with subprocess.Popen([sys.executable,'-I','-S','-B','-c',CHILD,kind],
                              stdin=subprocess.PIPE,stdout=subprocess.PIPE) as child:
            try:
                assert child.stdout.read(1)==b'R'
                events=[]
                class Files:
                    closed=False
                    def __truediv__(self,k):
                        assert k in ('launch.log','data')
                        return self if k=='launch.log' else data
                    def open(self,mode):
                        assert mode=='xb'
                        return self
                    def __enter__(self):return self
                    def __exit__(self,*_):self.closed=True
                    def read_bytes(self):
                        body=raw[1 if kind=='unbound' else 0]
                        if self.closed and kind=='late':body+=b'Duo219 stale close_part V3 after close\n'
                        return body
                class Local:
                    STDOUT=object()
                    def Popen(self,args,stdout,stderr):
                        assert stdout is files and stderr is self.STDOUT
                        return self
                    def run(self,args,check):
                        assert check and 'copy' in args
                        events.append('simulated-copy')
                    def poll(self):
                        events.append('poll')
                        if events.count('poll')==3:
                            # Trigger outside of the collector's cleanup branch.
                            if kind=='external':
                                child.send_signal(signal.SIGTERM)
                                child.wait()
                            elif kind in ('natural','exit-one','late','unbound'):
                                child.stdin.close()
                                child.wait()
                        return child.poll()
                    def terminate(self):
                        events.append('terminate')
                        child.terminate()
                    def kill(self):
                        events.append('kill')
                        child.kill()
                    def wait(self,timeout):
                        assert timeout==15
                        if kind=='ignore' and 'kill' not in events:
                            # Real nonblocking TimeoutExpired, no 15 s wait.
                            try:child.wait(timeout=0)
                            except subprocess.TimeoutExpired:
                                events.append('TimeoutExpired')
                                raise
                            raise AssertionError('ignored TERM unexpectedly exited')
                        return child.wait(timeout=timeout)
                files=Files()
                opts=SimpleNamespace(mode='nora-stages',arm='VO',v3_proof=True,
                    photo_weather=0,full_mirror=False,period=1,quality=1,mist_test=None,shot=None)
                env=dict(BUNDLE='offline',subprocess=Local(),time=SimpleNamespace(monotonic=lambda:0))
                exec(program,env)
                try:result=env['record']('fixture',files,'fixture',opts)
                except (RuntimeError,ValueError) as exc:
                    assert not should_collect,(kind,exc)
                    if kind=='unbound':assert 'incomplete final ledger' in str(exc)
                    elif kind=='late':assert 'error precedes collection' in str(exc)
                    else:assert 'Invalid final console state' in str(exc)
                else:assert should_collect and type(result) is int and result==0
                assert opts.v3_console_exit==(expected,status) and child.returncode==status
                assert files.closed and events.count('simulated-copy')==1
                assert events.count('terminate')==int(expected!='observed')
                assert events.count('kill')==events.count('TimeoutExpired')==int(kind=='ignore')
                print('child',rev,kind,expected,status,'synthetic receipt' if should_collect else 'rejected','reaped')
            finally:
                if child.poll() is None:child.kill()
                child.wait()
