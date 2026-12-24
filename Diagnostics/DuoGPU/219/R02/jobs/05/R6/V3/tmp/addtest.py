from pathlib import Path
p=Path('test_host.py')
s=p.read_text()
a=s.index('def check():')
s=s[:a]+'''def post_copy(data,snapshot,seal):
    """Only the emitted re-read blocks and I2 file checks, no copy/launch commands."""
    text=after_flush(sources()[1])
    defs=text[text.index('def _v_prefix('):text.index('def record(')]
    tail=dedent(text[text.index('            if ledger:\\n                status='):text.index('        finally:',text.index('            if ledger:\\n                status='))])
    last=dedent(text[text.index('    if ledger:\\n        # The logger'):text.index('def main():')])
    assert all(k not in defs+tail+last for k in ('subprocess','device','proc.wait','proc.terminate'))
    code=compile(defs+tail+last,'post-copy-only','exec')
    def replay(t,f,status=0,final_status=0):
        seq=iter((t,f))
        env=dict(log=SimpleNamespace(read_bytes=lambda:next(seq)),proc=SimpleNamespace(poll=lambda:status),
                 time=SimpleNamespace(monotonic=lambda:1),opts=SimpleNamespace(arm='VO',mode='nora-stages',v3_proof=True),
                 run='fixture',console_status=final_status,ledger=True,output=data.parent,snapshot=snapshot,seal=seal)
        exec(code,env)
    replay(snapshot,snapshot+b'detached\\n')
    stale=b'Duo219 stale close_part name=V3 ok=true after close\\n'
    duplicate=snapshot.splitlines(True)[-1]
    cases=[(snapshot+stale,snapshot+stale),(snapshot,snapshot+stale),(snapshot,snapshot+duplicate),
           (b'new\\n'+snapshot,b'new\\n'+snapshot),(snapshot,snapshot[:-1]),(snapshot,snapshot,2),(snapshot,snapshot,0,2)]
    for case in cases:
        try:replay(*case)
        except (RuntimeError,ValueError):pass
        else:raise AssertionError(case)
    print('I2 file and final log re-read: 1 pass, 7 stale/replaced/duplicate/error endings rejected')


'''+s[a:]
p.write_text(s)
p=Path('test_receipt.py')
s=p.read_text().replace("    from test_host import trace","    from test_host import trace,post_copy")
s=s.replace("    assert len(result['independent_empty_frames'])==39","""    assert len(result['independent_empty_frames'])==39
    assert result['terminal_schema']==2 and result['c03_revision']==5
    assert not any(result[k] for k in ('v_allowed','deadline_proven_by_archived_log','image_equivalence_proven','artifact_binding_proven'))""")
s=s.replace("        test_close(data,root,fixture,meta,app,tables,real)","        post_copy(data,(root/'launch.log').read_bytes(),lab['seal'])\n        test_close(data,root,fixture,meta,app,tables,real)")
s=s.replace("        log(final.split('V219')[0])","""        log(final.replace('"late": []','"unexpected": [], "late": []'))
        assert verify.verify(root,c03=6)['c03_revision']==6
        log(final.replace('"late": []','"unexpected": ["X"], "late": []'))
        rejected('Wrong public close fields')
        log(final.split('V219')[0])""")
p.write_text(s)
