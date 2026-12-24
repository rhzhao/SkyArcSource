"""Only our short-lived Python children. The console, copy and device are pure doubles."""
import io
import signal
import subprocess
import sys
from types import SimpleNamespace as NS
from offline_close import ExitEvidence, snapshot
from collector_profile import bound_inventory

# Child handshakes before tests use a signal. No elapsed-time assertion.
CHILD="""import os,signal,sys
mode=sys.argv[1]
if mode=='ignore': signal.signal(signal.SIGTERM,signal.SIG_IGN)
elif mode=='handled': signal.signal(signal.SIGTERM,lambda *_: os._exit(0))
else: signal.signal(signal.SIGTERM,signal.SIG_DFL)
os.write(1,b'R')
cmd=os.read(0,1)
if cmd==b'E': os.kill(os.getpid(),signal.SIGTERM)
os._exit(1 if cmd==b'F' else 0)
"""

def exercise(owner,env,raw,data,opts,run,*,r8):
    rev=opts.v3_c03_revision
    cases={'natural':(0,'observed-zero'),'failed':(1,'error-exit'),
           'signal':(-signal.SIGTERM,'external-or-unattributed-signal'),
           'stop':(-signal.SIGTERM,'local-cleanup'),'handled':(0,'local-cleanup'),
           'ignore':(-signal.SIGKILL,'timeout-or-kill')}
    for mode,(code,reason) in cases.items():
        with subprocess.Popen([sys.executable,'-I','-S','-B','-c',CHILD,mode],
                              stdin=subprocess.PIPE,stdout=subprocess.PIPE) as child:
            class Transport:
                pulls=polls=0
                local_stop=timeout=killed=False
                waited=prior=last=None
                def __truediv__(self,key):
                    assert key in ('data','launch.log')
                    return data if key=='data' else self
                def open(self,mode):
                    assert mode=='xb'
                    return io.BytesIO()
                def read_bytes(self): return raw
                def copy(self,args,check):
                    assert args[2:5]==['device','copy','from'] and check
                    self.pulls+=1
                def poll(self):
                    self.polls+=1
                    if self.polls==3:
                        self.prior=snapshot(raw,data,run,rev,opts.period)
                        if mode in ('natural','failed','signal'):
                            child.stdin.write({'natural':b'Z','failed':b'F','signal':b'E'}[mode])
                            child.stdin.flush()
                            child.wait()
                        self.last=child.poll()
                        return self.last
                    assert child.poll() is None
                    return None
                def terminate(self):
                    self.local_stop=True
                    child.terminate()
                def kill(self):
                    assert self.timeout and self.local_stop and not self.killed
                    self.killed=True
                    child.kill()
                def wait(self,timeout):
                    assert timeout==15
                    try:
                        # Force the real TimeoutExpired path without waiting for a deadline.
                        self.waited=child.wait(timeout=0) if mode=='ignore' and not self.killed else child.wait()
                        return self.waited
                    except subprocess.TimeoutExpired:
                        self.timeout=True
                        raise
            t=Transport()
            env.update(BUNDLE='inert',subprocess=NS(Popen=lambda *a,**kw:t,STDOUT=None,run=t.copy),
                       time=NS(monotonic=lambda:1))
            # Do not let a previous result on the options object satisfy this test.
            setattr(opts,owner.lower()+'_console_exit',None)
            accepted=False
            try:
                assert child.stdout.read(1)==b'R'
                status=env['record']('stub',t,run,opts)
                assert type(status) is int and status==0
                accepted=True
            except subprocess.TimeoutExpired:
                assert not r8 and mode=='ignore' and t.timeout
            except RuntimeError as err:
                assert 'Invalid final console state' in str(err) or 'Unproven console exit' in str(err),err
            finally:
                # R7 does not reap an unresponsive child. Only this private harness owns it.
                if child.poll() is None:
                    t.killed=True
                    child.kill()
                child.wait()
            assert child.returncode==code and t.pulls==1 and t.polls==3
            assert accepted==(mode=='natural' or (not r8 and mode=='handled'))
            if r8:
                cause='cleanup_kill' if t.timeout else 'cleanup_terminate' if t.local_stop else 'observed'
                assert getattr(opts,owner.lower()+'_console_exit')==(cause,code)
                if mode=='ignore': assert t.waited==-signal.SIGKILL
            assert t.killed==t.timeout==(mode=='ignore')
            proof=ExitEvidence(t.last,t.local_stop,t.waited,t.timeout,t.killed,child.returncode)
            assert proof.reason()==reason
            try:
                bound_inventory(raw,data,opts,run,c03=rev,exit=proof,prior=t.prior)
            except ValueError as err:
                assert mode!='natural' and 'observed zero' in str(err),err
            else: assert mode=='natural'
            print('R8' if r8 else 'R7',owner,'offline child',mode,'exit',child.returncode,'local stop',t.local_stop,
                  'kill actor',('owner' if r8 else 'harness') if t.killed else 'none','owner returned zero',accepted,'gate',reason)
