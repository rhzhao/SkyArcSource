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


def ledger_json(raw):
    import json
    def fields(items):
        obj=dict(items)
        if len(obj)!=len(items):
            raise ValueError('Duplicate ledger key')
        return obj
    return json.loads(raw,object_pairs_hook=fields)


def ledger_receipt(raw,opts,run,now,expires=None,exited=False):
    import re
    proof=getattr(opts,'v3_proof',False)
    if opts.arm not in ('VS','VO') or proof and (opts.arm!='VO' or opts.mode!='nora-stages'):
        raise ValueError('Invalid ledger mode')
    # Split only on LF. A trailing CR alone is never a completed record.
    parts=raw.split(b'\n')
    lines=[s.removesuffix(b'\r').decode(errors='replace') for s in parts[:-1]]
    if exited:
        raise RuntimeError('Console exited before collection')
    # A split last line starts the short deadline but never authorizes copy.
    partial_done=parts[-1].startswith(b'Duo done') and not any(s.startswith('Duo done') for s in lines)
    if partial_done and expires is not None and not 0 < expires-now <= 5:
        raise TimeoutError('Incomplete Duo done record')
    ready,deadline=barrier(lines,opts.mode,run,now,None if partial_done else expires,exited)
    expires=(now+5 if expires is None else expires) if partial_done else deadline
    closed=[(i,s) for i,s in enumerate(lines) if s.startswith('Duo219 closed')]
    if not closed:
        return None,expires if expires is not None or not ready else now+5
    if len(closed)!=1 or not ready or closed[0][0]<=lines.index('V219 closed valid=true'):
        raise RuntimeError('Duplicate or premature public close')
    line=closed[0][1]
    if not line.startswith('Duo219 closed ') or '\r' in line or parts[-1].startswith(
            (b'Duo start',b'Duo done',b'V219 closed',b'Duo219 closed',b'V3 INVALID')):
        raise RuntimeError('Broken or conflicting public close')
    state=ledger_json(line[len('Duo219 closed '):])
    expected=['V1','V3'] if proof else ['V1']
    if not (type(state['schema']) is int and state['schema']==1 and state['valid'] is True
            and state['requested']==state['actual']==opts.arm
            and re.fullmatch('[a-f0-9]{16}',state['seal'])
            and type(state['registered']) is int and state['registered']==len(state['parts'])
            and all(p['ok'] is True for p in state['parts'])
            and sorted(p['name'] for p in state['parts'])==expected):
        raise RuntimeError('Invalid registration, verdict or arm')
    return state['seal'],expires


def ledger_files(data,opts,run,seal):
    import zlib
    def check(ok):
        if not ok:
            raise ValueError('Missing, stale or incomplete final ledger')
    check(data.is_dir() and data.resolve(strict=True)==data.absolute())
    for p in data.rglob('*'):
        check(not p.is_symlink() and not p.name.endswith(('.part','.invalid')))
    def plain(name):
        p=data/name
        check(p.is_file() and not p.is_symlink() and p.stat().st_size>0)
        if name in ('nora219.json','v1.frames.csv','flight.csv','nora.csv','route218.csv','v3.seal'):
            check(p.stat().st_size<=4*1024*1024)
        return p.read_bytes()
    meta=ledger_json(plain('nora219.json'))
    lab=meta['lab']
    check(meta['run']==run and meta['mode']==opts.mode and meta['rows']==690 and
          meta['interrupted'] is False and not meta['recovery'] and
          lab['requested']==lab['actual']==opts.arm and lab['partial']=='' and lab['seal']==seal)
    for name in ('flight.csv','nora.csv','route218.csv'):
        body=plain(name)
        check(body.count(b'\n')==691 and body.endswith(b'\n') and
              meta['files_crc32'][name]==f'{zlib.crc32(body):08x}')
    v1=plain('v1.frames.csv').decode('ascii').split('\n')
    check(len(v1)==692 and not v1[-1] and v1[0]==
          'serial,arm,pages,compact,parents,draws,batches,candidates,tris,candidate_tris,uploads,parent_hash,a_hash,merged_hash,valid')
    for i,line in enumerate(v1[1:-1],1):
        cells=line.split(',')
        check(len(cells)==15 and cells[:2]==[str(i),opts.arm] and cells[-1]=='1')
    if getattr(opts,'v3_proof',False):
        check(plain('v3.seal')==f'VO,690,{run}\n'.encode())
        for k in ('controls','frames','pages','rows','groups'):
            p=data/('v3.'+k+'.csv')
            check(p.is_file() and not p.is_symlink() and p.stat().st_size>0)
    else:
        check(not any(data.glob('v3.*')))
