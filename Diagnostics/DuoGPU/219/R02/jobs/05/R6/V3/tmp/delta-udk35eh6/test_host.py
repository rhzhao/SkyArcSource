"""Exercise emitted guard and console loop only. Integer steps, no process or clock."""
from types import SimpleNamespace
from textwrap import dedent
import json
import re
import runpy
from host_hooks import after_flush, forward, barrier, I2
from static_check import D, module

def trace(arm='VO',mode='nora-stages',proof=True,run='fixture',seal='7'*16):
    names=['V1','V3'] if proof else ['V1']
    state=dict(schema=2,valid=True,lock='ok',expected=names,registered=len(names),
               parts=[dict(name=k,ok=True,artifacts=[]) for k in names],missing=[],duplicate=[],late=[],
               requested=arm,actual=arm,seal=seal)
    return (f'Duo start mode={mode} run={run} legs=1\n'.encode(),
            b'Duo done rows=690 interrupted=false\n',b'V219 closed valid=true\n',
            b'Duo219 closed '+json.dumps(state).encode()+b'\n')

def sources(merge=False):
    ops=module(I2)
    def get(name):return ops.transform(name,(D/'baseline/src218'/name).read_text())
    return forward(get(ops.NORA),get(ops.FLIGHT),merge=merge)

def post_copy(data,snapshot,seal):
    """Only the emitted re-read blocks and I2 file checks, no copy/launch commands."""
    text=after_flush(sources()[1])
    defs=text[text.index('def _v_prefix('):text.index('def record(')]
    tail=dedent(text[text.index('            if ledger:\n                status='):text.index('        finally:',text.index('            if ledger:\n                status='))])
    last=dedent(text[text.index('    if ledger:\n        # The logger'):text.index('def main():')])
    assert all(k not in defs+tail+last for k in ('subprocess','device','proc.wait','proc.terminate'))
    code=compile(defs+tail+last,'post-copy-only','exec')
    def replay(t,f,status=0,final_status=0):
        seq=iter((t,f))
        env=dict(log=SimpleNamespace(read_bytes=lambda:next(seq)),proc=SimpleNamespace(poll=lambda:status),
                 time=SimpleNamespace(monotonic=lambda:1),opts=SimpleNamespace(arm='VO',mode='nora-stages',v3_proof=True),
                 run='fixture',console_status=final_status,ledger=True,output=data.parent,snapshot=snapshot,seal=seal)
        exec(code,env)
    replay(snapshot,snapshot+b'detached\n')
    stale=b'Duo219 stale close_part name=V3 ok=true after close\n'
    duplicate=snapshot.splitlines(True)[-1]
    cases=[(snapshot+stale,snapshot+stale),(snapshot,snapshot+stale),(snapshot,snapshot+duplicate),
           (b'new\n'+snapshot,b'new\n'+snapshot),(snapshot,snapshot[:-1]),(snapshot,snapshot,2),(snapshot,snapshot,0,2)]
    for case in cases:
        try:replay(*case)
        except (RuntimeError,ValueError):pass
        else:raise AssertionError(case)
    print('I2 file and final log re-read: 1 pass, 7 stale/replaced/duplicate/error endings rejected')


def check():
    nora,flight=sources()
    cooked=after_flush(flight)
    compile(nora,'nora-in-memory','exec')
    compile(cooked,'flight-in-memory','exec')
    vm,other=sources(True)
    assert 'opts.v3_merge=True and opts.v3_proof' in vm and other==flight
    compile(vm,'vm-nora','exec')
    base=runpy.run_path(str(I2/'ledger_patch.py'))['transform']
    for reject,arg in [(after_flush,cooked),(after_flush,base(flight)),(base,cooked),
                       (after_flush,flight.replace('deadline = time.monotonic() + 700','deadline = 0'))]:
        try:reject(arg)
        except ValueError:pass
        else:raise AssertionError('duplicate hook or anchor drift')
    defs=cooked[cooked.index('def _v_prefix('):cooked.index('def record(')]
    text=cooked[cooked.index('            deadline = time.monotonic() + 700'):cooked.index('            # Keep the console attached')]
    assert all(k not in text+defs.split('def ledger_files(')[0] for k in ('subprocess','device','open('))
    loop=compile(defs+dedent(text),'console-only','exec')
    start,done,v,public=trace()
    first=start+done
    both=first+v
    complete=both+public
    def run(*states, exit_at=99, status=0, arm='VO', mode='nora-stages',proof=True,steps=None):
        class Fixture:
            step=0
            def poll(self):return status if self.step>=exit_at else None
            def read_bytes(self):return states[min(self.step,len(states)-1)]
            def read_text(self,**_):return self.read_bytes().decode()
            def monotonic(self):return steps[self.step] if steps else self.step
            def sleep(self,n):
                self.step+=1
                assert self.step<=7,'unbounded wait after Duo done'
        f=Fixture()
        exec(loop,dict(opts=SimpleNamespace(arm=arm,mode=mode,v3_proof=proof),run='fixture',log=f,proc=f,
                       ledger=arm in ('VS','VO'),time=f,re=re,print=lambda *args,**kwargs:None))
        return f.step
    assert run(first,first+v[:-1],both,complete[:-1],complete)==4
    assert run(first[:-1],both,complete,steps=[0,4,4.999])==2
    assert run(complete.replace(b'\n',b'\r\n'))==0
    for arm in ('VS','VO'):
        for mode in ('nora-photos','nora-stages'):
            assert run(b''.join(trace(arm,mode,False)),arm=arm,mode=mode,proof=False)==0
    assert run(first,arm='A',proof=False)==0
    assert barrier(both,'nora-stages','fixture',0,arm='VO',proof=True)==(False,5)
    assert barrier(complete,'nora-stages','fixture',4,5,arm='VO',proof=True)==(True,5)
    invalid=[start+v,done+v,done+start+v,first+v*2,complete+done,complete+start,
             complete.replace(b'true',b'false'),complete.replace(b'690',b'689'),
             complete.replace(b'fixture',b'wrong'),complete.replace(b'false',b'true'),
             complete.replace(b'legs=1',b'legs=2'),first+public+v,complete+public,complete+v,
             complete+b'Duo219 stale close_part name=V3 ok=true after close\n',
             complete+b'prefix Duo219 stale close_part\n',complete+b'V3 INVALID missing\n',
             complete+b'Metal render target allocation failed\n',complete+b'V1 staging rejected\n',
             complete+b'Duo save error\n',complete+b'Duo219 closed ',complete.replace(b'"schema": 2',b'"schema": 2,"schema": 2'),
             b''.join(trace(proof=False))]
    state=json.loads(public[14:])
    newer=both+b'Duo219 closed '+json.dumps(dict(state,unexpected=[])).encode()+b'\n'
    assert run(newer)==0
    for rev,good,bad in [(5,complete,newer),(6,newer,complete)]:
        assert 'opts.v3_c03_revision='+str(rev) in after_flush(flight,c03=rev)
        assert barrier(good,'nora-stages','fixture',1,arm='VO',proof=True,c03=rev)==(True,6)
        try:barrier(bad,'nora-stages','fixture',1,arm='VO',proof=True,c03=rev)
        except RuntimeError:pass
        else:raise AssertionError('wrong C03 revision')
    print('Explicit C03 R5/R6 pins reject opposite revision')
    for k,x in [('unexpected',['V1']),('unexpected',None),('unknown',[]),('valid',False),('lock','poisoned'),('schema',1),('schema',2.0),('missing',['V1']),
                ('duplicate',['V3']),('late',['V1']),('registered',True),('expected',['V1']),
                ('seal','A'*16),('actual','A'),('requested','VS'),('parts',state['parts'][::-1]),
                ('parts',[state['parts'][0]]*2),('parts',[state['parts'][0],dict(state['parts'][1],ok=False)])]:
        invalid.append(both+b'Duo219 closed '+json.dumps(dict(state,**{k:x})).encode()+b'\n')
    for bad in invalid:
        try:run(bad)
        except (ValueError,RuntimeError):pass
        else:raise AssertionError(bad)
    delayed=[([first],{},TimeoutError),([both],{},TimeoutError),([first,both,complete],dict(steps=[0,4,5]),TimeoutError),
             ([first[:-1],both,complete],dict(steps=[0,4,5]),TimeoutError),([both],dict(exit_at=1),RuntimeError),
             ([complete],dict(exit_at=0,status=2),RuntimeError),([first,start],{},RuntimeError),
             ([both,complete[:-1]],{},TimeoutError),([both,b'x\n'+complete],{},RuntimeError)]
    for args,options,cause in delayed:
        try:run(*args,**options)
        except cause:pass
        else:raise AssertionError(args)
    print('R5 I2 + V3 emitted loop: 9 positive,',len(invalid)+len(delayed),'rejections, 4 duplicate/drift guards')
if __name__=='__main__':check()
