from pathlib import Path
p=Path('host_hooks.py')
s=p.read_text()
s=s.replace('    """Embedded alongside I2\'s unchanged validation logic, for one registration order."""','    """Embedded beside I2. Treat a public terminal as an exact, ordered verdict."""')
s=s.replace('    seal,deadline=_i2_receipt(raw,opts,run,now,expires,exited)',"""    try:
        seal,deadline=_i2_receipt(raw,opts,run,now,expires,exited)
    except (TypeError,KeyError,AttributeError) as e:
        raise ValueError('malformed terminal field') from e""")
s=s.replace('        state=ledger_state(raw)','''        state=ledger_state(raw)
        revision=getattr(opts,'v3_c03_revision',None)
        if revision is not None and (type(revision) is not int or revision!=(6 if 'unexpected' in state else 5)):
            raise RuntimeError('wrong C03 terminal revision')
        if deadline is None:
            deadline=now+5''')
s=s.replace("    source=one(source,key,\"(\"+key.replace(\"set(state)\",\"(set(state)-{'unexpected'})\")+\" or state.get('unexpected',[])!=[])\")",'''    source=one(source,key,"(set(state)-{'unexpected'})!="+key.split("!=",1)[1]+" or state.get('unexpected',[])!=[]")''')
s=s.replace('*,arm,proof=False,hiz=False,merge=False):','*,arm,proof=False,hiz=False,merge=False,c03=None):').replace('v3_hiz=hiz,v3_merge=merge)','v3_hiz=hiz,v3_merge=merge,v3_c03_revision=c03)')
s=s.replace('def after_flush(flight):','def after_flush(flight,*,c03=None):').replace("    pinned('patch.py')","""    if c03 is not None and (type(c03) is not int or c03 not in (5,6)):
        raise ValueError('unsupported C03 revision')
    pinned('patch.py')""")
s=s.replace("    ledger_variant(opts)''')","    ledger_variant(opts)'''+('' if c03 is None else f'\\n    if ledger: opts.v3_c03_revision={c03}'))")
p.write_text(s)
p=Path('verify.py')
s=p.read_text().replace('*, plan=None, merge=False):','*, plan=None, merge=False, c03=None):').replace('v3_hiz=vb,v3_merge=merge)','v3_hiz=vb,v3_merge=merge,v3_c03_revision=c03)')
s=s.replace("    guard['ledger_files'](data,opts,meta['run'],seal,guard['ledger_state'](raw))","    state=guard['ledger_state'](raw)\n    guard['ledger_files'](data,opts,meta['run'],seal,state)")
s=s.replace('        return scan(route,','        result=scan(route,').replace("if merge else None)\n\n\nif __name__", """if merge else None)
        return dict(result,terminal_schema=state['schema'],c03_revision=6 if 'unexpected' in state else 5,
                    deadline_proven_by_archived_log=False,artifact_binding_proven=False)


if __name__""")
s=s.replace("    args=parser.parse_args()", """    parser.add_argument('--c03',type=int,choices=(5,6),help='Require exact public terminal fields for this revision')
    args=parser.parse_args()""").replace('merge=args.merge),sort_keys','merge=args.merge,c03=args.c03),sort_keys')
p.write_text(s)
p=Path('test_host.py')
s=p.read_text().replace("    assert run(both+b'Duo219 closed '+json.dumps(dict(state,unexpected=[])).encode()+b'\\n')==0","""    newer=both+b'Duo219 closed '+json.dumps(dict(state,unexpected=[])).encode()+b'\\n'
    assert run(newer)==0
    for rev,good,bad in [(5,complete,newer),(6,newer,complete)]:
        assert 'opts.v3_c03_revision='+str(rev) in after_flush(flight,c03=rev)
        assert barrier(good,'nora-stages','fixture',1,arm='VO',proof=True,c03=rev)==(True,6)
        try:barrier(bad,'nora-stages','fixture',1,arm='VO',proof=True,c03=rev)
        except RuntimeError:pass
        else:raise AssertionError('wrong C03 revision')
    print('Explicit C03 R5/R6 pins reject opposite revision')""")
p.write_text(s)
