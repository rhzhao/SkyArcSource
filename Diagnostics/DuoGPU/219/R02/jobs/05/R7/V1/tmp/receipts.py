from pathlib import Path
p=Path('check_collect.py')
s=p.read_text().replace('status=0):','status=0,legacy=False,fail_files=None):')
s=s.replace("           '_v_prefix','_i2_receipt'}", "           '_v_prefix','_i2_receipt','ledger_revision','ledger_verdict','_v_prefix','_check_receipt'}")
s=s.replace("            return wait_status","""            if wait_status=='timeout': raise TimeoutError('simulated wait timeout')
            return wait_status""")
s=s.replace("    ctx['ledger_files']=lambda *args:events.append('files')","""    def fake_files(*args):
        events.append('files')
        if events.count('files')==fail_files:
            raise ValueError('missing signed data')
    ctx['ledger_files']=fake_files""")
s=s.replace("    call('stub',Fake(),RUN,opts)","    result=call('stub',Fake(),RUN,opts)")
s=s.replace("        assert events==['read','read','read','copy','read','files','detach','wait','read'],events","""        expected=['read']*(len(steps)-2)+['copy','read','files']
        if not statuses or statuses[-1] is None: expected+=['detach','wait']
        expected+=['read']
        if not legacy:
            assert type(result) is int and result==0
            expected+=['files']
        assert events==expected,events""")
s=s.replace("    text=collector.after_flush(forward)","""    text=collector.after_flush(forward,c03=5)""")
s=s.replace("collector.transform(text,True)","collector.transform(text,True,c03=5)")
s=s.replace("reject(collector.after_flush,text)","reject(collector.after_flush,text,c03=5)").replace("source.replace(' + 700',' + 701'))","source.replace(' + 700',' + 701'),c03=5)")
s=s.replace("joint=peer['after_flush'](forward)","joint=peer['after_flush'](forward,c03=5)").replace("reject(collector.after_flush,joint)","reject(collector.after_flush,joint,c03=5)").replace("reject(peer['after_flush'],text)","reject(peer['after_flush'],text,c03=5)")
s=s.replace("    for step,tick,stop", """    import inspect
    for api in (collector.barrier,collector.after_flush,collector.transform,frames.preflight,frames.verify,
                peer['barrier'],peer['after_flush']):
        assert inspect.signature(api).parameters['c03'].default is inspect.Parameter.empty
    for api in (collector.ledger_receipt,peer['ledger_receipt']):
        reject(api,LOG.encode(),raw_opts,RUN,0)
        reject(api,b'',raw_opts,RUN,0)
    raw_opts.v3_c03_revision=5
    for step,tick,stop""")
s=s.replace("str(D/'jobs/01/R6/I2/ledger_guard.py')","str(I2/'ledger_guard.py')").replace("str(D/'jobs/01/R6/I2/ledger_patch.py')","str(I2/'ledger_patch.py')")
s=s.replace("({'arm':'VO','proof':True}|kw)", "({'arm':'VO','proof':True,'c03':5}|kw)").replace("run(PREFIX+receipt(unexpected=[]),7,8)==","run(PREFIX+receipt(unexpected=[]),7,8,c03=6)==")
s=s.replace("    print('V1, V3", """        reject(run,PREFIX+receipt(unexpected=['V2']),7,8,c03=6)
        if gate is not next_gate:
            reject(run,LOG,7,8,c03=None)
            reject(run,LOG,7,8,c03=True)
    print('V1, V3""").replace("len(faults)+9","len(faults)+10")
s=s.replace("I2 R5 prefix","I2 R6 prefix")
a=s.index("    for make in (collector.after_flush,peer['after_flush'],next_transform)")
b=s.index("def test_local",a)
s=s[:a]+"""    parents=D/'reviews/R6/05/input'
    old=runpy.run_path(str(parents/'V3/host_hooks.py'))
    old2=runpy.run_path(str(parents/'V2/cohort/V1/collector.py'))
    success=[START+DONE,PREFIX,LOG,LOG,LOG]
    for make in (old['after_flush'],old2['after_flush']):
        host_stub(make(forward,c03=5),success,1,True,wait_status=-15,legacy=True)
    assert old['barrier'](LOG,MODE,RUN,0,arm='VO',proof=True)[0]
    print('Reproduced frozen R6 V3 / V2-cohort V1 wait=-15 false accept and V3 unpinned acceptance.')
    for make in (collector.after_flush,peer['after_flush']):
        for bad in (7,5.0,None,True): reject(make,forward,c03=bad)
        for rev,ok,bad in [(5,LOG,PREFIX+receipt(unexpected=[])),(6,PREFIX+receipt(unexpected=[]),LOG)]:
            program=make(forward,c03=rev)
            stale=ok+'Duo219 stale close_part name=V1 ok=true after close\\n'
            host_stub(program,[START+DONE,PREFIX,ok,ok,ok],1,True)
            host_stub(program,[ok,ok,ok],1,True,statuses=(0,0,0))
            host_stub(program,[ok,ok,ok],1,True,statuses=(None,None,0))
            host_stub(program,[bad],0,False)
            host_stub(program,[PREFIX,PREFIX+receipt(valid=False)],0,False)
            host_stub(program,[PREFIX]*4,0,False)
            host_stub(program,[PREFIX,'dropped\\n'+ok],0,False)
            host_stub(program,[ok,stale],1,False)
            for final in (stale,ok+PUBLIC,ok[:-1],ok+'Duo save error failed\\n',ok+'V3 INVALID\\n'):
                host_stub(program,[ok,ok,final],1,False)
            for code in (-15,1,False,0.0):
                host_stub(program,[],0,False,statuses=(code,code))
                host_stub(program,[ok,ok],1,False,statuses=(None,code,code))
                host_stub(program,[ok,ok,ok],1,False,statuses=(None,None,code))
            for code in (-15,1,None,False,0.0):
                host_stub(program,[ok,ok,ok],1,False,wait_status=code)
            host_stub(program,[ok,ok],1,False,wait_status='timeout')
            host_stub(program,[ok,ok],1,False,fail_files=1)
            host_stub(program,[ok,ok,ok],1,False,fail_files=2)
            print('R7',make.__module__,rev,'full record incl finally, 3 accepts, 30 refusals. Both poll/wait, timeout and both file checks.')
    for rev,public in ((5,receipt('VO',False)),(6,receipt('VO',False,unexpected=[]))):
        whole=PREFIX+public
        plain=collector.after_flush(source,c03=rev)
        host_stub(plain,[START+DONE,PREFIX,whole,whole,whole],1,True,proof=False)
    print('Standalone without V3 forwarding validates both revisions, unconditional automatic downgrade forbidden.')


"""+s[b:]
s=s.replace("return frames.preflight(run,unprobed=unprobed)","return frames.preflight(run,unprobed=unprobed,c03=6)")
s=s.replace("reject(frames.verify,run,FLIGHT,unprobed=unprobed)","reject(frames.verify,run,FLIGHT,unprobed=unprobed,c03=6)")
s=s.replace("    n=0\n    def corrupt", """    reject(frames.preflight,run,unprobed=unprobed,c03=None)
    guards=[collector.ledger_files,runpy.run_path(str(HERE.parent/'V3/host_hooks.py'))['guard']()['ledger_files']]
    for guard in guards:
        opts=SimpleNamespace(arm=arm,mode=mode,v3_proof=v3,v3_c03_revision=6)
        state=collector.ledger_state(log.encode())
        guard(data,opts,RUN,SEAL,state)
        for rev in (None,5,True):
            opts.v3_c03_revision=rev
            reject(guard,data,opts,RUN,SEAL,state)
        opts.v3_c03_revision=6
        for version in (None,1,2.0,True):
            edited=json.loads(original[path])
            if version is None: del edited['lab']['seal_version']
            else: edited['lab']['seal_version']=version
            path.write_text(json.dumps(edited))
            reject(guard,data,opts,RUN,SEAL,state)
        path.write_bytes(original[path])
        for f in data.iterdir():
            detached=run/'detached-file'
            f.rename(detached)
            try: reject(guard,data,opts,RUN,SEAL,state)
            finally: detached.rename(f)
    n=0
    def corrupt""")
s=s.replace("        for f in data.iterdir():","        for f in list(data.iterdir()):")
s=s.replace("    console=run/'launch.log'","""    for k in ('stages.csv' if mode==MODE else 'Nora-01.png', 'v3.controls.csv' if v3 else 'v1.frames.csv'):
        idx=run/'complete.json'
        rec=json.loads(idx.read_text())
        del rec['hashes']['data/'+k]
        idx.write_text(json.dumps(rec))
        reject(preflight,run)
        sign()
        n+=1
    console=run/'launch.log'""")
s=s.replace("root/'VO-nora-stages-plain')","root/'VO-nora-stages-plain',c03=6)").replace("root/'VO-nora-stages',unprobed=True)","root/'VO-nora-stages',unprobed=True,c03=6)")
p.write_text(s)
