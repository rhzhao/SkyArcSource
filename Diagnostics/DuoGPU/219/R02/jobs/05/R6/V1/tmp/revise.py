from pathlib import Path
p=Path("collector.py")
s=p.read_text().replace('if type(state) is not dict or set(state)!=set(','''if type(state) is not dict or state.get("unexpected",[])!=[] or set(state)-{"unexpected"}!=set(''').replace("sorted(state['expected'])==expected","state['expected']==expected").replace("sorted(p['name'] for p in state['parts'])==expected","[p['name'] for p in state['parts']]==expected")
s=s.replace("if not isinstance(raw,bytes) or not isinstance(run,str)", "if not isinstance(raw,bytes) or len(raw)>4194304 or not isinstance(run,str)")
s=s.replace("        seal,deadline=_i2_check(raw,opts,run,now,expires,exited)"+s.split("        seal,deadline=_i2_check(raw,opts,run,now,expires,exited)")[1].split("    except (KeyError")[0],"""        return _i2_check(raw,opts,run,now,expires,exited)
""")
s=s.replace("    if b'\\x00' in raw", """    if any(token in raw for token in (b'Duo save error',b'Duo photo error',b'Duo219 stale',b'Metal submission error',
            b'Metal render target allocation failed',b'V3 INVALID',b'V1 invalid',b'V1 staging rejected',
            b'V1 receipt unavailable',b'V1 plan rejected',b'Duo capture allocation failed')):
        raise RuntimeError('Invalidated before collection')
    if b'\\x00' in raw""")
s=s.replace("""    if any(any(token in s for token in ("Duo save error","Duo photo error","Duo219 stale","Metal submission error",
                         "Metal render target allocation failed","V3 INVALID","V1 invalid",
                         "V1 staging rejected","V1 receipt unavailable","V1 plan rejected",
                         "Duo capture allocation failed")) for s in lines):
        raise RuntimeError("V219 error precedes collection")
""","")
s=s.replace('''(guard,"    ledger = opts.mode in ('nora-stages','nora-photos') and getattr(opts,'arm','') in ('VS','VO')"),''','''(guard,"""    ledger = opts.mode in ('nora-stages','nora-photos') and getattr(opts,'arm','') in ('VS','VO')
    if getattr(opts,'v3_proof',False) and (not ledger or opts.mode!='nora-stages' or opts.arm!='VO'):
        raise ValueError('V3 requires a fixed VO run')
    ledger_variant(opts)"""),''')
s=s.replace("    _i2_files(data,opts,run,seal,state)","""    if not isinstance(state,dict) or state.get('seal')!=seal:
        raise ValueError('Missing console seal')
    _i2_files(data,opts,run,seal,state)""")
s=s.replace("    check(lab['build_scope']", """    check(lab['schema']==1 and meta['schema']==1 and meta['quality']==1 and meta['period'] in (0,1))
    check(meta['recovery'] is False and isinstance(meta['build'],str) and meta['build'].isdigit() and int(meta['build'])>=221)
    check(lab['build_scope']""")
s=s.replace("        check(t['serial']==x['serial']==str(i) and f['status']=='4' and t['present_seen']=='1'", """        if t['present_seen']!='1':
            raise ValueError('Missing '+('final ' if i==690 else '')+'presentation callback at '+str(i))
        check(t['serial']==x['serial']==str(i) and f['status']=='4'""")
p.write_text(s)
p=Path("frames.py")
s=p.read_text().replace('import json','from types import SimpleNamespace').replace('f81ba750c7e517772c2874348963ab57232bdafc346926764ee2da2c5b833399','08d61f096fc3b4528642db1919589d4d3e4c874003ea90c0d0fd3eb74daa9fd1').replace("barrier=runpy.run_path(str(HERE/'collector.py'))['barrier']","guard=runpy.run_path(str(HERE/'collector.py'))").replace('json.loads(', "guard['ledger_json'](")
s=s.replace("def preflight(run):","def preflight(run,*,unprobed=False):").replace("    console=signed('launch.log').decode('utf-8')\n    require(console.endswith('\\n') and barrier(console,mode,label,0.,exited=True)[0],'no terminal receipt')", """    require(type(unprobed) is bool and (not unprobed or (arm,mode)==('VO','nora-stages')),'unexpected unprobed override')
    proof=(arm,mode)==('VO','nora-stages') and not unprobed
    opts=SimpleNamespace(mode=mode,arm=arm,v3_proof=proof,motion219=meta.get('motion219'))
    console=signed('launch.log')
    # The signed log proves order only. There is no clock evidence in the bytes.
    seal,_=guard['ledger_receipt'](console,opts,label,0,exited=True)
    require(console.endswith(b'\\n') and seal is not None,'no terminal receipt')""")
s=s.replace("    lab=app['lab']", """    require(app['build']==str(meta['build']) and meta['quality']==app['quality']==1
            and meta['period']==app['period'] and type(meta['build']) is int,'mixed builds or settings')
    guard['ledger_files'](data,opts,label,seal,guard['ledger_state'](console))
    lab=app['lab']""")
s=s.replace("    if arm=='VO' and mode=='nora-stages':","    if proof:",1).replace('    return check(table,route,arm),table,meta',"""    result=check(table,route,arm)
    result.update(v3_required=proof,build_scope=lab['build_scope'],build_manifest=lab['build_manifest'])
    return result,table,meta""")
s=s.replace("def verify(run, i2=None, v3=None):\n    result=preflight(run)","def verify(run, i2=None, v3=None,*,unprobed=False):\n    result=preflight(run,unprobed=unprobed)").replace("    if arm=='VO' and mode=='nora-stages':","    if result[0]['v3_required']:")
s=s.replace("    _,a,ma=first\n    _,b,mb=second", """    x,a,ma=first
    y,b,mb=second
    require(all(x[k]==y[k] for k in ('build_scope','build_manifest')),'different build provenance')
    require((x if ma['arm']=='VO' else y)['v3_required'],'VO proof required for a pair')""")
s=s.replace('    opts=parser.parse_args()',"""    parser.add_argument('--unprobed',action='store_true',help='only for standalone VO stages, no proof or pair')
    opts=parser.parse_args()
    if opts.unprobed and (opts.pair or opts.v3):
        parser.error('unprobed VO is standalone only')""").replace('first=verify(opts.run,opts.i2,opts.v3)','first=verify(opts.run,opts.i2,opts.v3,unprobed=opts.unprobed)')
p.write_text(s)
p=Path("check_cpu.py")
p.write_text(p.read_text().replace("print('R5 verify_final219","print('R6 verify_final219"))
