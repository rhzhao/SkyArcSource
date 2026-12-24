from pathlib import Path
p=Path('collector.py')
s=p.read_text().replace("""    if type(state) is not dict or state.get("unexpected",[])!=[] or set(state)-{"unexpected"}!=set('schema valid lock registered expected missing duplicate late parts requested actual seal'.split()):
        raise ValueError('Wrong public close fields')""","""    keys=set('schema valid lock registered expected missing duplicate late parts requested actual seal'.split())
    if type(state) is not dict or set(state) not in (keys,keys|{'unexpected'}) or state.get('unexpected',[])!=[]:
        raise ValueError('Wrong public close fields')
    revision=getattr(opts,'v3_c03_revision',None)
    if revision is not None and (type(revision) is not int or revision!=(6 if 'unexpected' in state else 5)):
        raise ValueError('Wrong C03 terminal revision')""")
s=s.replace("def ledger_variant(opts):\n", """def ledger_variant(opts):
    if any(type(getattr(opts,name,False)) is not bool for name in ('v3_proof','v3_hiz','v3_merge')):
        raise ValueError('Non-boolean probe option')
""")
s=s.replace("""    if any(type(getattr(opts,name,False)) is not bool for name in ('v3_proof','v3_hiz','v3_merge')):
        raise ValueError('Non-boolean probe option')
    if getattr(opts,'recover_run',None):""","""    if getattr(opts,'recover_run',None):""")
s=s.replace("b'\\r' in raw.replace(b'\\r\\n',b'')[:-1]", "b'\\r' in raw.removesuffix(b'\\r').replace(b'\\r\\n',b'')")
s=s.replace("    check(lab['schema']==1 and meta['schema']==1 and meta['quality']==1 and meta['period'] in (0,1))","""    check(all(type(v) is int and v==1 for v in (lab['schema'],meta['schema'],meta['quality'])))
    check(type(meta['period']) is int and meta['period'] in (0,1) and type(meta['rows']) is int)""")
s=s.replace("hiz=False,merge=False):","hiz=False,merge=False,c03=None):").replace("v3_hiz=hiz,v3_merge=merge)","v3_hiz=hiz,v3_merge=merge,v3_c03_revision=c03)")
s=s.replace("def transform(src,undo=False):","""def transform(src,undo=False,*,c03=None):
    if c03 is not None and (type(c03) is not int or c03 not in (5,6)):
        raise ValueError('Unknown C03 revision')""").replace('    ledger_variant(opts)"""),','''    ledger_variant(opts)"""+('' if c03 is None else f'\\n    if ledger: opts.v3_c03_revision={c03}')),''')
s=s.replace("def after_flush(flight):\n    result=transform(flight)\n    if transform(result,True)!=flight:","def after_flush(flight,*,c03=None):\n    result=transform(flight,c03=c03)\n    if transform(result,True,c03=c03)!=flight:")
p.write_text(s)
p=Path('frames.py')
s=p.read_text().replace('unprobed=False):','unprobed=False,c03=None):').replace('preflight(run,unprobed=unprobed)','preflight(run,unprobed=unprobed,c03=c03)').replace("v3_proof=proof,motion219=meta.get('motion219')","v3_proof=proof,v3_c03_revision=c03,motion219=meta.get('motion219')")
s=s.replace("    guard['ledger_files'](data,opts,label,seal,guard['ledger_state'](console))","""    state=guard['ledger_state'](console)
    guard['ledger_files'](data,opts,label,seal,state)""")
s=s.replace("    result.update(v3_required=proof,build_scope=lab['build_scope'],build_manifest=lab['build_manifest'])","""    require(all(re.fullmatch('[0-9a-f]{16}',lab[k]) and meta.get(k) in (None,lab[k])
                for k in ('content','resources')),'different scene identity')
    result.update(v3_required=proof,build_scope=lab['build_scope'],build_manifest=lab['build_manifest'],
                  c03_revision=6 if 'unexpected' in state else 5,resources=lab['resources'],content=lab['content'])""")
s=s.replace("peer['verify'](Path(run),i2=path)","peer['verify'](Path(run),i2=path,c03=result[0]['c03_revision'])").replace("('build_scope','build_manifest')","('build_scope','build_manifest','content','resources','c03_revision')")
s=s.replace('    opts=parser.parse_args()',"""    parser.add_argument('--c03',type=int,choices=(5,6),required=True,help='expected public terminal revision')
    opts=parser.parse_args()""").replace('unprobed=opts.unprobed)','unprobed=opts.unprobed,c03=opts.c03)').replace('second=verify(opts.pair,opts.i2,opts.v3)','second=verify(opts.pair,opts.i2,opts.v3,c03=opts.c03)')
s=s.replace('path.is_file() and not path.is_symlink() and 0<path.stat().st_size<=LIMIT','path.is_file() and not path.is_symlink() and path.stat().st_nlink==1 and 0<path.stat().st_size<=LIMIT')
p.write_text(s)
p=Path('check_collect.py')
s=p.read_text().replace("app['lab'].update(schema=1","app['lab'].update(content='8'*16,resources='9'*16,schema=1").replace("resources='none',weather=0,content='synthetic'","resources=None,weather=0,content=None")
s=s.replace("    clean=preflight(run)","""    clean=preflight(run)
    assert clean==frames.preflight(run,unprobed=unprobed,c03=6)
    reject(frames.preflight,run,unprobed=unprobed,c03=5)""")
s=s.replace("    print(arm,mode,'synthetic local", "    print(arm,mode,'proof' if v3 else 'unprobed','synthetic local")
s=s.replace("    for gate in (collector.barrier,peer['barrier']):","""    i2next=runpy.run_path(str(D/'jobs/01/R6/I2/ledger_guard.py'))
    def next_gate(text,mode,run,now,expires=None,exited=False,*,arm,proof=False,hiz=False,merge=False,c03=None):
        opts=SimpleNamespace(mode=mode,arm=arm,v3_proof=proof,v3_hiz=hiz,v3_merge=merge,v3_c03_revision=c03)
        seal,stop=i2next['ledger_receipt'](text.encode(),opts,run,now,expires,exited)
        return seal is not None,stop
    for gate in (collector.barrier,peer['barrier'],next_gate):""")
s=s.replace("        reject(run,LOG,7,8,arm='A')","""        reject(run,LOG,7,8,arm='A')
        assert run(LOG,7,8,c03=5)==(True,8)
        assert run(PREFIX+receipt(unexpected=[]),7,8,c03=6)==(True,8)
        reject(run,LOG,7,8,c03=6)
        reject(run,PREFIX+receipt(unexpected=[]),7,8,c03=5)
        reject(run,LOG,7,8,c03=5.0)""")
s=s.replace("print('V1 and V3 agree", "print('V1, V3 and R6 I2 agree").replace("len(faults)+6","len(faults)+9")
s=s.replace("    stale=LOG+", """    for make in (collector.after_flush,peer['after_flush']):
        for rev,ok,bad in [(5,LOG,PREFIX+receipt(unexpected=[])),(6,PREFIX+receipt(unexpected=[]),LOG)]:
            program=make(forward,c03=rev)
            host_stub(program,[START+DONE,PREFIX,ok,ok,ok],1,True)
            host_stub(program,[bad],0,False)
        reject(make,forward,c03=7)
    print('Both injected hosts pin the selected revision and reject the other before copy')
    stale=LOG+""")
s=s.replace("    other[0]['build_manifest']='5'*64", """    for key,bad in [('content','0'*16),('resources','1'*16),('c03_revision',5)]:
        old=other[0][key]
        other[0][key]=bad
        reject(frames.compare,clean,other)
        other[0][key]=old
    other[0]['build_manifest']='5'*64""")
p.write_text(s)
p=Path('assemble.py')
s=p.read_text().replace('    hook=collector.after_flush(flight)','    hook=collector.after_flush(flight,c03=5)').replace("    mirror={Path('mirror')", """    next_src=before(D/'jobs/01/R6/C03',gp=False)
    assert close==patch.finish_hook(next_src['mod.rs'],next_src['trial.rs'])
    next_hook=collector.after_flush(flight,c03=6)
    record(Path('c03-r6')/HOST,next_hook)
    delta('collector-c03-r6.patch',{HOST:flight},{HOST:next_hook})
    print('C03 R5/R6 standalone endpoints byte-identical. Collector revisions explicitly pinned.')
    mirror={Path('mirror')""")
p.write_text(s)
