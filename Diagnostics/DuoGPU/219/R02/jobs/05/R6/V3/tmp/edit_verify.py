from pathlib import Path
p=Path('verify.py')
s=p.read_text().replace("import struct","import struct\nfrom types import SimpleNamespace")
start=s.index("    for parent in HERE.parents:")
end=s.index("GROUP = 8189",start)
s=s[:start]+'''    return HOST['pinned']('duo-nora.py')


HOST=runpy.run_path(str(HERE/'host_hooks.py'))
I2_SHA=HOST['PINS']['duo-nora.py']
'''+s[end:]
s=s.replace("    meta=json.loads((run/'run.json').read_text())\n    receipt=json.loads((run/'complete.json').read_text())","    guard=HOST['guard']()\n    strict=guard['ledger_json']\n    meta=strict((run/'run.json').read_bytes())\n    receipt=strict((run/'complete.json').read_bytes())")
a=s.index("    text=console.read_text()")
b=s.index("    # Pure validation",a)
s=s[:a]+'''    # An archived log proves sequence, not elapsed time. Never infer a deadline pass.
    raw=console.read_bytes()
    require(raw.endswith(b'\\n'),'missing successful V219 closure')
    opts=SimpleNamespace(mode='nora-stages',arm='VO',v3_proof=True,v3_hiz=vb,v3_merge=merge)
    seal,_=guard['ledger_receipt'](raw,opts,meta['run'],0)
    require(seal is not None,'missing successful V219 closure or Duo219 public close')
    lab=strict((data/'nora219.json').read_bytes())['lab']
    require(lab['requested']==lab['actual']=='VO' and lab['partial']=='' and lab['seal']==seal,
            'partial VO or terminal seal drift')
'''+s[b:]
a=s.index("    require(len(callbacks)")
b=s.index("    expected=",a)
s=s[:a]+'''    require(len(callbacks)==COUNT and all(r['serial']==str(i) for i,r in enumerate(callbacks,1)),
            'malformed callback ledger')
    missing=[i for i,r in enumerate(callbacks,1) if r['present_seen']!='1']
    require(COUNT not in missing,'missing final presentation callback 690')
    require(not missing,f'missing presentation callback at {missing}')
'''+s[b:]
s=s.replace('    with ExitStack() as stack:',"""    guard['ledger_files'](data,opts,meta['run'],seal,guard['ledger_state'](raw))
    with ExitStack() as stack:""").replace('matching 221c','matching frozen R5')
p.write_text(s)
p=Path('test_receipt.py')
s=p.read_text().replace("static_check.D/'jobs/01/R3/I2'","static_check.OPS/'I2'").replace("content='1'*16","content='1'*16,build_scope='legacy',build_manifest='e'*64")
s=s.replace("    (root/'launch.log').write_text(f'Duo start mode=nora-stages run={meta[\"run\"]} legs=1\\nDuo done rows=690 interrupted=false\\nV219 closed valid=true\\n')","    from test_host import trace\n    (root/'launch.log').write_bytes(b''.join(trace(run=meta['run'],seal=lab['seal'])))")
s=s.replace('    # Retain the actual R5','    # Retain the actual R6').replace('221c I2','R5 I2')
s=s.replace("        log(final[:-1])", """        log(final.split('Duo219 closed')[0])
        rejected('Duo219 public close')
        log(final.replace(lab['seal'],'b'*16))
        rejected('seal drift')
        log(final+'Duo219 stale close_part name=V3 ok=true after close\\n')
        rejected('error precedes collection')
        log(final[:-1])""")
s=s.replace("except ValueError as e:assert 'presentation callback' in str(e)","except ValueError as e:assert ('final presentation callback 690' if at==-1 else 'presentation callback at [1]') in str(e),e")
p.write_text(s)
