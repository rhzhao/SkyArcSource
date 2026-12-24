from pathlib import Path
p=Path('patch.py')
s=p.read_text()
s=s.replace('def host_sources(files, g3=False):','def host_sources(files, g3=False, gi=False):')
s=s.replace("""    if g3 is not False:
        variant = 'G' if g3 is True else g3
        if variant not in ('G','GI'):
            raise ValueError('GP219 choose an independent G or GI bundle')""","""    if type(g3) is not bool or type(gi) is not bool or (gi and not g3):
        raise ValueError('GP219 GI requires g3=True and gi=True')
    if g3:
        variant = 'GI' if gi else 'G'""")
s=s.replace('def apply(root: Path, g3=False):','def apply(root: Path, g3=False, gi=False):')
s=s.replace('    out = host_sources(files, g3)',"""    if gi:
        reject_foreign_arms(apple/'bench219')
    out = host_sources(files, g3, gi)""")
s=s.replace("    name, h1, h2 = DIAGNOSTICS[variant]", "    stem, h1, h2 = DIAGNOSTICS[variant]")
s=s.replace("        data = (here/(name+suffix)).read_bytes()", "        data = (here/(stem+suffix)).read_bytes()")
s=s.replace("'GP219 diagnostic adapter changed: '+name", "'GP219 diagnostic adapter changed: '+stem")
s=s.replace("    if set(hashes) != {'A-E','G-E','A-C','G-C'}:", """    if variant == 'GI' and delta['adapter_sha256'] != INPLACE:
        raise ValueError('GP219 GI creator mismatch')
    if set(hashes) != {'A-E','G-E','A-C','G-C'}:""")
s=s.replace("            seen.add(digest)", """            if variant == 'GI' and (value.count('scene_ray(')!=4 or 'g3_glass_ray(' in value or
                    value.count('= scene_ray(g3Unused, ')!=2 or value.count('= scene_ray(obs, ')!=1 or
                    value.count('g3_encode(obs,')!=24):
                raise ValueError('GP219 GI glass routing drift')
            seen.add(digest)""")
p.write_text(s)
p=Path('verify.py')
s=p.read_text().replace("gi=third(patch.host_sources(f,g3='GI'))","gi=third(patch.host_sources(f,g3=True,gi=True))")
s=s.replace("    rejects(patch.host_sources,f,'unknown')","""    rejects(patch.host_sources,f,'GI')
    rejects(patch.host_sources,f,False,True)
    rejects(patch.host_sources,f,True,'GI')
    require('g3_glass_ray(' not in gi['gp219.rs'],'old G in GI')
    require('const VARIANT: &str = "D";' in b['gp219.rs'],'default not off')""")
s=s.replace("        hooks['pipeline.rs']=v3['pipeline'](files['pipeline.rs'])","""        hooks['pipeline.rs']=v3['pipeline'](files['pipeline.rs'])
        hooks['geometry.rs']=v3['draw_tap'](files['geometry.rs'])""")
p.write_text(s)
