"""Check all locally archived data. Optional fresh CPU runs require a short unused name."""
from common import *
import re,subprocess
from archive_cpu import mask
def replay(tag):
    assert os.getcwd()==str(J) and (not tag or re.fullmatch('[a-z0-9_]{1,11}',tag))
    if tag:assert all(not (J/(n+tag)).exists() for n in ('cpu','cutcpu','probe'))
    def check(name):
        for line in (J/name).read_text().splitlines():
            ref,path=line.split('  ',1)
            assert sha((J/path).read_bytes())==ref,(name,path)
    for p in sorted(J.glob('*_inputs.sha256')):check(p.name)
    check('scope.sha256')
    if (J/'handoff.sha256').exists():check('handoff.sha256')
    def run(script,log,*extra):
        res=subprocess.run([sys.executable,'-B',script+'.py',*extra],cwd=J,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
        if res.returncode:
            print(res.stdout.decode()[:500])
            raise RuntimeError((script,res.returncode))
        assert res.stdout==(J/log).read_bytes(),('log mismatch',script)
        print('OK',script,flush=True)
    for cmd,log in [('source','source'),('raw','raw'),('archive','archive'),('analyze','analyze'),
                    ('cutraw','cutraw'),('cutsupport','support'),('bound','bound'),('roi','roi'),('verify_cut','verify_cut')]:
        run(cmd,log+'.log')
    if tag:
        for script,label,keys in [('control','probe',['probe.rs']),('build_cpu','cpu',['model.rs','ticks.csv','geometry.csv','pixels.csv']),
                                   ('extend','cutcpu',['model.rs','ticks.csv','geometry.csv','pixels.csv'])]:
            run(script,label+'.log',label+tag)
            if label.endswith('cpu'):mask(label+tag)
            for f in keys:assert (J/label/f).read_bytes()==(J/(label+tag)/f).read_bytes(),(script,f)
    print('All input pins, CPU labels and independent signed deltas matched.')
if __name__=='__main__':
    assert len(sys.argv)<=2
    replay(sys.argv[1] if len(sys.argv)==2 else '')
