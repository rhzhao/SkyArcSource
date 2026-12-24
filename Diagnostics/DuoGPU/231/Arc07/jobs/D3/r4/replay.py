"""Replay the sealed analyses on the original local paths. Optionally rerun the Rust CPU probe."""
from common import *
import subprocess
def check(m):
    for p,h in manifest(m,J).items():
        if sha(p.read_bytes())!=h:raise ValueError((m.name,p.name))
def run(cmd,log,*args):
    q=subprocess.run([sys.executable,'-B',str(J/cmd),*args],cwd=J,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
    if q.returncode or q.stdout!=(J/log).read_bytes():
        raise SystemExit('check failed '+cmd+' '+q.stdout[:300].decode(errors='replace'))
    print('OK',cmd,flush=True)
def replay():
    assert len(sys.argv)<=2 and Path.cwd()==J
    if (J/'handoff.sha256').exists():check(J/'handoff.sha256')
    check(J/'scope.sha256')
    for p in sorted(J.glob('*_inputs.sha256')):check(p)
    for name in ['study','patch','contract','source','verify','negative','address']:
        run(name+'.py',name+'.log')
    if len(sys.argv)>1:
        label=sys.argv[1]
        assert re.fullmatch('cpu[a-z0-9_]{1,20}',label) and not (J/label).exists()
        run('selftest.py','selftest2.log',label)
        assert (J/'cpu2/probe.rs').read_bytes()==(J/label/'probe.rs').read_bytes()
    print('All pinned inputs and recorded results verified.')
if __name__=='__main__':replay()
