"""Optional fixed VS/VO collector. Based on R5/V3 barrier plus the R4/C03 close."""
from pathlib import Path
import runpy

HERE=Path(__file__).resolve().parent
P=runpy.run_path(str(HERE/'patch.py'))
D=P['D']
FLIGHT=P['FLIGHT']


def transform(src,undo=False):
    start='def record(device, output, run, opts):'
    deadline='            deadline = time.monotonic() + 700'
    read="                lines = log.read_text(errors='replace').splitlines()"
    copied="                            str(output / 'data'), '--timeout', '220'], check=True)"
    if not undo and ('V219 closed' in src or 'def barrier(' in src or '--experiment219' not in src):
        raise ValueError('Apply after I2 and without another ledger collector')
    guard="""    if opts.mode in ('nora-stages','nora-photos') and getattr(opts,'arm','') in ('VS','VO'):
        raise RuntimeError('Install I2 ledger_patch before fixed VS/VO capture')"""
    edits=[
        (guard,"    ledger = opts.mode in ('nora-stages','nora-photos') and getattr(opts,'arm','') in ('VS','VO')"),
        (start,(HERE/'ledger_guard.py').read_text()+'\n\n'+start),
        (deadline,deadline+"""
            expires = None"""),
        (read,"""                if ledger:
                    seal,expires=ledger_receipt(log.read_bytes(),opts,run,time.monotonic(),expires,
                                                proc.poll() is not None)
                    if seal is not None:
                        break
                    time.sleep(.1 if expires is not None else 1)
                    continue
"""+read),
        (copied,copied+"""
            if ledger:
                again,_=ledger_receipt(log.read_bytes(),opts,run,time.monotonic())
                if again!=seal:
                    raise RuntimeError('Ledger changed during collection')
                ledger_files(output/'data',opts,run,seal)""")]
    for a,b in (reversed(edits) if undo else edits):
        src=P['sub'](src,b if undo else a,a if undo else b)
    compile(src,FLIGHT,'exec')
    return src


def after_flush(flight):
    return transform(flight)


def change(root,undo):
    root=Path(root).absolute()
    path=root/FLIGHT
    if ((D/'work') not in root.parents or root.relative_to(D/'work').parts[0].casefold()
            in ('app','mix-dry222a','dry222a') or path.resolve(strict=True)!=path
            or not path.is_file() or path.stat().st_nlink!=1):
        raise ValueError('Expected private flight script')
    old=path.read_bytes().decode()
    new=transform(old,undo)
    if transform(new,not undo)!=old:
        raise ValueError('Irreversible barrier')
    P['atomic_write'](path,new)


def apply(root):
    change(root,False)


def revert(root):
    change(root,True)
