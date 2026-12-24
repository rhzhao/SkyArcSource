"""Optional I2 handoff. Pure text only; no writes, launch or device access."""
def one(src,anchor,replacement):
    if src.count(anchor)!=1:
        raise ValueError('I2 argument forwarding anchor drift')
    return src.replace(anchor,replacement)


def forward(nora_source, flight_source):
    """I2 owner may apply to its *already transformed* strings in a diagnostic clone."""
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
    select="        args += ['--experiment219', opts.arm]"
    flight_source=one(flight_source,select,select+"""
        if getattr(opts,'v3_proof',False):
            if opts.mode!='nora-stages' or opts.arm!='VO':
                raise ValueError('V3 only supports VO stages')
            args.append('--v3-proof')
            if getattr(opts,'v3_hiz',False):
                args.append('--v3-hiz')""")
    return nora_source,flight_source


def barrier(lines, mode, run, now, expires=None, exited=False):
    """Pure transition on complete log lines. Caller owns the clock and process."""
    import math
    import re
    if not math.isfinite(now) or (expires is not None and
            (not math.isfinite(expires) or not 0 < expires-now <= 5)):
        raise TimeoutError("V219 terminal marker missing or late")
    if not re.fullmatch("[A-Za-z0-9-]{1,48}",run) or mode not in ("nora-stages","nora-photos"):
        raise ValueError("invalid fixed V219 request")
    if any(s.startswith(("Duo save error","Duo photo error","Duo219 stale","Metal submission error",
                         "Metal render target allocation failed","V3 INVALID","V1 invalid",
                         "V1 staging rejected","V1 receipt unavailable","V1 plan rejected",
                         "Duo capture allocation failed")) for s in lines):
        raise RuntimeError("V219 error precedes collection")
    starts = [(i,s) for i,s in enumerate(lines) if s.startswith("Duo start")]
    done = [(i,s) for i,s in enumerate(lines) if s.startswith("Duo done")]
    close = [(i,s) for i,s in enumerate(lines) if s.startswith("V219 closed")]
    if (len(starts)>1 or len(done)>1 or len(close)>1 or
            starts and not re.fullmatch(fr"Duo start mode={mode} run={run} legs=[1-9][0-9]*", starts[0][1]) or
            done and (not starts or starts[0][0]>=done[0][0] or done[0][1]!="Duo done rows=690 interrupted=false") or
            close and (not done or done[0][0]>=close[0][0] or close[0][1]!="V219 closed valid=true") or
            expires is not None and not done):
        raise RuntimeError("V219 conflicting, missing or out-of-order receipt")
    if close:
        return True, expires
    if exited:
        raise RuntimeError("console exited before terminal receipt")
    return False, now+5 if done and expires is None else expires


def after_flush(flight):
    """I2 may apply once, only to a separate text snapshot. Never launches anything."""
    import inspect
    if 'V219 closed' in flight or 'def barrier(' in flight:
        raise ValueError("duplicate close barrier")
    start='            deadline = time.monotonic() + 700'
    stop="                if any(s.startswith(stop) for s in lines):"
    marker=r"""                if any(re.fullmatch(r'Duo done rows=\d+ interrupted=false', s) for s in lines):
                    break"""
    if not flight.index(start)<flight.index(marker)<flight.index(stop)<flight.index("device', 'copy', 'from",flight.index(start)):
        raise ValueError("collector copy order drift")
    before="""            expires = None
            ledger = opts.mode in ('nora-stages','nora-photos') and getattr(opts,'arm','') in ('VS','VO')
            def checked_barrier(lines,mode,run,now,expires,exited):
"""
    body=inspect.getsource(barrier).split('\n',1)[1]
    before+=''.join('            '+line+'\n' for line in body.splitlines())
    flight=one(flight,start,before+start)
    read="                lines = log.read_text(errors='replace').splitlines()"
    flight=one(flight,read,"""                text = log.read_text(errors='replace')
                lines = (text.rpartition('\\n')[0] if ledger else text).splitlines()""")
    flight=one(flight,marker,"""                if ledger:
                    ready,expires=checked_barrier(lines,opts.mode,run,time.monotonic(),expires,proc.poll() is not None)
                    if ready:
                        break
                elif """+marker.split('if ',1)[1])
    return one(flight,stop,"                if not ledger and any(s.startswith(stop) for s in lines):")
