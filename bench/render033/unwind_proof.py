"""Verify that the Mac regression branch only adds the tested guard, and separate it from 225."""
from unwind225 import *
import shutil
def verify():
    source=H/'work/host-unwind-no-faults'
    require(manifest(W)==(dest/'source.sha256').read_text(),'225 drift')
    require(manifest(source)==(aux/'no-faults.sha256').read_text(),'untested branch')
    require(manifest(fork)==(aux/'guarded.sha256').read_text(),'untested injection')
    run=H/'work'/('wake-replay-'+stamp())
    subprocess.run(['cp','-cR',str(W),str(run)],check=True)
    for patch,expected in [('wake.patch',source),('injection.patch',fork)]:
        subprocess.run(['git','apply',str(aux/patch)],check=True,cwd=run)
        require(tree(run)==tree(expected),'patch replay mismatch')
    results=[]
    for tag in ['injected','guarded']:
        tests=rows(aux/(tag+'.csv'));require(len(tests)==(6 if tag=='injected'else 18),'incomplete injection')
        for t in tests:
            path=aux/t['log']
            txt=path.read_text()
            require(sha(path)==t['sha256'] and 'S07_TEST injected '+t['fault'] in txt and 'active snapshot=' not in txt,'fault evidence')
            if tag=='injected':
                require(t['exit']==('101' if t['fault']=='panic-bin' else 'timeout'),'early control')
            else:
                require(t['exit']=='0' and 'isolated whole build unwound' in txt and 'original hardware RT' in txt and '1 passed; 0 failed;'in txt,'failed guard')
            results.append(t)
    for tag in ('final225','guarded','unwindclean'):
        require('94 passed; 0 failed; 1 ignored' in (H/f'logs/cpu-{tag}.log').read_text(),'cpu')
        for side in ('day','dusk'):
            for typ in ('second','reject','bin'):
                for i in range(3):
                    txt=(H/f'logs/smoke-{tag}-{side}-{typ}-{i}.log').read_text()
                    require('1 passed; 0 failed;' in txt and 'S07_TEST injected' in txt and 'active snapshot='not in txt and 'Rejected(Budget)'in txt and (typ!='second'or'at_wait=true'in txt),'fault regression')
        for k in ('day','dusk','tiny','ordinary','bad','both'):
            txt=(H/f'logs/smoke-{tag}-{k}.log').read_text()
            require('1 passed; 0 failed;'in txt and ('active snapshot='in txt)==(k in('day','dusk')),'host path')
    require('Finished 'in(H/'logs/check-unwindclean.log').read_text(),'check iOS')
    print('824 files x 2 replays, 6 original injections, 18 clean fallbacks, 54 prior failures and 18 smoke cases confirmed')
    if 'export'in sys.argv:
        out=dest.parent/'offline'
        out.mkdir()
        for f in ('wake.patch','injection.patch','no-faults.sha256','guarded.sha256','injected.sha256'):
            shutil.copyfile(aux/f,out/f)
        c.output(out/'faults.csv',results)
        put(out/'validation.json',dict(at=now(),tree=sha(dest/'source.sha256'),release=sha(aux/'no-faults.sha256'),guardTests=sha(aux/'guarded.sha256'),testcount=len(results),logs=str(aux),check_ios=sha(H/'logs/check-unwindclean.log'),host_tests=sha(H/'logs/cpu-unwindclean.log'),source=str(source),package=False,installed=False))
if __name__=='__main__':verify()
