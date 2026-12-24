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
    for name in patch.PIN:
        (apple/name).write_bytes((patch.D/'baseline/src218'/patch.APPLE/name).read_bytes())
    original = state()
    rejected(base['apply_hooks'],root)
    base['apply'](root)
    rejected(base['apply'],root)
    staged = state()
    rejected(base['revert_hooks'],root)
    for fail_at in (1,2,3):
        replace = os.replace
        calls = 0
        def fail_hook(a,b):
            nonlocal calls
            calls += 1
            if calls == fail_at:
                raise OSError('hook fault')
            replace(a,b)
        try:
            with mock_patch.object(os,'replace',fail_hook):
                base['apply_hooks'](root)
        except OSError as e:
            check(str(e)=='hook fault' and state()==staged,'hook rollback mismatch')
        else:
            raise AssertionError('hook fault missed')
    foreign = apple/'host.rs.i1-new'
    def reuse_name(a,b):
        replace(a,b)
        if a==foreign:
            foreign.write_bytes(b'new owner')
    with mock_patch.object(os,'replace',reuse_name):
        base['apply_hooks'](root)
    check(foreign.exists() and foreign.read_bytes()==b'new owner','new staging owner lost')
    foreign.unlink()
    base['apply_hooks'](root)
    rejected(base['revert'],root)
    start = state()
    check(start=={name:(HERE/'full'/patch.APPLE/name).read_bytes()
                  for name in (*patch.PIN,*normal)},'base installation mismatch')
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
    base['revert_hooks'](root)
    check(state()==staged,'I1 hook removal mismatch')
    base['revert'](root)
    check(state()==original,'I1 base removal mismatch')
    print('I1 default installer roundtrip, duplicate, wrong order, 3 hook faults and reused staging')
    print('Lean optional installer rejected baseline, job, duplicates, partial, MSL drift, foreign staging')
    print('Lean apply/revert 5 changed files, all 10 replacement faults rolled back byte-exact, public sources untouched')


if __name__=='__main__':
    run()
