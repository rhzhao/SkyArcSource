from pathlib import Path
parent=Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406')
txt=(parent/'provenance.py').read_text().replace('n=225\n    for b in (228,229,230):','n=230\n    for b in (231,232):').replace("in ('localNetwork','wired')","=='wired'").replace("n in (228,229,230) and old<n","n in (231,232) and old+1==n").replace("*.json')))<3,","*.json')))<2,")
txt=txt.replace("    for name,arch in", """    if n==231:
        files.append(logs/'link-231-diag.log')
    for name,arch in""")
txt=txt.replace("src,=(P/'target').glob('native-*/'+arch+'release/build/sky-arc/*/out/lab219_manifest.txt')", """key=digest((str(source(n).resolve())+'\\n').encode())[:20]
            candidates=list((P/'target'/('native-'+key)).glob(arch+'release/build/sky-arc/*/out/lab219_manifest.txt'))
            require(candidates and len({sha(p) for p in candidates})==1,'ambiguous manifest')
            src=candidates[0]""")
txt=txt.replace("    paths={}","""    require(all(sha(P/p)==sig for p,sig in sp['scripts'].items()),'source generation script changed')
    paths={}
    if n==231:
        diag=(P/'logs/link-231-diag.log').read_text()
        require(set(sp['diag'])=={'FK','FRQ','FTW'},'diagnostic set')
        for key,h in sp['diag'].items():
            path=source(n)/'graphics/src/apple/diag231'/(key+'.metal')
            require(sha(path)==h and diag.count('diag231/'+key+'.metal facade_fs OK')==1,'PSO')
            paths['diag/'+key]=path""")
txt=txt.replace("require('test result: ok. 2 passed; 0 failed;' in cpu and 'normal_launch_cannot_override ... ok' in cpu,'normal boot tests')","""require('test result: ok.' in cpu and '; 0 failed;' in cpu and 'normal_launch_cannot_override ... ok' in cpu and (n!=231 or 'nora_231_only ... ok' in cpu),'normal boot tests')""")
txt=txt.replace("        dest=root/('attempt-", """        require(gatefile['build']==n and gatefile['tools']=={k:sha(P/k) for k in gatefile['tools']} and 'collect.py' in gatefile['tools'] and 'provenance.py' in gatefile['tools'],'tools or build changed')
        require(time.time() < datetime.datetime.fromisoformat('2026-12-21T04:35:00-08:00').timestamp(),'build freeze ended')
        dest=root/('attempt-""")
Path('provenance.py').write_text(txt)
