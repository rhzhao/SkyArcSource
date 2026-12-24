def check_gi():
    """Byte-for-byte check of pinned GI only. No old-G adapter or output accepted."""
    src=D/'jobs/02/R2/G3'
    gi=src/'inplace.py'
    for name in ('gi.json','gi_deltas.json'):
        require((HERE/name).read_bytes()==(src/name).read_bytes(),'GI source drift '+name)
    require(patch.sha256(gi.read_bytes()).hexdigest()==patch.INPLACE,'inplace source drift')
    tools=runpy.run_path(str(gi))
    c03=runpy.run_path(str(D/'jobs/01/R2/C03/check.py'))['validate']
    seen=set()
    for plane,i,sha,value in patch.pair_sources('GI'):
        raw=(D/'baseline/A1'/(patch.LIBS[i-1]+'.metal')).read_text()
        full=tools['diagnostic'](raw,plane[0],'M5-ID' if plane[-1]=='E' else 'G3-MAT')
        require(full==value and sha==decode.hash_for(plane,i,'GI'),'wrong GI candidate')
        require(c03(value.encode(),raw)==(True,''),'C03 rejected GI source')
        require(sha!=decode.hash_for(plane,i,'G'),'old G contamination')
        require(value.count('= scene_ray(g3Unused, ')==2 and value.count('= scene_ray(obs, ')==1,
                'bad water or glass entry')
        require(re.findall(r'\[\[.*?\]\]',value)==re.findall(r'\[\[.*?\]\]',raw),'GI ABI change')
        seen.add(sha)
    require(len(seen)==20,'incomplete GI matrix')
    for arm,mode in (('G','on'),('GS','split')):
        for i,lib in enumerate(patch.LIBS):
            raw=(D/'baseline/A1'/(lib+'.metal')).read_text()
            expected=tools['transform'](raw,mode)
            require(patch.sha256(expected.encode()).hexdigest()==patch.GI_FORMAL[arm][i],'GI formal identity')
    # Prove assembly would refuse an installed prior-generation G slot.
    with mock.object(Path,'is_symlink',lambda _:False), mock.object(Path,'exists',lambda p:p.parent.name=='G'), \
            mock.object(Path,'read_bytes',lambda _:b'older candidate'):
        rejects(patch.reject_foreign_arms,HERE/'tmp')
    print('GI creator',patch.INPLACE)
    print('GI only: 20/20 rehydrated byte-identical to R2/G3/inplace.py, C03 20/20, no old G overlap, 10 formal hashes guarded')


def check_forwarding():
    import ast
    import argparse
    # Exercise only argument declarations. No code paths that contact an app.
    for old in ("", "ap.add_argument('--experiment219',dest='arm',choices=('A','G','GS'))",
                "ap.add_argument('--experiment219', choices=ARMS)"):
        src,insert,alias=host_hooks.arm_option(old)
        parser=argparse.ArgumentParser()
        env={'ap':parser,'argparse':argparse,'ARMS':('A','G','GS')}
        exec((src+'\n'+insert.strip()).strip(),env)
        for value in ('A','G','GS','GP'):
            args=parser.parse_args(['--experiment219',value])
            if alias:
                exec('if True:\n'+alias,dict(opts=args))
            require(args.arm==value,'lost arm choice '+value)
        require(sum('--experiment219' in item.option_strings for item in parser._actions)==1,'duplicate GP flag')
    rejects(host_hooks.arm_option,old+'\n'+old)
    print('existing named/literal and absent arm parser: exactly one registration, A G GS GP preserved')


