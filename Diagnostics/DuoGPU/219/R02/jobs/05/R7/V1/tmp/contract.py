from pathlib import Path
p=Path('collector.py')
s=p.read_text().replace('reviews/R5/01/input/I2','reviews/R6/01/input/I2')
s=s.replace('def _i2_check(raw,opts,run,now,expires=None,exited=False):','''def ledger_revision(opts):
    rev=getattr(opts,'v3_c03_revision',None)
    if type(rev) is not int or rev not in (5,6):
        raise ValueError('Explicit C03 terminal revision 5 or 6 required')
    return rev


def _i2_check(raw,opts,run,now,expires=None,exited=False):''')
s=s.replace("    ledger_variant(opts)\n    if opts.arm","    ledger_revision(opts)\n    ledger_variant(opts)\n    if opts.arm")
start=s.index("    keys=set('schema valid lock")
end=s.index("    return state['seal'],expires",start)
body=s[start:end]
body=body.replace("    if type(state) is not dict or set(state) not in (keys,keys|{'unexpected'}) or state.get('unexpected',[])!=[]:","""    if ledger_revision(opts)==6:
        keys.add('unexpected')
    if type(state) is not dict or set(state)!=keys or state.get('unexpected',[])!=[]:""")
body=body[:body.index("    revision=getattr")]+body[body.index("    expected=['V1'"):]
s=s[:start]+"""    ledger_verdict(state,opts)
    return state['seal'],expires if expires is not None else now+5


def ledger_verdict(state,opts):
    import re
    proof=getattr(opts,'v3_proof',False)
"""+body+s[s.index('\n\ndef ledger_state',end):]
s=s.replace("    _i2_files(data,opts,run,seal,state)","    ledger_verdict(state,opts)\n    _i2_files(data,opts,run,seal,state)")
s=s.replace('arm,proof=False,hiz=False,merge=False,c03=None','arm,c03,proof=False,hiz=False,merge=False').replace('*,c03=None','*,c03')
s=s.replace('if c03 is not None and (type(c03) is not int or c03 not in (5,6)):','if type(c03) is not int or c03 not in (5,6):')
s=s.replace('''"""+('' if c03 is None else f'\\n    if ledger: opts.v3_c03_revision={c03}')),''','''"""+f'\\n    if ledger: opts.v3_c03_revision={c03}'),''')
s=s.replace('if status not in (None,0):', 'if status is not None and (type(status) is not int or status!=0):')
s=s.replace('if status not in (None,0) or again!=seal','if (status is not None and (type(status) is not int or status!=0)) or again!=seal')
p.write_text(s)
p=Path('frames.py')
s=p.read_text().replace('*,unprobed=False,c03=None','*,c03,unprobed=False')
s=s.replace("    run=Path(run).absolute()","""    guard['ledger_revision'](SimpleNamespace(v3_c03_revision=c03))
    run=Path(run).absolute()""")
s=s.replace("    lab=app['lab']","""    # Never use a path supplied by the receipt for file access. Require
    # exact coverage of the already checked file inventory, including proof.
    actual={'data/'+p.relative_to(data).as_posix():p for p in data.rglob('*') if p.is_file()}
    require(set(actual)=={k for k in index['hashes'] if k.startswith('data/')},'stale or unsealed file set')
    for name,path in actual.items():
        h=hashlib.sha256()
        with path.open('rb') as stream:
            for buf in iter(lambda:stream.read(262144),b''):
                h.update(buf)
        require(index['hashes'][name]==h.hexdigest(),'unsigned file or digest mismatch '+name)
    lab=app['lab']""")
p.write_text(s)
