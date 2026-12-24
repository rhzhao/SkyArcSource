from pathlib import Path
p=Path('ledger_guard.py')
s=p.read_text().replace('    if exited:\n        raise RuntimeError(\'Console exited before collection\')\n','')
s=s.replace('    if not closed:\n        return',"""    if not closed:
        if exited:
            raise RuntimeError('Console exited before public close')
        return""")
s=s.replace("""or parts[-1].startswith(
            (b'Duo start',b'Duo done',b'V219 closed',b'Duo219 closed',b'V3 INVALID')):""","""or parts[-1]:""")
s=s.replace("    if not (type(state['schema']) is int and state['schema']==1 and state['valid'] is True", """    if not (type(state['schema']) is int and state['schema']==2 and state['valid'] is True
            and state['lock']=='ok' and state['late']==state['missing']==state['duplicate']==[]
            and type(state['expected']) is list and sorted(state['expected'])==expected
            and type(state['parts']) is list and all(type(p.get('artifacts')) is list for p in state['parts'])""")
s=s.replace("    return state['seal'],expires", """    ledger_artifacts(state)
    return state['seal'],expires


def ledger_state(raw):
    return ledger_json(next(s for s in raw.split(b'\\n') if s.startswith(b'Duo219 closed '))[14:])


def ledger_artifacts(state):
    import re
    groups={'V1':{'v1.frames.csv'},'V3':{'v3.'+k+'.csv' for k in
            ('controls','frames','pages','rows','groups')}|{'v3.seal'}}
    records={}
    for part in state['parts']:
        items=part['artifacts']
        for item in items:
            name=item['file']
            if (name not in groups[part['name']] or name in records or type(item['bytes']) is not int
                    or item['bytes']<=0 or not re.fullmatch('[0-9a-f]{8}',item['crc32'])):
                raise ValueError('Invalid ledger artifact')
            records[name]=item
        if items and len(items)!=len(groups[part['name']]):
            raise ValueError('Partial artifact list')
    return records""")
s=s.replace("def ledger_files(data,opts,run,seal):\n    import zlib", """def ledger_files(data,opts,run,seal,state=None):
    import re,zlib""")
a=s.index('    for p in data.rglob')
b=s.index('    def plain(',a)
s=s[:a]+"""    targets={'nora219.json','flight.csv','route218.csv','nora.csv','v1.frames.csv'}
    if opts.mode=='nora-stages':
        targets.add('stages.csv')
    else:
        targets.update(f'Nora-{i:02}.png' for i in range(1,6))
    if getattr(opts,'v3_proof',False):
        targets.update('v3.'+k+'.csv' for k in ('controls','frames','pages','rows','groups'))
        targets.add('v3.seal')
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
        for name,item in ledger_artifacts(state).items():
            path=data/name
            check(path.stat().st_size==item['bytes'])
            crc=0
            with path.open('rb') as f:
                for chunk in iter(lambda:f.read(262144),b''):
                    crc=zlib.crc32(chunk,crc)
            check(item['crc32']==f'{crc:08x}')
"""+s[b:]
s=s.replace("    check(meta['run']==run","""    check(lab['build_scope'] in ('strict','legacy') and re.fullmatch('[0-9a-f]{64}',lab['build_manifest']))
    check(meta['run']==run""")
p.write_text(s)
p=Path('ledger_patch.py')
s=p.read_text().replace('R4/C03','R5/C03')
s=s.replace("""                    seal,expires=ledger_receipt(log.read_bytes(),opts,run,time.monotonic(),expires,
                                                proc.poll() is not None)""","""                    status=proc.poll()
                    if status not in (None,0):
                        raise RuntimeError('Console exited with error')
                    snapshot=log.read_bytes()
                    seal,expires=ledger_receipt(snapshot,opts,run,time.monotonic(),expires,status==0)""")
s=s.replace("""                again,_=ledger_receipt(log.read_bytes(),opts,run,time.monotonic())
                if again!=seal:""","""                status=proc.poll()
                tail=log.read_bytes()
                again,_=ledger_receipt(tail,opts,run,time.monotonic(),exited=status==0)
                if status not in (None,0) or again!=seal or not tail.startswith(snapshot):""").replace("ledger_files(output/'data',opts,run,seal)","ledger_files(output/'data',opts,run,seal,ledger_state(tail))")
p.write_text(s)
p=Path('ledger_test.py')
s=p.read_text().replace('parts=[dict(name=k,ok=True)','parts=[dict(name=k,ok=True,artifacts=[])').replace("json.dumps(dict(schema=1,registered=len(parts)","json.dumps(dict(schema=2,lock='ok',missing=[],duplicate=[],late=[],expected=[p['name'] for p in parts],registered=len(parts)")
s=s.replace("    assert check(ok,opts,label,14,15)[0]==seal","""    assert check(ok,opts,label,14,15)[0]==seal
    assert check(ok,opts,label,14,15,True)[0]==seal
    assert guard.ledger_state(ok)['seal']==seal
    for suffix in (b'Duo219 stale close_part',b'Duo219 stale close_part x\\n',b'Duo start',b'V1 invalid'):
        reject(check,ok+suffix,opts,label,10,None,True)
    for key,value in [('schema',1),('lock','poisoned'),('late',['V1']),('missing',['V1']),('duplicate',['V3']),
                      ('expected',[]),('parts',[])]:
        state=dict(guard.ledger_state(ok),**{key:value})
        reject(check,both+b'Duo219 closed '+json.dumps(state).encode()+b'\\n',opts,label,10,None,True)
    reject(check,both,opts,label,10,None,True)""")
s=s.replace('b\'"schema": 1\'','b\'"schema": 2\'')
s=s.replace("    meta=dict(run=label","""    if opts.mode=='nora-stages':
        (path/'stages.csv').write_bytes(body)
    else:
        for i in range(1,6):
            (path/f'Nora-{i:02}.png').write_bytes(b'fixture')
    meta=dict(run=label""").replace("lab=dict(requested=opts.arm","lab=dict(build_manifest='4'*64,build_scope='strict',requested=opts.arm")
s=s.replace("'v3.invalid']:","'v3.invalid','extra.csv']:")
p.write_text(s)
