from pathlib import Path
p=Path('check.py')
s=p.read_text()
s=s.replace("    def release(d):", """    def release(d):""")
s=s.replace("        assert day_only()['status']=='INPUT_CHECKS_ONLY'", """        assert day_only()['status']=='INPUT_CHECKS_ONLY'
        assert run({0:requests[0][::-1]})['periods']['day']==result['periods']['day']
        # Mutation on the second release read tests the final multi-period recheck.
        seq=[]
        def changed(d):
            seq.append(d)
            return cert if len(seq)==1 else dict(cert,source='a'*64)
        with patch.object(v,'release',changed):
            blocked('new build mid-read',day_only,'release changed')
        assert seq==[root,root]
        seq.clear()
        def touched(d):
            seq.append(d)
            if len(seq)==2:file.write_bytes(raw[:-1])
            return cert
        try:
            with patch.object(v,'release',touched):
                blocked('late photo replacement',day_only,'changed during comparison')
        finally:file.write_bytes(raw)
        # CLI parsing and output only, still the synthetic root and certificate.
        from contextlib import redirect_stdout
        from io import StringIO
        import sys
        with patch.dict(g.main.__globals__,protocols=lambda:(v,c,fr),parent=lambda _:proof):
            with patch.object(sys,'argv',['guard.py','--day','dayEdits','--day','dayBase',
                                          '--dusk','duskBase','duskEdits']),redirect_stdout(StringIO()) as text:
                assert g.main()==0
            output=json.loads(text.getvalue())
            assert set(output['periods'])=={'day','dusk'} and not output['image_approval']
            assert [a['id'] for a in output['periods']['day']['quality']['1']['groups']['F']['redo']['views']]==list(v.IDS)
        # An intact receipt and a completely re-hashed failure log still cannot pass.
        idx=path/'finished.json'
        cover=part/'complete.json'
        console=part/'launch.log'
        keep=[(x,x.read_bytes()) for x in (idx,cover,console)]
        try:
            console.write_bytes(console.read_bytes()+b'Metal submission error\\n')
            signed=v.obj(cover.read_bytes())
            signed['hashes']['launch.log']=v.sha(console.read_bytes())
            put(cover,signed)
            put(idx,dict(runs=[v.sha(cover.read_bytes())]))
            blocked('resealed failed run',day_only,'failed launch')
        finally:
            for x,y in keep:x.write_bytes(y)
        print('Tag order independent; joined CLI preserves DYN-01..06. Late mutations blocked.')""")
s=s.replace('    with TemporaryDirectory(dir=HERE/\'tmp\') as scratch', '''    (HERE/'tmp').mkdir(exist_ok=True)
    with TemporaryDirectory(dir=HERE/'tmp') as scratch''')
p.write_text(s)
