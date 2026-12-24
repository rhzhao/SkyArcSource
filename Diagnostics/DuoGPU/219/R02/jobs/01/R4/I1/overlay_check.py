"""Fault-inject only in a labelled fixture inside this author's scratch directory."""
from pathlib import Path
import runpy
import tempfile
from unittest.mock import patch as mock_patch
import os
import lean_patch
import patch
from selfcheck import HERE, rejected, check


def run():
    rejected(lean_patch.apply, HERE)
    rejected(lean_patch.revert, patch.D/'baseline/src218')
    base = runpy.run_path(str(HERE/'patch.py'))
    normal, trial = lean_patch.pairs(base)
    sandbox = Path(tempfile.mkdtemp(dir=HERE/'tmp', prefix='CPU-OVERLAY-'))
    base['private'].__globals__['D'] = sandbox
    root = sandbox/'work/mock'
    apple = root/patch.APPLE
    (apple/'meter').mkdir(parents=True)
    def state():
        return {str(p.relative_to(apple)):p.read_bytes()
                for p in apple.rglob('*') if p.is_file()}
    for name in (*patch.PIN,*normal):
        (apple/name).write_bytes((HERE/'full'/patch.APPLE/name).read_bytes())
    start = state()
    def install(undo=False):
        lean_patch.change(root, undo, base)
    rejected(install,True)
    for path in (apple/'meter/verify.rs',apple/'meter/meter.metal',apple/'ui.rs',apple/'host.rs'):
        data=path.read_bytes()
        path.write_bytes(b'partial')
        prev=state()
        rejected(install)
        check(state()==prev,'touched corrupt state')
        path.write_bytes(data)
    collision=apple/'meter/worker.rs.i1-lean-new'
    collision.write_bytes(b'other writer')
    try:
        install()
    except FileExistsError:
        check(state()==dict(start,**{'meter/worker.rs.i1-lean-new':b'other writer'}),'foreign staging lost')
    else:
        raise AssertionError('collision accepted')
    collision.unlink()
    for undo in (False, True):
        for fail_at in range(1,len(lean_patch.CHANGED)+1):
            before=state()
            replace=os.replace
            calls=0
            def fail_once(a,b):
                nonlocal calls
                calls+=1
                if calls==fail_at:
                    raise OSError('I1 injected')
                replace(a,b)
            try:
                with mock_patch.object(os,'replace',fail_once):
                    install(undo)
            except OSError as e:
                check(str(e)=='I1 injected' and state()==before,'rollback mismatch')
            else:
                raise AssertionError('injection did not fail')
        install(undo)
        rejected(install,undo)
        check(state()==(start if undo else {**start,**trial}),'wrong installed state')
    print('Lean optional installer rejected baseline, job, duplicates, partial, MSL drift, foreign staging')
    print('Lean apply/revert 5 changed files, all 10 replacement faults rolled back byte-exact, public sources untouched')


if __name__=='__main__':
    run()
