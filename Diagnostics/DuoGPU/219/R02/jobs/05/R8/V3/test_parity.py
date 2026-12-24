"""One-off, pure CPU comparison against the authors' R8 text. No collector runs."""
import ast
from hashlib import sha256
from pathlib import Path
import subprocess
from host_hooks import guard

root=Path(__file__).resolve().parent


def fixture(fn,poll,waited):
    actions=[]
    class Local:
        def poll(self):
            actions.append('poll')
            return poll
        def terminate(self):actions.append('terminate')
        def kill(self):actions.append('kill')
        def wait(self,timeout):
            assert timeout==15
            actions.append('wait')
            value=waited[actions.count('wait')-1]
            if value=='timeout':raise subprocess.TimeoutExpired('fixture',15)
            return value
    cause,status=fn(Local())
    return (cause,type(status),status,actions)


def check():
    peer=root.parent/'V1/collector.py'
    source=peer.read_bytes()
    h=sha256(source).hexdigest()
    assert h=='04dedb370b8773ca8968a3db36914d98b27fbe4d492b40f1769d0a2aab825b55'
    tree=ast.parse(source)
    tree.body=[node for node in tree.body if isinstance(node,ast.FunctionDef) and node.name=='ledger_close_console']
    assert len(tree.body)==1
    ctx={}
    exec(compile(tree,'V1-close-only','exec'),ctx)
    v1=ctx['ledger_close_console']
    v3=guard()['ledger_close_console']
    cases=[(x,[]) for x in (0,1,-15,False,0.0,'0')]
    cases.extend((None,[x]) for x in (0,1,-15,False,0.0,'0',None))
    cases.extend([(None,['timeout',-9]),(None,['timeout','timeout'])])
    for poll,waited in cases:
        expected=fixture(v1,poll,waited)
        got=fixture(v3,poll,waited)
        assert expected==got
        if poll is None:assert got[0]!='observed'
        if len(waited)==2:assert got[-1]==['poll','terminate','wait','kill','wait']
    print('V1',h,'V3',sha256((root/'host_hooks.py').read_bytes()).hexdigest())
    print(len(cases),'scripted close outcomes match, including timeout and failure to reap. No I2 protocol inferred.')


if __name__=='__main__':check()
