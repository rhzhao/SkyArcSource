"""V1 fixed diagnostics only. Pure checks and reversible I2 source transformation.

Adapted from reviews/R6/01/input/I2/ledger_guard.py and ledger_patch.py.
Only the two-terminal entry points below authorize the copy. No activity
on import and no device, clock or client in this module.
"""
from pathlib import Path

# BEGIN FIXED CHECKS
def _v219_only(lines, mode, run, now, expires=None, exited=False):
    """Pure transition on complete log lines. Caller owns the clock and process."""
    import math
    import re
    if not math.isfinite(now) or (expires is not None and
            (not math.isfinite(expires) or not 0 < expires-now <= 5)):
        raise TimeoutError("V219 terminal marker missing or late")
    if not re.fullmatch("[A-Za-z0-9-]{1,48}",run) or mode not in ("nora-stages","nora-photos"):
        raise ValueError("invalid fixed V219 request")
    starts = [(i,s) for i,s in enumerate(lines) if s.startswith("Duo start")]
    done = [(i,s) for i,s in enumerate(lines) if s.startswith("Duo done")]
    close = [(i,s) for i,s in enumerate(lines) if s.startswith("V219 closed")]
    if (len(starts)>1 or len(done)>1 or len(close)>1 or
            starts and not re.fullmatch(fr"Duo start mode={mode} run={run} legs=1", starts[0][1]) or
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
    def invalid(s):
        raise ValueError('Non-finite ledger value')
    return json.loads(raw,object_pairs_hook=fields,parse_constant=invalid)


def ledger_revision(opts):
    rev=getattr(opts,'v3_c03_revision',None)
    if type(rev) is not int or rev not in (5,6):
        raise ValueError('Explicit C03 terminal revision 5 or 6 required')
    return rev


def _i2_check(raw,opts,run,now,expires=None,exited=False):
    import re
    proof=getattr(opts,'v3_proof',False)
    ledger_revision(opts)
    ledger_variant(opts)
    if opts.arm not in ('VS','VO') or proof and (opts.arm!='VO' or opts.mode!='nora-stages'):
        raise ValueError('Invalid ledger mode')
    # Split only on LF. A trailing CR alone is never a completed record.
    parts=raw.split(b'\n')
    lines=[s.removesuffix(b'\r').decode(errors='replace') for s in parts[:-1]]
    markers=('Duo start','Duo done','V219 closed','Duo219 closed','Duo219 stale')
    if any(any(m in line and not line.startswith(m) for m in markers) for line in lines):
        raise RuntimeError('Embedded terminal marker')
    # A split last line starts the short deadline but never authorizes copy.
    partial_done=parts[-1].startswith(b'Duo done') and not any(s.startswith('Duo done') for s in lines)
    if partial_done and expires is not None and not 0 < expires-now <= 5:
        raise TimeoutError('Incomplete Duo done record')
    ready,deadline=_v219_only(lines,opts.mode,run,now,None if partial_done else expires,exited)
    expires=(now+5 if expires is None else expires) if partial_done else deadline
    closed=[(i,s) for i,s in enumerate(lines) if s.startswith('Duo219 closed')]
    if not closed:
        if exited:
            raise RuntimeError('Console exited before public close')
        return None,expires if expires is not None or not ready else now+5
    if len(closed)!=1 or not ready or closed[0][0]<=lines.index('V219 closed valid=true'):
        raise RuntimeError('Duplicate or premature public close')
    line=closed[0][1]
    if not line.startswith('Duo219 closed ') or '\r' in line or parts[-1]:
        raise RuntimeError('Broken or conflicting public close')
    state=ledger_json(line[len('Duo219 closed '):])
    ledger_verdict(state,opts)
    return state['seal'],expires if expires is not None else now+5


def ledger_verdict(state,opts):
    import re
    proof=getattr(opts,'v3_proof',False)
    keys=set('schema valid lock registered expected missing duplicate late parts requested actual seal'.split())
    if ledger_revision(opts)==6:
        keys.add('unexpected')
    if type(state) is not dict or set(state)!=keys or state.get('unexpected',[])!=[]:
        raise ValueError('Wrong public close fields')
    expected=['V1','V3'] if proof else ['V1']
    if not (type(state['schema']) is int and state['schema']==2 and state['valid'] is True
            and state['lock']=='ok' and state['late']==state['missing']==state['duplicate']==[]
            and type(state['expected']) is list and state['expected']==expected
            and type(state['parts']) is list and all(type(p) is dict and set(p)=={'name','ok','artifacts'} and type(p.get('artifacts')) is list for p in state['parts'])
            and state['requested']==state['actual']==opts.arm
            and re.fullmatch('[a-f0-9]{16}',state['seal'])
            and type(state['registered']) is int and state['registered']==len(state['parts'])
            and all(p['ok'] is True for p in state['parts'])
            and [p['name'] for p in state['parts']]==expected):
        raise RuntimeError('Invalid registration, verdict or arm')
    ledger_artifacts(state,opts)


def ledger_state(raw):
    return ledger_json(next(s for s in raw.split(b'\n') if s.startswith(b'Duo219 closed '))[14:])


def ledger_variant(opts):
    if any(type(getattr(opts,name,False)) is not bool for name in ('v3_proof','v3_hiz','v3_merge')):
        raise ValueError('Non-boolean probe option')
    hiz=getattr(opts,'v3_hiz',False)
    merge=getattr(opts,'v3_merge',False)
    if (hiz and merge) or ((hiz or merge) and not getattr(opts,'v3_proof',False)):
        raise ValueError('Require exactly one declared proof variant')
    return ('VB','vb') if hiz else ('VM','merge') if merge else ('VO',None)


def ledger_artifacts(state,opts=None):
    import re
    groups={'V1':{'v1.frames.csv'},'V3':{'v3.'+k+'.csv' for k in
            ('controls','frames','pages','rows','groups')}|{'v3.seal'}}
    _,extra=ledger_variant(opts)
    if extra:
        groups['V3'].add('v3.'+extra+'.csv')
    records={}
    for part in state['parts']:
        items=part['artifacts']
        for item in items:
            if type(item) is not dict or set(item)!={'file','bytes','crc32'}:
                raise ValueError('Wrong artifact fields')
            name=item['file']
            if (name not in groups[part['name']] or name in records or type(item['bytes']) is not int
                    or item['bytes']<=0 or not re.fullmatch('[0-9a-f]{8}',item['crc32'])):
                raise ValueError('Invalid ledger artifact')
            records[name]=item
        if items and len(items)!=len(groups[part['name']]):
            raise ValueError('Partial artifact list')
    return records


def _i2_files(data,opts,run,seal,state=None):
    import csv,io,math,re,zlib
    def check(ok):
        if not ok:
            raise ValueError('Missing, stale or incomplete final ledger')
    check(data.is_dir() and data.resolve(strict=True)==data.absolute())
    variant,extra=ledger_variant(opts)
    targets={'nora219.json','flight.csv','route218.csv','nora.csv','v1.frames.csv'}
    if opts.mode=='nora-stages':
        targets.add('stages.csv')
    else:
        targets.update(f'Nora-{i:02}.png' for i in range(1,6))
    if getattr(opts,'v3_proof',False):
        targets.update('v3.'+k+'.csv' for k in ('controls','frames','pages','rows','groups'))
        targets.add('v3.seal')
        if extra:
            targets.add('v3.'+extra+'.csv')
    window=getattr(opts,'motion219',None)
    if window is not None:
        check(opts.mode=='nora-photos' and re.fullmatch(r'[0-9]+-[0-9]+',window))
        lo,hi=map(int,window.split('-'))
        check(0<=lo<=hi<=629 and hi-lo<32)
        targets.update(f'Motion/frame-{i:04}.png' for i in range(lo,hi+1))
    paths=list(data.rglob('*'))
    check(not any(p.is_symlink() for p in paths))
    check({str(p.relative_to(data)) for p in paths}==targets|({'Motion'} if window else set()))
    for name in targets:
        p=data/name
        check(p.is_file() and p.stat().st_nlink==1 and p.stat().st_size>0)
    if state is not None:
        check(state['seal']==seal)
        for name,item in ledger_artifacts(state,opts).items():
            path=data/name
            check(path.stat().st_size==item['bytes'])
            crc=0
            with path.open('rb') as f:
                for chunk in iter(lambda:f.read(262144),b''):
                    crc=zlib.crc32(chunk,crc)
            check(item['crc32']==f'{crc:08x}')
    def plain(name):
        p=data/name
        check(p.is_file() and not p.is_symlink() and p.stat().st_size>0)
        if name in ('nora219.json','v1.frames.csv','flight.csv','nora.csv','route218.csv','v3.seal'):
            check(p.stat().st_size<=4*1024*1024)
        return p.read_bytes()
    meta=ledger_json(plain('nora219.json'))
    lab=meta['lab']
    check(all(type(v) is int and v==1 for v in (lab['schema'],meta['schema'])))
    check(type(meta['quality']) is int and meta['quality'] in (1,2))
    check(type(meta['period']) is int and meta['period'] in (0,1) and type(meta['rows']) is int)
    check(meta['recovery'] is False and isinstance(meta['build'],str) and meta['build'].isdigit() and int(meta['build'])>=221)
    check(lab['build_scope'] in ('strict','legacy') and re.fullmatch('[0-9a-f]{64}',lab['build_manifest']))
    check(meta['run']==run and meta['mode']==opts.mode and meta['rows']==690 and
          meta['interrupted'] is False and not meta['recovery'] and
          lab['requested']==lab['actual']==opts.arm and lab['partial']=='' and lab['seal']==seal)
    for control in ('quality','period'):
        expected=getattr(opts,control,None)
        check(expected is None or (type(expected) is int and meta[control]==expected))
    tables=[]
    for name in ('flight.csv','nora.csv','route218.csv'):
        body=plain(name)
        check(body.count(b'\n')==691 and body.endswith(b'\n') and
              meta['files_crc32'][name]==f'{zlib.crc32(body):08x}')
        reader=csv.DictReader(io.StringIO(body.decode('utf8'),newline=''))
        check(reader.fieldnames and len(set(reader.fieldnames))==len(reader.fieldnames))
        table=list(reader)
        check(len(table)==690 and all(None not in row and None not in row.values() for row in table))
        tables.append(table)
    for i,(f,t,x) in enumerate(zip(*tables),1):
        check(f['quality']==str(meta['quality']) and f['period']==str(meta['period']))
        show=float(f['present_s'])
        if t['present_seen']!='1':
            raise ValueError('Missing '+('final ' if i==690 else '')+'presentation callback at '+str(i))
        check(t['serial']==x['serial']==str(i) and f['status']=='4'
              and math.isfinite(show) and show>=0 and t['displayed']==str(int(show>0)))
    v1=plain('v1.frames.csv').decode('ascii').split('\n')
    check(len(v1)==692 and not v1[-1] and v1[0]==
          'serial,arm,pages,compact,parents,draws,batches,candidates,tris,candidate_tris,uploads,parent_hash,a_hash,merged_hash,valid')
    for i,line in enumerate(v1[1:-1],1):
        cells=line.split(',')
        check(len(cells)==15 and cells[:2]==[str(i),opts.arm] and cells[-1]=='1')
        for count,width in zip(cells[2:10],(64,64,64,64,32,32,64,64)):
            check(re.fullmatch(r'0|[1-9][0-9]{0,19}',count) and int(count)<1<<width)
        check(all(re.fullmatch('[0-9a-f]{16}',key) for key in cells[10:14]))
    if getattr(opts,'v3_proof',False):
        check(plain('v3.seal')==f'{variant},690,{run}\n'.encode())
        for p in data.glob('v3.*.csv'):
            with p.open('rb') as stream:
                stream.seek(-1,2)
                check(stream.read()==b'\n')
    else:
        check(not any(data.glob('v3.*')))


def ledger_receipt(raw,opts,run,now,expires=None,exited=False):
    """Validate the cumulative byte stream using the caller's one deadline."""
    if not isinstance(raw,bytes) or len(raw)>4194304 or not isinstance(run,str) or type(exited) is not bool:
        raise ValueError('Expected raw console bytes, run identity and exit flag')
    if getattr(opts,'recover_run',None):
        raise ValueError('No recovered trial')
    if any(token in raw for token in (b'Duo save error',b'Duo photo error',b'Duo219 stale',b'Metal submission error',
            b'Metal render target allocation failed',b'V3 INVALID',b'V1 invalid',b'V1 staging rejected',
            b'V1 receipt unavailable',b'V1 plan rejected',b'Duo capture allocation failed')):
        raise RuntimeError('Invalidated before collection')
    if b'\x00' in raw or b'\r' in raw.removesuffix(b'\r').replace(b'\r\n',b''):
        raise ValueError('Console control character')
    try:
        return _i2_check(raw,opts,run,now,expires,exited)
    except (KeyError,TypeError,AttributeError,OverflowError,RecursionError) as exc:
        raise ValueError('Invalid terminal fields') from exc


def ledger_inspect(data,opts,run,seal,state):
    """Check the exact I2 inventory including the declared proof variant."""
    if not isinstance(state,dict) or state.get('seal')!=seal:
        raise ValueError('Missing console seal')
    ledger_verdict(state,opts)
    _i2_files(data,opts,run,seal,state)
    lab=ledger_json((data/'nora219.json').read_bytes())['lab']
    if type(lab.get('seal_version')) is not int or lab['seal_version']!=2:
        raise ValueError('Unsupported generation seal')
    bound=[bool(part['artifacts']) for part in state['parts']]
    if any(bound) and not all(bound):
        raise ValueError('Partial producer binding')
    return bool(bound) and all(bound)


def ledger_files(data,opts,run,seal,state):
    if not ledger_inspect(data,opts,run,seal,state):
        raise ValueError('Missing terminal file binding')



def ledger_snapshot(data):
    if not data.is_dir() or data.resolve(strict=True)!=data.absolute():
        raise ValueError('Linked or missing receipt directory')
    # Capture *all* files, including the I2-owned stages/photos that have
    # no entry in the V1/V3 terminal lists. This is local copy stability
    # only. It cannot establish that the producer wrote the right pictures.
    import hashlib
    inventory=[]
    for file in sorted(data.rglob('*')):
        if file.is_symlink():
            raise ValueError('Linked receipt')
        if file.is_dir():
            continue
        if not file.is_file() or file.stat().st_nlink!=1:
            raise ValueError('Bad receipt file')
        identity=file.stat()
        h=hashlib.sha256()
        with file.open('rb') as stream:
            for block in iter(lambda:stream.read(262144),b''):
                h.update(block)
        inventory.append((file.relative_to(data).as_posix(),identity.st_dev,identity.st_ino,identity.st_size,h.digest()))
    if not inventory:
        raise ValueError('Empty receipt')
    return tuple(inventory)


def ledger_close_console(proc):
    """Never infer a successful detach from the numerical exit status."""
    import subprocess
    status=proc.poll()
    if status is not None:
        return 'observed',status
    # Choosing this branch is itself grounds to refuse. Process exit can race
    # terminate(), so even a subsequent zero is not a proven clean detach.
    try:
        proc.terminate()
        return 'cleanup_terminate',proc.wait(timeout=15)
    except (subprocess.TimeoutExpired,TimeoutError,OSError):
        try:
            proc.kill()
        except ProcessLookupError:
            pass
        except OSError:
            return 'cleanup_unreaped',None
        try:
            return 'cleanup_kill',proc.wait(timeout=15)
        except (subprocess.TimeoutExpired,TimeoutError,OSError):
            return 'cleanup_unreaped',None
# END FIXED CHECKS


def barrier(text,mode,run,now,expires=None,exited=False,*,arm,c03,proof=False,hiz=False,merge=False):
    """The caller must declare the arm and the actual probe request."""
    from types import SimpleNamespace
    opts=SimpleNamespace(mode=mode,arm=arm,v3_proof=proof,v3_hiz=hiz,v3_merge=merge,v3_c03_revision=c03)
    raw=text.encode('utf8') if isinstance(text,str) else text
    seal,end=ledger_receipt(raw,opts,run,now,expires,exited)
    return seal is not None,end


def _helpers():
    s=Path(__file__).read_text()
    return s.split('# BEGIN FIXED CHECKS\n',1)[1].split('# END FIXED CHECKS\n',1)[0]


def one(src,a,b):
    if src.count(a)!=1:
        raise ValueError('V1 flight anchor drift: '+a[:60])
    return src.replace(a,b)


def transform(src,undo=False,*,c03):
    if type(c03) is not int or c03 not in (5,6):
        raise ValueError('Unknown C03 revision')
    start='def record(device, output, run, opts):'
    deadline='            deadline = time.monotonic() + 700'
    read="                lines = log.read_text(errors='replace').splitlines()"
    detach='            if proc.poll() is None:'
    waited='                proc.wait(timeout=15)'
    copied="                            str(output / 'data'), '--timeout', '220'], check=True)"
    if not undo and ('Duo219 closed' in src or 'def ledger_receipt(' in src or 'V219 closed' in src or 'def barrier(' in src or '--experiment219' not in src):
        raise ValueError('Apply after I2 and without another ledger collector')
    if not (src.index(start)<src.index(deadline)<src.index(read)<src.index("# Keep the console attached")<
            src.index("device', 'copy', 'from",src.index(start))<src.index(copied)<src.index('proc.wait(timeout=15)',src.index(start))):
        raise ValueError('Unexpected collector copy order')
    guard="""    if opts.mode in ('nora-stages','nora-photos') and getattr(opts,'arm','') in ('VS','VO'):
        raise RuntimeError('Install I2 ledger_patch before fixed VS/VO capture')"""
    edits=[
        (guard,"""    ledger = opts.mode in ('nora-stages','nora-photos') and getattr(opts,'arm','') in ('VS','VO')
    if getattr(opts,'v3_proof',False) and (not ledger or opts.mode!='nora-stages' or opts.arm!='VO'):
        raise ValueError('V3 requires a fixed VO run')
    ledger_variant(opts)"""+f'\n    if ledger: opts.v3_c03_revision={c03}'),
        (start,_helpers()+'\n\n'+start),
        (deadline,deadline+"""
            expires = None
            snapshot = b''"""),
        (read,"""                if ledger:
                    status=proc.poll()
                    if status is not None and (type(status) is not int or status!=0):
                        raise RuntimeError('Console exited with error')
                    latest=log.read_bytes()
                    if not latest.startswith(snapshot):
                        raise RuntimeError('Log replaced before collection')
                    snapshot=latest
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
                if (status is not None and (type(status) is not int or status!=0)) or again!=seal or not tail.startswith(snapshot):
                    raise RuntimeError('Ledger changed during collection')
                first_inventory=ledger_snapshot(output/'data')
                ledger_files(output/'data',opts,run,seal,ledger_state(tail))"""),
        (detach,"""            if ledger:
                opts.v1_console_exit=ledger_close_console(proc)
            elif proc.poll() is None:"""),
        (waited,waited+"""
    if ledger:
        cause,console_status=opts.v1_console_exit
        final=log.read_bytes()
        if cause!='observed' or type(console_status) is not int or console_status!=0:
            raise RuntimeError(f'Unproven console exit, cause={cause}, exit={console_status!r}')
        if not final.startswith(tail) or ledger_receipt(final,opts,run,0,exited=True)[0]!=seal:
            raise RuntimeError('Invalid final console state')
        ledger_files(output/'data',opts,run,seal,ledger_state(final))
        if first_inventory!=ledger_snapshot(output/'data'):
            raise RuntimeError('Local receipt changed before console close')
        return console_status""")]
    for a,b in (reversed(edits) if undo else edits):
        src=one(src,b if undo else a,a if undo else b)
    compile(src,'duo-flight.py','exec')
    return src


def after_flush(flight,*,c03):
    result=transform(flight,c03=c03)
    if transform(result,True,c03=c03)!=flight:
        raise ValueError('Non-reversible V1 collector')
    return result
