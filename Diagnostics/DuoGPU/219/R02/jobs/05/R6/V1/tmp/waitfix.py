from pathlib import Path
p=Path('collector.py')
s=p.read_text().replace('(waited,waited+"""','(waited,"""                console_status=proc.wait(timeout=15)').replace('if (console_status not in (None,0) or not final.startswith(tail)','if (type(console_status) is not int or console_status!=0 or not final.startswith(tail)')
p.write_text(s)
p=Path('pin.py')
s=p.read_text().replace("        else:\n            for n in ('patch.py','v219.rs','c04b219.rs','collector.py'):","""        else:
            for n in ('patch.py','v219.rs','c04b219.rs'):""")
s=s.replace("    return pins\n",'''            original=HERE.parent/'V2/cohort/V1/collector.py'
            assert records[original]==sha(original)
            expected=original.read_text().replace('(waited,waited+"""','(waited,"""                console_status=proc.wait(timeout=15)').replace(
                'if (console_status not in (None,0) or not final.startswith(tail)',
                'if (type(console_status) is not int or console_status!=0 or not final.startswith(tail)')
            assert expected==(HERE/'collector.py').read_text()
    return pins
''')
s=s.replace("'v3_vb.rs','v3_merge.rs','mirror/mod.rs','partners.sha256'","'v3_vb.rs','v3_merge.rs','mirror/mod.rs','partners.sha256','collector.patch'")
p.write_text(s)
p=Path('assemble.py')
s=p.read_text().replace("    mirror={Path('mirror')", """    import exit_only,runpy
    peer=runpy.run_path(str(HERE.parent/'V3/host_hooks.py'))
    nora=HOST.with_name('duo-nora.py')
    raw=(FLIGHT.with_name(nora.name)).read_text()
    forwarded,flight3=peer['forward'](raw,flight)
    prior3=peer['after_flush'](flight3,c03=5)
    joint={HOST:prior3,nora:forwarded}
    assert replay({HOST:flight,nora:raw},(HERE.parent/'V3/collector.patch').read_text(),allowed=set(joint))==joint
    safe=exit_only.strengthen(prior3)
    delta('v3-exit-only.patch',{HOST:prior3},{HOST:safe})
    record(Path('v3-exit-only')/HOST,safe)
    reject(exit_only.strengthen,hook)
    reject(exit_only.strengthen,safe)
    print('Optional V3 host patch replayed before exit guard. V3 original files untouched.')
    mirror={Path('mirror')""")
p.write_text(s)
p=Path('check_collect.py')
s=p.read_text().replace('import collector\n','import collector\nimport exit_only\n').replace('proof=True,statuses=()):','proof=True,statuses=(),wait_status=0):').replace("        def wait(self,timeout): events.append('wait')","""        def wait(self,timeout):
            events.append('wait')
            return wait_status""")
s=s.replace("    stale=LOG+", """    # The frozen V3 host loses the nonzero wait result. Preserve the counterexample.
    success=[START+DONE,PREFIX,LOG,LOG,LOG]
    host_stub(joint,success,1,True,wait_status=-15)
    protected=exit_only.strengthen(joint)
    for program in (text,protected,next_transform(forward,c03=5)):
        host_stub(program,success,1,True)
        for code in (-15,1,None,False):
            host_stub(program,success,1,False,wait_status=code)
    print('Frozen V3 host accepted simulated wait=-15. V1, V3 plus exit-only and R6 I2 require integer zero, reject -15/1/None/False.')
    stale=LOG+""")
p.write_text(s)
