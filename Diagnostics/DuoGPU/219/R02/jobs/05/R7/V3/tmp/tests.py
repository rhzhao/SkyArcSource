from pathlib import Path
p=Path('static_check.py')
s=p.read_text().replace("G1=D/'reviews/R5/02/input/G1' ","G1=D/'reviews/R3/02/input/G1'\nG1_5=D/'reviews/R5/02/input/G1'").replace('gp=True,ops=OPS):','gp=True,ops=OPS,g1_path=G1):').replace("g1=module(G1)","g1=module(g1_path)")
p.write_text(s)
p=Path('test_host.py')
s=p.read_text().replace('import runpy','import runpy\nfrom pathlib import Path\nimport tempfile').replace('from static_check import D, module','from static_check import D, module, G1_5, OUT')
a=s.index('def post_copy(')
b=s.index('def check():')
s=s[:a]+s[b:]
s=s.replace('cooked=after_flush(flight)','cooked=after_flush(flight,c03=5)').replace('try:reject(arg)','try:reject(arg,c03=5)')
s=s.replace("proof=True,steps=None):","proof=True,steps=None,version=5):").replace("v3_proof=proof),run=", "v3_proof=proof,v3_c03_revision=version),run=")
s=s.replace("arm='VO',proof=True)==", "arm='VO',proof=True,c03=5)==").replace('    assert run(newer)==0',"""    assert run(newer,version=6)==0
    for val in (None,True,'6',6.0,7,4):
        for f in (lambda:after_flush(flight,c03=val), lambda:barrier(complete,'nora-stages','fixture',1,arm='VO',proof=True,c03=val)):
            try:f()
            except ValueError:pass
            else:raise AssertionError('invalid revision')
    for f in (lambda:after_flush(flight),lambda:barrier(complete,'nora-stages','fixture',1,arm='VO',proof=True)):
        try:f()
        except TypeError:pass
        else:raise AssertionError('missing revision')
    gp=runpy.run_path(str(G1_5/'host_hooks.py'))['forward']
    gn,gf=gp(nora,flight)
    compile(gn,'nora-g1','exec')
    compile(after_flush(gf,c03=6),'flight-g1','exec')
    print('G1 R5 pure host forwarding compatible. Omitted and 6 invalid target revisions refused.')""")
s=s.replace("except RuntimeError:pass","except (ValueError,RuntimeError):pass").replace("R5 I2","R6 I2")
p.write_text(s)
p=Path('test_receipt.py')
s=p.read_text().replace('from test_host import trace,post_copy','from test_host import trace').replace("        post_copy(data,(root/'launch.log').read_bytes(),lab['seal'])","""        from test_record import check as record_test
        record_test(data,lab['seal'])""")
s=s.replace('verify.verify(root,vb,merge=merge','verify.verify(root,vb,c03=5,merge=merge').replace('verify.verify(root)','verify.verify(root,c03=5)').replace('R5 I2','R6 I2')
s=s.replace("        test_close(data,root,fixture,meta,app,tables,real)", """        test_close(data,root,fixture,meta,app,tables,real)
        for kw in ({},{'c03':None},{'c03':5.0},{'c03':True},{'c03':6}):
            try: verify.verify(root,**kw)
            except (TypeError,ValueError):pass
            else: raise AssertionError('missing or mismatched version')""")
s=s.replace("        assert verify.verify(root,c03=6)['c03_revision']==6","        assert verify.verify(root,c03=6)['c03_revision']==6\n        rejected('Wrong terminal revision')")
s=s.replace("    with replace.dict(app,interrupted=True):","""    lab=app['lab']
    for value in ('missing',1,True,'2',2.0,None):
        with replace.dict(lab):
            if value=='missing': del lab['seal_version']
            else: lab['seal_version']=value
            rewrite()
            try:verify.verify(root,c03=5)
            except ValueError as e: assert 'seal_version' in str(e), e
            else:raise AssertionError('bad seal_version')
    print('Missing and mistyped seal_version rejected in sealed offline run')
    with replace.dict(app,interrupted=True):""")
p.write_text(s)
