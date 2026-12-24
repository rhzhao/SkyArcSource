def _v_prefix(lines, mode, run, now, expires=None, exited=False):
    """Pure transition on complete log lines. Caller owns the clock and process."""
    import math
    import re
    if not math.isfinite(now) or (expires is not None and
            (not math.isfinite(expires) or not 0 < expires-now <= 5)):
        raise TimeoutError("V219 terminal marker missing or late")
    if not re.fullmatch("[A-Za-z0-9-]{1,48}",run) or mode not in ("nora-stages","nora-photos"):
        raise ValueError("invalid fixed V219 request")
    if any(token in s for s in lines for token in ("Duo save error","Duo photo error","Duo219 stale","Duo219 unbound","Metal submission error",
                         "Metal render target allocation failed","V3 INVALID","V1 invalid",
                         "V1 staging rejected","V1 receipt unavailable","V1 plan rejected",
                         "Duo capture allocation failed")):
        raise RuntimeError("V219 error precedes collection")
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
    def invalid(_):
        raise ValueError('Nonfinite receipt')
    return json.loads(raw,object_pairs_hook=fields,parse_constant=invalid)


def ledger_receipt(raw,opts,run,now,expires=None,exited=False):
    import re
    if (not isinstance(raw,bytes) or len(raw)>4194304 or type(exited) is not bool
            or not isinstance(run,str) or getattr(opts,'recover_run',None)
            or b'\x00' in raw or b'\r' in raw.removesuffix(b'\r').replace(b'\r\n',b'')):
        raise ValueError('Bad log, state or recovered run')
    proof=getattr(opts,'v3_proof',False)
    ledger_variant(opts)
    if opts.arm not in ('VS','VO') or proof and (opts.arm!='VO' or opts.mode!='nora-stages'):
        raise ValueError('Invalid ledger mode')
    # Split only on LF. A trailing CR alone is never a completed record.
    parts=raw.split(b'\n')
    lines=[s.removesuffix(b'\r').decode(errors='replace') for s in parts[:-1]]
    markers=('Duo start','Duo done','V219 closed','Duo219 closed','Duo219 stale','Duo219 unbound')
    if any(any(m in line and not line.startswith(m) for m in markers) for line in lines):
        raise RuntimeError('Embedded terminal marker')
    # A split last line starts the short deadline but never authorizes copy.
    partial_done=parts[-1].startswith(b'Duo done') and not any(s.startswith('Duo done') for s in lines)
    if partial_done and expires is not None and not 0 < expires-now <= 5:
        raise TimeoutError('Incomplete Duo done record')
    ready,deadline=_v_prefix(lines,opts.mode,run,now,None if partial_done else expires,exited)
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
    keys=set('schema valid lock registered expected missing duplicate late parts requested actual seal'.split())
    if (type(state) is not dict or set(state) not in (keys,keys|{'unexpected'})
            or state.get('unexpected',[])!=[]):
        raise ValueError('Wrong public close fields')
    revision=getattr(opts,'v3_c03_revision',None)
    if revision is not None and (type(revision) is not int or revision!=(6 if 'unexpected' in state else 5)):
        raise ValueError('Wrong terminal revision')
    expected=['V1','V3'] if proof else ['V1']
    if not (type(state['schema']) is int and state['schema']==2 and state['valid'] is True
            and state['lock']=='ok' and state['late']==state['missing']==state['duplicate']==[]
            and state['expected']==expected
            and type(state['parts']) is list and all(type(p) is dict and set(p)=={'name','ok','artifacts'} and type(p.get('artifacts')) is list for p in state['parts'])
            and state['requested']==state['actual']==opts.arm
            and re.fullmatch('[a-f0-9]{16}',state['seal'])
            and type(state['registered']) is int and state['registered']==len(state['parts'])
            and all(p['ok'] is True for p in state['parts'])
            and [p['name'] for p in state['parts']]==expected):
        raise RuntimeError('Invalid registration, verdict or arm')
    ledger_artifacts(state,opts)
    return state['seal'],now+5 if expires is None else expires


def ledger_state(raw):
    return ledger_json(next(s for s in raw.split(b'\n') if s.startswith(b'Duo219 closed '))[14:])


def ledger_variant(opts):
    if any(type(getattr(opts,k,False)) is not bool for k in ('v3_proof','v3_hiz','v3_merge')):
        raise ValueError('Invalid probe flag type')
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


def ledger_files(data,opts,run,seal,state=None):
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
    check(type(state) is dict)
    expected=['V1','V3'] if getattr(opts,'v3_proof',False) else ['V1']
    check(state['seal']==seal and [p['name'] for p in state['parts']]==expected
          and all(p['artifacts'] for p in state['parts']))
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
    check(type(lab.get('seal_version')) is int and lab['seal_version']==2)
    check(lab['build_scope'] in ('strict','legacy') and re.fullmatch('[0-9a-f]{64}',lab['build_manifest']))
    check(meta['run']==run and meta['mode']==opts.mode and type(meta['rows']) is int and meta['rows']==690 and
          meta['interrupted'] is False and meta['recovery'] is False and
          lab['requested']==lab['actual']==opts.arm and lab['partial']=='' and lab['seal']==seal)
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
        show=float(f['present_s'])
        check(t['serial']==x['serial']==str(i) and f['status']=='4' and t['present_seen']=='1'
              and math.isfinite(show) and show>=0 and t['displayed']==str(int(show>0)))
    v1=plain('v1.frames.csv').decode('ascii').split('\n')
    check(len(v1)==692 and not v1[-1] and v1[0]==
          'serial,arm,pages,compact,parents,draws,batches,candidates,tris,candidate_tris,uploads,parent_hash,a_hash,merged_hash,valid')
    for i,line in enumerate(v1[1:-1],1):
        cells=line.split(',')
        check(len(cells)==15 and cells[:2]==[str(i),opts.arm] and cells[-1]=='1')
        # write_row emits eight unsigned counts, then four padded hex IDs.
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
