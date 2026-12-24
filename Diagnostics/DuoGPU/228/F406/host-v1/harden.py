from pathlib import Path
def rep(p,*pairs):
 f=Path(p);s=f.read_text()
 for a,b in pairs:
  assert s.count(a)==1,(f,a)
  s=s.replace(a,b)
 f.write_text(s)
rep('prepare.py',("BASE=load(O/'R2/pins.json')['libs']",""),("def package(build,arms):","def package(build,arms):\n    BASE=load(O/'R2/pins.json')['libs']"),("script.is_relative_to(P) and not script.is_symlink()","script.resolve(strict=True).is_relative_to(P.resolve()) and str(script.resolve())==str(script) and not any(x.is_symlink() for x in (script,*script.parents))"))
rep('check_pair.py',("root=P/'runs'/name","root=P/'runs'/slug(name)"),("require(x['period']==y['period'],'period')","require(x['period']==y['period'] and x['build']==y['build'],'period/build')"),("dest.write_text(json.dumps(result,indent=2))","if dest.exists():require(load(dest)==result,'changed comparison')\n    else:put(dest,result)"))
rep('validate228.py',("r=P/'runs'/label","r=P/'runs'/slug(label)"),("    return result","    require(not result.get('exclude',[]) and not result.get('missing_callbacks',0),'excluded run '+str(result.get('exclude')))\n    return result"))
rep('flight.py',("m,f,n,path=data(name)","m,f,n,path=data(slug(name))"),("abs(alt['p99_ms']-w['p99_ms'])<.000011","all(abs(alt[key]-w[key])<.000011 for key in ('p95_ms','p99_ms','longest_ms'))"),("    samples=[","    require(not stats['exclude'] and len(m['heat'])==1 and max(m['heat'])<2 and m['battery'] in ([1],[2],[3]),'conditions')\n    samples=["))
rep('collect.py',("    for file,crc",'''    expected={'flight.csv','nora.csv','route218.csv'}
    if kind=='nora-photos':expected.update(f'Nora-{i:02d}.png' for i in range(1,6))
    require(kind in ('nora','nora-photos') and m['end_low_power']==0 and set(m['files_crc32'])==expected and {p.name for p in path.iterdir()}==expected|{'nora219.json'},'file list or low power')
    raw=(folder/'launch.log').read_text(errors='replace')
    require(not any(k in raw for k in ('Metal submission error','Duo219 stale','Duo save error','Duo photo error','panicked at','S07Library','S07GPU','Duo meter rejected','GP219 error')),'runtime error')
    if kind=='nora-photos':
        tiles=[k for k in raw.splitlines() if k.startswith('S07Tiles shot=')]
        require(len(tiles)==5 and all('settled=true pending=false' in t for t in tiles),'incomplete streaming')
    require(lab['libs']['apple']==dict(error='',id=0,loaded=True,note='',origin='A',sha256=sha(H/'baseline/A1/apple.metal')),'Apple source')
    for file,crc'''),("('nora-photos','nora-stages','nora')","('nora-photos','nora')"),("    put(folder/'record.json',dict(**valid,hashes=tree(folder)))\n",""),("    require(max(valid['heat'])<2,'heat stop')","""    require(max(valid['heat'])<2,'heat stop')
    from validate228 import extra
    v=extra(name)
    if kind=='nora':require(len(valid['heat'])==1 and valid['battery'] in ([1],[2],[3]),'unstable')
    put(folder/'record.json',dict(**valid,hashes=tree(folder)))"""))
c=Path('collect.py');c.write_text(c.read_text().split('def restore():')[0]+"""if __name__=='__main__':
    raise SystemExit('Use fixed.py, group.py, or park.py only')
""")
rep('provenance.py',("def audit(n):",'''def controls(n,sp):
    import shutil
    logs=P/'logs'
    files=[logs/f'{k}-b{n}.log' for k in ('ios','mac','cpu')]+[logs/f'link-{n}-{k}.log' for k in ('F',*sp['arms'])]
    for name,arch in [('ios','aarch64-apple-ios/'),('mac','')]:
        dest=logs/f'manifest-{name}-b{n}.txt'
        if not dest.is_file():
            src,=(P/'target').glob('native-*/'+arch+'release/build/sky-arc/*/out/lab219_manifest.txt')
            shutil.copyfile(src,dest)
        lines=dest.read_text().splitlines()
        require(lines[0]=='state on' and all(z.startswith(('A ','accept ')) and 'warn:' not in z and 'reject' not in z for z in lines[1:]),'manifest error')
        for lib,arms in sp['libs'].items():
            for arm,h in arms.items():
                require(lines.count(('' if arm=='A' else 'accept ')+f'{arm} {lib} {h}')==1,'manifest hash')
        for lib in ('apple','post'):
            require(lines.count('A '+lib+' '+sha(H/'baseline/A1'/(lib+'.metal')))==1,'A extra')
        files.append(dest)
    return {p.name:sha(p) for p in files}
def audit(n):'''),("    for key,plat","    data['logs']=controls(n,sp)\n    for key,plat"),("found or (mac and v.stem in ('clear_dusk','daylight','night','nocturnal'))","found or (mac and k in ('A/night','A/nocturnal'))"),("        path=Path(c['ios']['app'])","        require(controls(n,spec(n))==c['logs'],'build log changed')\n        require(len(list(root.glob('submitted-*.json')))<3,'install limit')\n        path=Path(c['ios']['app'])"),("        with log.open('xb')as f:","        put(root/f'submitted-{n}.json',dict(at=now(),prior=old,attempt=dest.name,build=n,exe=c['ios']['exe']))\n        with log.open('xb')as f:"),("        after=root/('readback-'+str(n)+'.json')\n        require(verify_build(n,after)==pair,'device changed')\n",""),("        put(root/('installed-'","        after=dest/'after.json'\n        require(verify_build(n,after)==pair,'device changed')\n        put(root/('readback-'+str(n)+'.json'),load(after))\n        put(root/('installed-'"))
