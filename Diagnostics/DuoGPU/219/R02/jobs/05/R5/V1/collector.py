"""I2 handoff. No runner, file IO, device or clock. after_flush returns text only."""
import inspect
import textwrap


def barrier(text, mode, run, now, expires=None, exited=False):
    """Inspect a cumulative console snapshot. Return (may_copy, deadline).
    The host supplies monotonic values. No incomplete line counts as a marker.
    """
    import math
    import re
    if not re.fullmatch('[A-Za-z0-9-]{1,48}', run) or mode not in ('nora-stages','nora-photos'):
        raise ValueError('invalid V219 fixed run identity')
    if not math.isfinite(now) or (expires is not None and
            not (math.isfinite(expires) and expires-5.0 <= now < expires)):
        raise TimeoutError('V219 final marker absent, clock regressed or late')
    starts = done = closed = 0
    for line in text.rpartition('\n')[0].splitlines():
        if line.startswith(('Duo save error','Duo photo error','Duo219 stale',
                            'Metal submission error','Metal render target allocation failed',
                            'V1 invalid','V1 staging rejected','V1 receipt unavailable',
                            'V1 plan rejected','V3 INVALID','Duo capture allocation failed')):
            raise RuntimeError('V219 rejected or interrupted trial')
        if line.startswith('Duo start'):
            if starts or not re.fullmatch(fr'Duo start mode={mode} run={run} legs=[1-9][0-9]*',line):
                raise RuntimeError('V219 wrong or duplicate start')
            starts = 1
        elif line.startswith('Duo done'):
            if not starts or done or line!='Duo done rows=690 interrupted=false':
                raise RuntimeError('V219 invalid completion')
            done = 1
        elif line.startswith('V219 closed'):
            if not done or closed or line!='V219 closed valid=true':
                raise RuntimeError('V219 invalid ledger close')
            closed = 1
    if expires is not None and not done:
        raise RuntimeError('V219 truncated console')
    if closed:
        return True,expires
    if exited:
        raise RuntimeError('V219 console exited without ledger close')
    return False,now+5.0 if done and expires is None else expires


def after_flush(flight):
    """I2 may use this *or* V3's hook, once. Non-ledger captures are unchanged."""
    def one(s,a,b):
        if s.count(a)!=1:
            raise ValueError('I2 collector anchor missing or ambiguous')
        return s.replace(a,b)
    if 'V219 closed' in flight or 'def barrier(' in flight:
        raise ValueError('another final ledger barrier is installed')
    deadline='            deadline = time.monotonic() + 700'
    read="                lines = log.read_text(errors='replace').splitlines()"
    done=r"""                if any(re.fullmatch(r'Duo done rows=\d+ interrupted=false', s) for s in lines):
                    break"""
    if not (flight.index(deadline)<flight.index(read)<flight.index(done)<
            flight.index('# Keep the console attached')<flight.index("device', 'copy', 'from",flight.index(done))):
        raise ValueError('I2 collector order changed')
    setup=textwrap.indent(inspect.getsource(barrier),' '*12)+"""
            expires219 = None
            fixed219 = (opts.mode in ('nora-stages','nora-photos')
                        and getattr(opts,'arm','') in ('VS','VO'))
"""
    flight=one(flight,deadline,setup+deadline)
    flight=one(flight,read,"""                console219 = log.read_text(errors='replace')
                lines = console219.splitlines()""")
    return one(flight,done,"""                if fixed219:
                    ready219, expires219 = barrier(console219,opts.mode,run,time.monotonic(),
                                                  expires219,proc.poll() is not None)
                    if ready219:
                        break
                    time.sleep(1)
                    continue
"""+done)
