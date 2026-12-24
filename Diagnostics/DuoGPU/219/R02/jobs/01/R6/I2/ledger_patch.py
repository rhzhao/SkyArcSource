"""Optional fixed VS/VO collector. Based on R6/V3 barrier plus the R5/C03 close."""
from pathlib import Path
import runpy

HERE=Path(__file__).resolve().parent
P=runpy.run_path(str(HERE/'patch.py'))
D=P['D']
FLIGHT=P['FLIGHT']


def transform(src,undo=False,*,c03=None):
    if c03 is not None and (type(c03) is not int or c03 not in (5,6)):
        raise ValueError('Unknown C03 revision')
    start='def record(device, output, run, opts):'
    deadline='            deadline = time.monotonic() + 700'
    read="                lines = log.read_text(errors='replace').splitlines()"
    detach='            if proc.poll() is None:'
    waited='                proc.wait(timeout=15)'
    copied="                            str(output / 'data'), '--timeout', '220'], check=True)"
    if not undo and ('V219 closed' in src or 'def barrier(' in src or '--experiment219' not in src):
        raise ValueError('Apply after I2 and without another ledger collector')
    guard="""    if opts.mode in ('nora-stages','nora-photos') and getattr(opts,'arm','') in ('VS','VO'):
        raise RuntimeError('Install I2 ledger_patch before fixed VS/VO capture')"""
    edits=[
        (guard,"""    ledger = opts.mode in ('nora-stages','nora-photos') and getattr(opts,'arm','') in ('VS','VO')
    ledger_variant(opts)
    if getattr(opts,'v3_proof',False) and (opts.mode!='nora-stages' or not ledger or opts.arm!='VO'):
        raise ValueError('Proof requires fixed VO stages')"""+(
            '' if c03 is None else f'\n    if ledger: opts.v3_c03_revision={c03}')),
        (start,(HERE/'ledger_guard.py').read_text()+'\n\n'+start),
        (deadline,deadline+"""
            expires = None
            previous = b''"""),
        (read,"""                if ledger:
                    status=proc.poll()
                    if status not in (None,0):
                        raise RuntimeError('Console exited with error')
                    snapshot=log.read_bytes()
                    if not snapshot.startswith(previous):
                        raise RuntimeError('Truncated or replaced console')
                    previous=snapshot
                    seal,expires=ledger_receipt(snapshot,opts,run,time.monotonic(),expires,status==0)
                    if seal is not None:
                        break
                    time.sleep(.1 if expires is not None else 1)
                    continue
"""+read),
        (copied,copied+"""
            if ledger:
                status=proc.poll()
                tail=log.read_bytes()
                again,_=ledger_receipt(tail,opts,run,time.monotonic(),exited=status==0)
                if status not in (None,0) or again!=seal or not tail.startswith(snapshot):
                    raise RuntimeError('Ledger changed during collection')
                ledger_files(output/'data',opts,run,seal,ledger_state(tail))"""),
        (detach,"""            console_status=proc.poll()
            if console_status is None:"""),
        (waited,"""                console_status=proc.wait(timeout=15)
    if ledger:
        # The logger has now closed its file descriptor. Do not overlook a
        # duplicate or stale terminal message emitted during file inspection.
        final=log.read_bytes()
        if (type(console_status) is not int or console_status!=0 or not final.startswith(tail)
                or ledger_receipt(final,opts,run,0,exited=True)[0]!=seal):
            raise RuntimeError('Invalid final console state')""")]
    for a,b in (reversed(edits) if undo else edits):
        src=P['sub'](src,b if undo else a,a if undo else b)
    compile(src,FLIGHT,'exec')
    return src


def after_flush(flight,*,c03=None):
    return transform(flight,c03=c03)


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
