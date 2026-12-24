from pathlib import Path
p=Path('verify.py')
s=p.read_text().replace('/R1/','/R2/')
s=s.replace('        rejects(patch.transform,a)\n',"""        for mode in ('off','on','split'):
            require(patch.transform(a,mode)==a,'apple/post drift')
            rejects(patch.transform,a+' ',mode)
            rejects(patch.transform,'GARBAGE',mode)
""")
s=s.replace("        require(not [n for n in notes if n['level']=='FAIL'], str(notes[:5]))",'''        fails=[n for n in notes if n['level']=='FAIL']
        require(not fails, str(fails[:5]))''')
s=s.replace("    _, f['scene.rs']=v1", "    f['geometry.rs'], f['scene.rs']=v1")
s=s.replace("        f[n]=i1['transform'](n,f[n])","        f[n]=i1['hooks_source'](n,f[n],False)")
s=s.replace('''    a=patch.host_sources(f)
    b=patch.host_sources(third(f))
    require(set(b)==set(third(a)), 'V3/G1 hook composition')''','''    a=patch.host_sources(f)
    b=third(a)
    pair=third(patch.host_sources(f,g3=True))
    require(pair['gp219.rs'].count('struct G3Observation {')==21, '20 G3 sources')
    require('super::gp219::pick(lib, lab::pick(lib, a))' in pair['pipeline.rs'], 'G3 selection')
    require('const EXTRA: &[Plane] = &[];' in b['gp219.rs'],'unexpected G3 source')
    for key in ('trial.rs','mod.rs','scene.rs','render.rs','geometry.rs','trace.rs','v219.rs'):
        require(b[key] == pair[key], 'host drift '+key)
    require('warmup/route218.csv' in a['trial.rs'] and
            'std::iter::once(row).enumerate()' in a['trial.rs'], 'cold route mismatch')
    for file,source in (('normal',a),('paired',pair)):
        require('night_pair219(d)' in source['scene.rs'] and
                'self.gp219_night.as_ref()' in source['scene.rs'] and
                'let raw = if super::gp219::active()' in source['pipeline.rs'],'night replay '+file)
    print('independent G3 A/G × ID/material and ordinary GP assembled in memory after R2 C03')
    for key in ('pipeline.rs','gp219.rs'):
        subprocess.run([os.environ.get('FMT','rustfmt'),'--edition','2021','--config',
                        'skip_children=true','--emit','stdout'],input=pair[key].encode(),
                       stdout=subprocess.DEVNULL, check=True)''')
s=s.replace("'gp.ready.set(measured && gp.requested.get()'","'gp.confirm(cmd, self.gp219_snapshot('")
s=s.replace("'targets.ready.replace(false)'","'targets.verified.take()'")
s=s.replace("V3 before or after GP", "GP then V3")
s=s.replace("'targets.verified.take()' in b['gp219.rs']", "'targets.verified.take()' in ''.join(b['gp219.rs'].split())")
p.write_text(s)
