"""Execute only the in-memory console loop against integer steps. No process or clock."""
from types import SimpleNamespace
from textwrap import dedent
import re
from host_hooks import after_flush, forward
from static_check import REAL

def check():
    apple=REAL/'platform/Apple'
    nora,flight=forward((apple/'duo-nora.py').read_text(),(apple/'duo-flight.py').read_text())
    cooked=after_flush(flight)
    compile(nora,'nora-in-memory','exec')
    compile(cooked,'flight-in-memory','exec')
    try: after_flush(cooked)
    except ValueError: pass
    else: raise AssertionError('duplicate hook')
    text=cooked[cooked.index('            expires = None'):cooked.index('            # Keep the console attached')]
    assert 'subprocess' not in text and 'device' not in text and 'open(' not in text
    loop=compile(dedent(text),'console-only','exec')
    start='Duo start mode=nora-stages run=fixture legs=1\n'
    done='Duo done rows=690 interrupted=false\n'
    end='V219 closed valid=true\n'
    first=start+done
    complete=first+end
    def run(*states, exit_at=99, arm='VO', mode='nora-stages'):
        # Each sleep merely advances a fixture index.
        class Fixture:
            step=0
            def poll(self):return 1 if self.step>=exit_at else None
            def read_text(self,**_):return states[min(self.step,len(states)-1)]
            def monotonic(self):return self.step
            def sleep(self,n):
                self.step+=n
                assert self.step<=7,'unbounded wait after Duo done'
        f=Fixture()
        exec(loop,dict(opts=SimpleNamespace(arm=arm,mode=mode),run='fixture',log=f,proc=f,
                       time=f,re=re,print=lambda *args,**kwargs:None))
        return f.step
    assert run(first,first+end[:-1],complete)==2
    assert run('',start,first,complete,arm='VS')==3
    assert run(complete.replace('stages','photos'),mode='nora-photos')==0
    assert run(first,arm='A')==0
    for invalid in (start+end,done+end,done+start+end,first+end*2,complete+done,complete+start,
                    complete.replace('true','false'),complete.replace('690','689'),
                    complete.replace('fixture','wrong'),complete.replace('false','true'),
                    complete+'V3 INVALID missing\n', complete+'Metal render target allocation failed\n',
                    complete+'V1 staging rejected\n',complete+'Duo save error\n'):
        try:run(invalid)
        except RuntimeError:pass
        else:raise AssertionError(invalid)
    for args,options,cause in [([first],{},TimeoutError),([first]*5+[complete],{},TimeoutError),
                                ([first],dict(exit_at=1),RuntimeError),([first,start],{},RuntimeError)]:
        try:run(*args,**options)
        except cause:pass
        else:raise AssertionError(args)
    print("I2 handoff syntax + console only: 4 positive, 18 rejected; duplicate hook refused")
if __name__=='__main__':check()
