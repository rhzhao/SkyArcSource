"""Paired R7/R8 CPU-only checks with actual argv and injected joins. No app or device."""
from pathlib import Path
import subprocess
import tempfile
import patch
from selfcheck import HERE, check
from cpu_export import prepare, host_command


DIAGNOSTIC = ('--diag219 use', '--diag219 load', '--map-cut219 --diag219 load --map',
              '--map-cut219 --diag219 load --fly', '--map-cut219', '--diag219', '--diag219 unknown')
HOME = ('--quality 1', '--rt-off')


def exercise(parent, lean):
    root=patch.D/'reviews/R7/01/input/I1' if parent else HERE
    rev='R7' if parent else 'R8'
    view=Path('lean/full')/patch.APPLE if lean else Path('.')
    root=root/view
    rev+=' lean' if lean else ' default'
    for rel in ('meter/report.rs','meter/plan.rs','meter/worker.rs','meter/platform.rs'):
        check((HERE/view/rel).read_bytes()==(root/rel).read_bytes(),rel+' drift')
    tmp=Path(tempfile.mkdtemp(dir=HERE/'tmp',prefix=rev+'-isolation-'))
    env=prepare(tmp,root)
    env['I1_PARENT']='yes' if parent else 'no'
    with (tmp/'menu_body.rs').open('a') as f:
        f.write('\n'+(HERE/'isolation_cases.rs').read_text())
    exe=tmp/'only-cpu'
    driver=HERE/'cpu_export.rs'
    if lean:
        # Adapt only the stand-in Request constructors to the extra lean flag.
        (tmp/'meter').mkdir()
        for rel in ('meter/plan.rs','meter/panel.rs','meter/sha.in'):
            (tmp/rel).write_bytes((root/rel).read_bytes())
        for filename in ('cpu_export.rs','cpu_menu.rs'):
            text=(HERE/filename).read_text()
            check(text.count('dvfs_guard:')==text.count('Request {'),'unrecognized fixture constructor')
            (tmp/filename).write_text(text.replace('dvfs_guard:', 'lean_host:false, dvfs_guard:'))
        driver=tmp/driver.name
    cmd=host_command(tmp,driver,exe)
    if lean:
        cmd+=['--cfg','i1_lean']
    subprocess.run(cmd,env=env,check=True)
    def invoke(case, suffix=()):
        cmd=[exe,'--test-threads','1','--show-output','--exact','meter::r8_'+case,'--',*suffix]
        result=subprocess.run(cmd,env=env,text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
        check(result.returncode==0 and '1 passed; 0 failed' in result.stdout,result.stdout[-1500:])
        return result.stdout
    for flags in DIAGNOSTIC+HOME:
        diag=flags in DIAGNOSTIC
        env.update(I1_EXPECT_ENTRY='yes' if parent or not diag else 'no',
                   I1_DIAG_INPUT='yes' if diag else 'no')
        result=invoke('entry_boundary',flags.split())
        check(result.count('Duo meter rejected conflicting option')==5*int(diag),'CLI isolation '+flags)
        check(result.count('Duo meter rejected diagnostic launch')==int(diag and not parent),
              'missing or duplicate tap warning '+flags)
        check('Duo meter recovery nora' not in result and 'Duo meter menu ready' not in result,'entry leaked')
    print(rev,'diagnostic manual entries opened',len(DIAGNOSTIC) if parent else 0,'of',len(DIAGNOSTIC),
          'clean home opened',len(HOME),'mixed CLI rejected',5*len(DIAGNOSTIC))
    result=invoke('recovery_owner')
    mismatches=20 if lean else 16
    ok=4+(mismatches if parent else 0)
    check(result.count('task_match=false')==(0 if parent else mismatches),'wrong owner rejection reason')
    check(result.count('Duo meter recovery blocked')==20+(0 if parent else mismatches),'unreported block')
    check(result.count('Duo meter recovery nora')==ok,'unbound recovery')
    print(rev,'injected joins across quick/full/cancel/fail: matching 4/4, mismatched request allowed',
          ok-4,'of',mismatches,'callback/error/seal/opt-in/chain denials 20/20, blocked reports retained')


if __name__=='__main__':
    for parent in (True,False):
        for lean in (False,True):
            exercise(parent,lean)
