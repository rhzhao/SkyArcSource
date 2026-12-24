"""Optional R4 I1 layer. Call apply(clone) after C03 and revert(clone) before I1 removal."""
from pathlib import Path
import os
import runpy

HERE = Path(__file__).resolve().parent
CHANGED = ('meter.rs', 'meter/plan.rs', 'meter/verify.rs', 'meter/report.rs', 'meter/worker.rs')


def pairs(base):
    normal = base['payload']()
    trial = {name: (HERE/'lean/full'/base['APPLE']/name).read_bytes() for name in normal}
    if tuple(n for n in normal if normal[n] != trial[n]) != CHANGED:
        raise ValueError('Unexpected lean layer scope')
    pins = ''.join(f"{base['sha'](data)}  {root}/{base['APPLE']}/{name}\n"
                   for root, tree in (('full',normal),('lean/full',trial))
                   for name, data in tree.items())
    if pins != (HERE/'lean/runtime.sha256').read_text():
        raise ValueError('I1 runtime manifest mismatch')
    return normal, trial


def publish(changes):
    stages = {}
    written = []
    try:
        for dst, (_, data) in changes.items():
            stage = dst.with_name(dst.name+'.i1-lean-new')
            with stage.open('xb') as stream:
                stages[dst] = stage
                stream.write(data)
        for dst, stage in stages.items():
            if dst.is_symlink() or dst.read_bytes() != changes[dst][0]:
                raise ValueError('Source changed before replace: '+str(dst))
            os.replace(stage, dst)
            written.append(dst)
            stages[dst] = None  # staging path was consumed, no longer owned
    except BaseException:
        for dst in reversed(written):
            if dst.is_symlink() or dst.read_bytes() != changes[dst][1]:
                raise ValueError('Concurrent change, rollback blocked: '+str(dst))
            stage = dst.with_name(dst.name+'.i1-lean-new')
            with stage.open('xb') as stream:
                stages[dst] = stage
                stream.write(changes[dst][0])
            os.replace(stage, dst)
            stages[dst] = None
        raise
    finally:
        for stage in stages.values():
            if stage is not None and not stage.is_symlink():
                stage.unlink(missing_ok=True)


def change(root, undo, base):
    apple = base['private'](root)
    base['check_hook_set']({rel:(Path(root)/rel).read_text() for rel in base['HOOK_MARKERS']}, True)
    ui = (apple/'ui.rs').read_text()
    base['frozen']('ui.rs',base['transform']('ui.rs',ui,True))
    before, after = pairs(base)
    if undo:
        before, after = after, before
    for name, data in before.items():
        if (apple/name).read_bytes() != data:
            raise ValueError('R4 I1 source mismatch or duplicate operation: '+name)
    publish({apple/name:(before[name],after[name]) for name in CHANGED})


def apply(root):
    change(root,False,runpy.run_path(str(HERE/'patch.py')))


def revert(root):
    change(root,True,runpy.run_path(str(HERE/'patch.py')))
