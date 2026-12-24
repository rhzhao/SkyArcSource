from pathlib import Path
p=Path('patch.py')
s=p.read_text()
a=s.index('CANCEL = """'); b=s.index('FINISH = """',a)
s=s[:a]+'''CANCEL = """            if super::v3::launched() {
                self.abort_v3("drawable canceled before submission");
                if let Some(t) = trial.as_mut() { t.interrupt(); }
            }
"""
'''+s[b:]
s=s.replace("    cancel = '                scene.cancel_uploads(cmd);\\n'", """    cancel = '                scene.cancel_uploads(cmd);\\n                scene.invalidate_shadows();\\n            }\\n'""")
s=s.replace("    render = one(render,cancel,cancel+CANCEL)", """    rollback = render.index("t.nora_stats = previous;")
    if not render.index("let Some(drawable) = self.layer.next_drawable()") < rollback < render.index(cancel):
        raise ValueError("unsubmitted receipt rollback drift")
    render = one(render,cancel,cancel+CANCEL)""")
s=s.replace('    """Run the same preflight and pure edits in static assembly and installation."""','    """Static assembly only. Refuse stale or mixed C04 and V1 sources."""\n    if hashlib.sha256(read("c04b219.rs").encode()).hexdigest()!="4e5e3525748dc59b4c561f5cd835bb6102f1a55d0e7b9ce7566558d88e072d07":\n        raise ValueError("R5 C04 identity mismatch")')
p.write_text(s)
p=Path('static_check.py')
s=p.read_text().replace("        v2=module(PEER/'V2')","""        for line in (J/'V2/interface.sha256').read_text().splitlines():
            sha,name=line.split()
            assert (J/'V2'/name).read_bytes()==(PEER/'V2'/name).read_bytes()
            assert hashlib.sha256((J/'V2'/name).read_bytes()).hexdigest()==sha
        v2=module(J/'V2')""").replace("(PEER/'V2'/n).read_text()", "(J/'V2'/n).read_text()")
s=s.replace("assert 'scene.v3_close(\"drawable canceled before submission\")'", "assert 'self.abort_v3(\"drawable canceled before submission\")'")
p.write_text(s)
p=Path('test_patch.py')
s=p.read_text().replace("('v219.rs','parent_hash'),","('v219.rs','parent_hash'),('v219.rs','verify_final219'),('c04b219.rs','table_short'),\n                             ('render.rs','t.nora_stats = previous;'),('render.rs','V1 target failure'),").replace('except ValueError:', 'except ValueError:')
s=s.replace('    replay(False,False,True)','''    assert not hasattr(patch,'apply') and not hasattr(merge_probe,'apply')
    print('No install or V entry')''')
p.write_text(s)
p=Path('package_patch.py')
s=p.read_text().replace('R4 V1','R5 V1')
p.write_text(s)
p=Path('host_hooks.py')
s=p.read_text().replace('    before="""            expires = None','''    if not flight.index(start)<flight.index(marker)<flight.index(stop)<flight.index("device', 'copy', 'from",flight.index(start)):
        raise ValueError("collector copy order drift")
    before="""            expires = None''')
p.write_text(s)
p=Path('test_receipt.py')
s=p.read_text().replace('        test_close(data,root,fixture,meta,app,tables,real)', '''        test_close(data,root,fixture,meta,app,tables,real)
        def rejected(reason):
            try:verify.verify(root)
            except (RuntimeError,ValueError) as e:assert reason in str(e),str(e)
            else:raise AssertionError(reason)
        console=root/'launch.log'
        final=console.read_text()
        def log(text):
            console.write_text(text)
            receipt['launch.log']=verify.digest(console)
            (root/'complete.json').write_text(json.dumps(dict(run=meta['run'],hashes=receipt)))
        log(final.split('V219')[0])
        rejected('missing successful V219 closure')
        log(final.replace('valid=true','valid=false'))
        rejected('out-of-order receipt')
        log(final[:-1])
        rejected('missing successful V219 closure')
        log(final)
        (data/'v3.seal.part').write_text('unfinished')
        rejected('partial or linked')
        (data/'v3.seal.part').unlink()
        (data/'extra').symlink_to('absent')
        rejected('partial or linked')
        (data/'extra').unlink()
        (root/'complete.json').unlink()
        rejected('missing, linked or oversized')
        log(final)
        verify.verify(root)
        print('Collector rejects early, false, torn, partial, linked and absent records')''')
s=s.replace('        let result=probe.publish(scenario!="v1failed");','''        if scenario!="no_positive" {probe.evidence.note(247,false,2);}
        if scenario!="no_candidate" {probe.evidence.note(247,true,0);}
        let result=probe.publish(scenario!="v1failed");''')
s=s.replace("    for case in ('pending','early','v1failed')", "    for case in ('pending','early','v1failed','no_candidate','no_positive')")
s=s.replace("'mod audit{#[derive(Default)] pub struct Evidence; impl Evidence{pub fn complete(&self)->bool{true}}} #[path=\"'+str(static_check.J/'V3/v3_close.rs')", """'#[path="'+str(static_check.J/'V3/v3_core.rs')+'"] mod audit; #[path="'+str(static_check.J/'V3/v3_close.rs')""")
p.write_text(s)
