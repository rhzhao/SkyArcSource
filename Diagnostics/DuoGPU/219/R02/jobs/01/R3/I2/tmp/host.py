from pathlib import Path
p=Path('duo-nora.py')
s=p.read_text()
s=s.replace('def validate(run_dir, **expected):','''def motion_indices(window):
    match=re.fullmatch(r'([0-9]+)-([0-9]+)',window)
    require(match,'Use LO-HI')
    lo,hi=map(int,match.groups())
    require(0<=lo<=hi<630 and hi-lo<32,'Window out of bounds')
    return range(lo,hi+1)


def check_motion(path,window,rows,photos,receipt):
    indices=motion_indices(window)
    folder=path/'Motion'
    require(folder.is_dir() and not folder.is_symlink(),'Missing or linked Motion directory')
    names=[f'frame-{i:04}.png' for i in indices]
    require(sorted(p.name for p in folder.iterdir())==names,'Motion file set mismatch')
    ordered=[]
    for i,name in zip(indices,names):
        p=folder/name
        require(p.is_file() and not p.is_symlink(),'Invalid motion file')
        sha=verify_photo(p,(2853,2007))
        if receipt is not None:
            require(receipt['hashes'].get('data/Motion/'+name)==sha,'Motion receipt mismatch')
        if i in SHOTS:
            number=SHOTS.index(i)+1
            require(rows[i]['id']==f'{number:02}' and photos[f'Nora-{number:02}.png']==sha,
                    'Overlap differs from numbered image')
        ordered.append(dict(index=i,serial=i+61,name=name,sha256=sha))
    return dict(window=window,full_nora_checked=True,receipt_checked=receipt is not None,frames=ordered)


def validate(run_dir, **expected):''')
s=s.replace("    meta = json.loads((run_dir/'run.json').read_text())", """    manifest=run_dir/'run.json'
    require(manifest.is_file() and not manifest.is_symlink(),'Missing or linked run.json')
    meta = json.loads(manifest.read_text())
    window=expected.pop('motion219',None)
    if 'motion219' in meta:
        require(window in (None,meta['motion219']) and type(meta['motion219']) is str,'Wrong motion window')
        window=meta['motion219']""")
s=s.replace("    app = json.loads((path/'nora219.json').read_text())","""    require(not path.is_symlink(),'Linked run data')
    if window is not None:
        motion_indices(window)
        require(meta['mode']=='nora-photos' and meta['arm']!='GP' and not meta.get('recovery'),
                'Motion restricted to non-GP Nora photos')
    else:
        require(not (path/'Motion').exists() and not (path/'Motion').is_symlink(),'Undeclared Motion window')
    app = json.loads((path/'nora219.json').read_text())""")
s=s.replace("    if (run_dir/'complete.json').is_file():","""    receipt=None
    if (run_dir/'complete.json').is_file():""")
s=s.replace("        if show>0:", """        if 'displayed' in t or meta['build']>=221:
            require(t.get('displayed')==str(int(show>0)),f'Unexpected displayed flag {serial}')
        if show>0:""")
s=s.replace("                  missing_callbacks=sum", """                  displayed=sum(float(r['present_s'])>0 for r in flight),
                  zero_present=sum(float(r['present_s'])==0 for r in flight),
                  vm_age_max_ms=max(float(r['vm_age_ms']) for r in flight),
                  missing_callbacks=sum""")
s=s.replace("            result['photos'] = {name:verify_photo(path/name,SIZES[q][2:]) for name in photos}", """            result['photos'] = {name:verify_photo(path/name,SIZES[q][2:]) for name in photos}
            if window is not None:
                require(app['interrupted'] is False,'Interrupted motion')
                result['motion219']=check_motion(path,window,rows,result['photos'],receipt)""")
s=s.replace("    parser.add_argument('--build',type=int)","    parser.add_argument('--build',type=int)\n    parser.add_argument('--motion219','--motion',metavar='LO-HI')")
s=s.replace("    if len(set(flags))!=len(flags):","    flags=['--motion219' if v=='--motion' else v for v in flags]\n    if len(set(flags))!=len(flags):")
s=s.replace('                        resources=opts.resources)','                        resources=opts.resources,motion219=opts.motion219)')
s=s.replace("    if opts.mode=='nora' and opts.arm=='GP':","""    if opts.motion219 is not None:
        motion_indices(opts.motion219)
        if opts.mode!='nora-photos' or opts.arm=='GP' or opts.recover_run:
            parser.error('Motion requires non-GP nora-photos')
    if opts.mode=='nora' and opts.arm=='GP':""")
s=s.replace("    (dest/'run.json').write_text", """    if opts.motion219 is not None:
        meta['motion219']=opts.motion219
    (dest/'run.json').write_text""")
p.write_text(s)
p=Path('motion/check.py')
s=p.read_text()
s=s[:s.index('def inspect')]+'''def inspect(data, window, **expected):
    data=Path(data)
    require(data.name=='data' and not data.is_symlink(),'Expected RUN/data')
    result=N['validate'](data.parent,mode='nora-photos',motion219=window,**expected)
    return dict(run=result['run'],**result['motion219'])


'''+s[s.index('if __name__'):]
s=s.replace("    parser.add_argument('--motion219',required=True)", """    parser.add_argument('--motion219','--motion',required=True)
    parser.add_argument('--build',type=int)
    parser.add_argument('--period',type=int,choices=(0,1))
    parser.add_argument('--quality',type=int,choices=(1,2))
    parser.add_argument('--experiment219',dest='arm',choices=N['ARMS'])""").replace('inspect(opts.data,opts.motion219)','inspect(opts.data,opts.motion219,arm=opts.arm,quality=opts.quality,period=opts.period,build=opts.build)')
p.write_text(s)
p=Path('snapshot.py')
s=p.read_text().replace("    if (HERE/'map_patch.py').is_file():","""    import motion_patch
    trial=payload[patch.TRIAL][1]
    emit({patch.TRIAL:(trial,motion_patch.transform(trial))},'motion/full','motion/changes.patch')
    if (HERE/'map_patch.py').is_file():""")
p.write_text(s)
