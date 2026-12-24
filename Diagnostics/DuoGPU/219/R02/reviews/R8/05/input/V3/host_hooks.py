"""Optional I2 handoff. Pure text only; no writes, launch or device access."""
from hashlib import sha256
from pathlib import Path
import runpy
from types import SimpleNamespace

I2=Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/reviews/R7/01/input/I2')
PINS={
    'patch.py':'0f2f70fd256e0ed02706b32e532a55fbacd8a882667c44d6eea379a83513b5e3',
    'ledger_patch.py':'dd6b8373fde622cfd6e704c3e8cae2a54458b1c013d024e4233852545ec1fa85',
    'ledger_guard.py':'61415ffc36e986280a7180299d22e18eb74c9d447eb3b25ad399f2fa05ecc5cb',
    'duo-nora.py':'08d61f096fc3b4528642db1919589d4d3e4c874003ea90c0d0fd3eb74daa9fd1',
}


def pinned(name):
    p=I2/name
    if p.is_symlink() or sha256(p.read_bytes()).hexdigest()!=PINS[name]:
        raise ValueError('I2 drift '+name)
    return p


def one(src,anchor,replacement):
    if src.count(anchor)!=1:
        raise ValueError('I2 argument forwarding anchor drift')
    return src.replace(anchor,replacement)


def forward(nora_source, flight_source, *, merge=False):
    """I2 owner may apply to its *already transformed* strings in a diagnostic clone."""
    if nora_source!=pinned('duo-nora.py').read_text() or type(merge) is not bool:
        raise ValueError('expected I2 R7 and explicit VM build choice')
    if '--v3-proof' in nora_source or '--v3-proof' in flight_source:
        raise ValueError('V3 already forwarded')
    parse='    opts=parser.parse_args()'
    nora_source=one(nora_source, parse, """    parser.add_argument('--v3-proof',action='store_true')
    parser.add_argument('--v3-hiz',action='store_true')
    opts=parser.parse_args()
    if (opts.v3_proof or opts.v3_hiz) and (
            not opts.v3_proof or opts.mode!='nora-stages' or opts.arm!='VO' or
            opts.recover_run or opts.offline):
        parser.error('V3 requires nora-stages VO --v3-proof and a fresh run')""")
    # VM is a separate source variant. No new app switch.
    nora_source=one(nora_source,parse,parse+'\n    opts.v3_merge='+str(merge)+' and opts.v3_proof')
    nora_source=one(nora_source,'            opts.recover_run or opts.offline):',
                    '            opts.recover_run or opts.offline or (opts.v3_merge and opts.v3_hiz)):')
    select="        args += ['--experiment219', opts.arm]"
    flight_source=one(flight_source,select,select+"""
        if getattr(opts,'v3_proof',False):
            if opts.mode!='nora-stages' or opts.arm!='VO':
                raise ValueError('V3 only supports VO stages')
            args.append('--v3-proof')
            if getattr(opts,'v3_hiz',False):
                args.append('--v3-hiz')""")
    return nora_source,flight_source


def revision(c03):
    if type(c03) is not int or c03 not in (5,6):
        raise ValueError('explicit C03 terminal version 5 or 6 required')
    return c03


# This text is emitted inside the offline collector, never executed on import.
CONSOLE_SOURCE = """
def ledger_close_console(proc):
    # 'observed' means no local signal was requested. Neither a negative code
    # nor a caught signal returning zero identifies which party caused an exit.
    from subprocess import TimeoutExpired
    status=proc.poll()
    if status is not None:
        return 'observed',status
    try:
        proc.terminate()
    except ProcessLookupError:
        pass  # raced exit, still reap and refuse
    try:
        return 'cleanup_terminate',proc.wait(timeout=15)
    except (TimeoutExpired,TimeoutError):
        try:
            proc.kill()
        except ProcessLookupError:
            pass
        try:
            return 'cleanup_kill',proc.wait(timeout=15)
        except (TimeoutExpired,TimeoutError):
            return 'cleanup_unreaped',None


def ledger_snapshot(data):
    # Keep a local identity check for ancillary I2 files too. This complements
    # the two full CRC passes over V1/V3 and is not an archival signature.
    result={}
    for path in data.rglob('*'):
        stamp=path.lstat()
        result[str(path.relative_to(data))]=(stamp.st_dev,stamp.st_ino,stamp.st_size,
                                          stamp.st_mtime_ns,stamp.st_ctime_ns)
    if not result:
        raise ValueError('Empty collection')
    return result
"""


def guard_source():
    """Strict version binding in the receipt and file predicates, even for direct callers."""
    source=pinned('ledger_guard.py').read_text()
    source=one(source,"    if revision is not None and (type(revision) is not int or revision!=(6 if 'unexpected' in state else 5)):",
               "    if type(revision) is not int or revision!=(6 if 'unexpected' in state else 5):")
    source=one(source,"    proof=getattr(opts,'v3_proof',False)","""    rev=getattr(opts,'v3_c03_revision',None)
    if type(rev) is not int or rev not in (5,6):
        raise ValueError('Missing C03 revision')
    proof=getattr(opts,'v3_proof',False)""")
    source=one(source,"    check(data.is_dir() and data.resolve(strict=True)==data.absolute())","""    rev=getattr(opts,'v3_c03_revision',None)
    check(type(state) is dict and type(rev) is int and rev==(6 if 'unexpected' in state else 5))
    check(state.get('unexpected',[])==[] and state.get('seal')==seal)
    check(data.is_dir() and data.resolve(strict=True)==data.absolute())""")
    return source+CONSOLE_SOURCE


def guard():
    scope={}
    exec(compile(guard_source(),'frozen-I2-R7-with-required-version','exec'),scope)
    return scope


def ledger_receipt(raw,opts,run,now,expires=None,exited=False):
    revision(getattr(opts,'v3_c03_revision',None))
    return guard()['ledger_receipt'](raw,opts,run,now,expires,exited)


def barrier(text,mode,run,now,expires=None,exited=False,*,arm,c03,proof=False,hiz=False,merge=False):
    """Pure transition on cumulative bytes. Only a request to inspect files."""
    opts=SimpleNamespace(mode=mode,arm=arm,v3_proof=proof,v3_hiz=hiz,v3_merge=merge,
                         v3_c03_revision=revision(c03))
    raw=text.encode() if isinstance(text,str) else text
    seal,deadline=ledger_receipt(raw,opts,run,now,expires,exited)
    return seal is not None,deadline


def after_flush(flight,*,c03):
    """Pure text only. The original I2 wait result is kept until the last re-read."""
    revision(c03)
    if any(k in flight for k in ('def ledger_receipt(', 'V219 closed','def barrier(')):
        raise ValueError('duplicate collector')
    pinned('patch.py')
    guard_text=pinned('ledger_guard.py').read_text()
    transform=runpy.run_path(str(pinned('ledger_patch.py')))['transform']
    cooked=one(transform(flight,c03=c03),guard_text,guard_source())
    # Python False and 0.0 compare equal to 0. Never treat either as an exit code.
    cooked=one(cooked,"if status not in (None,0):","if status is not None and (type(status) is not int or status!=0):")
    cooked=one(cooked,"if status not in (None,0) or again!=seal or not tail.startswith(snapshot):",
               "if (status is not None and (type(status) is not int or status!=0)) or again!=seal or not tail.startswith(snapshot):")
    cooked=one(cooked,"""                ledger_files(output/'data',opts,run,seal,ledger_state(tail))
        finally:
            console_status=proc.poll()
            if console_status is None:
                proc.terminate()   # Detach the Mac logging process only.
                console_status=proc.wait(timeout=15)""","""                before_close=ledger_snapshot(output/'data')
                ledger_files(output/'data',opts,run,seal,ledger_state(tail))
        finally:
            if ledger:
                cause,console_status=ledger_close_console(proc)
                opts.v3_console_exit=(cause,console_status)
            elif proc.poll() is None:
                proc.terminate()   # Detach the Mac logging process only.
                proc.wait(timeout=15)""")
    cooked=one(cooked,"if (type(console_status) is not int or console_status!=0 or not final.startswith(tail)",
               "if (cause!='observed' or type(console_status) is not int or console_status!=0 or not final.startswith(tail)")
    cooked=one(cooked,"            raise RuntimeError('Invalid final console state')","""            raise RuntimeError(f'Invalid final console state, cause={cause}, exit={console_status!r}')
        ledger_files(output/'data',opts,run,seal,ledger_state(final))
        if before_close!=ledger_snapshot(output/'data'):
            raise ValueError('Collected file identity changed during close')
        return console_status""")
    anchors=[f'if ledger: opts.v3_c03_revision={c03}', 'seal,expires=ledger_receipt(snapshot',
             'if seal is not None:\n                        break',"device', 'copy', 'from",
             'again,_=ledger_receipt(tail',"ledger_files(output/'data',opts,run,seal,ledger_state(tail))",
             'cause,console_status=ledger_close_console(proc)', 'opts.v3_console_exit=(cause,console_status)',
             'final=log.read_bytes()', 'type(console_status) is not int or console_status!=0',
             'ledger_receipt(final,',"ledger_files(output/'data',opts,run,seal,ledger_state(final))",
             'return console_status']
    if any(cooked.count(a)!=1 for a in anchors) or [cooked.index(a) for a in anchors]!=sorted(cooked.index(a) for a in anchors):
        raise ValueError('collector ordering drift')
    compile(cooked,'offline-flight-text','exec')
    return cooked
