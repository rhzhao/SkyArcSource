from pathlib import Path
p=Path('duo-nora.py')
s=p.read_text().replace('motion motion_window','motion window').replace('Motion motion_window','Motion window')
s=s.replace("        require(item['id']==i and type(item['loaded']) is bool,'Bad library id or flag')","""        require(item['id']==i and type(item['loaded']) is bool,'Bad library id or flag')
        require(item.get('error','')=='','Rejected library compilation: '+key)""")
s=s.replace("        require(meta['mode']=='nora-photos' and meta['arm']!='GP' and not meta.get('recovery'),","""        require(meta['build']>=220 and meta['mode']=='nora-photos' and meta['arm']!='GP' and not meta.get('recovery'),""")
s=s.replace("    require(app['files_crc32']==", """    require(all((path/k).is_file() and not (path/k).is_symlink() for k in names+['nora219.json']),
            'Missing or linked telemetry')
    require(app['files_crc32']==""")
s=s.replace("    if (run_dir/'complete.json').is_file():","""    require(not (run_dir/'complete.json').is_symlink(),'Linked receipt')
    if (run_dir/'complete.json').is_file():""")
s=s.replace("        require('Duo219 stale' not in log.read_text(errors='replace'), 'Stale snapshot in log')", """        launch=log.read_text(errors='replace')
        require(not any(error in launch for error in ('Duo219 stale','Metal submission error',
                'Duo save error','Duo photo error')), 'Stale snapshot, failed capture or submission in log')""")
s=s.replace("    if build<219 or opts.build not in (None,build):","    if build<(220 if opts.motion219 else 219) or opts.build not in (None,build):")
p.write_text(s)
p=Path('motion_patch.py')
s=p.read_text().replace('a.as_str() == "--motion219" || a.starts_with("--motion219=")','matches!(a.as_str(),"--motion219"|"--motion") || a.starts_with("--motion219=") || a.starts_with("--motion=")').replace('if key != "--motion219" ||','if !matches!(key.as_str(),"--motion219"|"--motion") ||')
p.write_text(s)
p=Path('motion/cpu.rs')
s=p.read_text().replace('    run(None);','''    run(None);
    assert_eq!(parse("--motion 0-31",photo),Ok(Some((0,31))));
    assert!(parse("--motion 0-31 --motion219 0-31",photo).is_err());''')
p.write_text(s)
p=Path('motion/selftest.py')
s=p.read_text().replace('    app.update(interrupted=False)','''    meta.update(build=221,motion219="489-518")
    app.update(interrupted=False,build='221',end_battery_state=2,end_thermal=1,end_low_power=0)
    lab=app['lab']
    lab.update(partial='',content='a'*16,seal_version=2)
    lab['seal']=n['generation'](lab)
    for r,t in zip(tables['flight.csv'],tables['nora.csv']):
        t['displayed']=str(int(float(r['present_s'])>0))''')
s=s.replace("        reject(check,target,'489-517')","""        reject(check,target.parent,'489-518')
        for attr,wrong in [('seal','f'*16),('content','b'*16),('rt','active=false')]:
            with mock.dict(files,{'nora219.json':json.dumps(dict(app,lab=dict(lab,**{attr:wrong}))).encode()}):
                reject(check,target,'489-518')
        with mock.dict(lab['libs']['clear_dusk'],error='compilation failed'):
            with mock.dict(files,{'nora219.json':json.dumps(app).encode()}):
                reject(check,target,'489-518')
        with mock.dict(files,{'route218.csv':files['route218.csv']+b'\\n'}):
            reject(check,target,'489-518')
        reject(check,target,'489-517')""")
s=s.replace('wrong range, interrupted and GP rejection','missing run.json, CRC, stale seal/content, RT, compile, range, interrupted and GP rejection')
p.write_text(s)
p=Path('map_cut219.rs')
s=p.read_text().replace('ids: [u32; SLOTS]', 'ids: [u16; SLOTS]').replace('id > u32::MAX as usize','id > u16::MAX as usize').replace('= id as u32;', '= id as u16;')
p.write_text(s)
p=Path('map_patch.py')
s=p.read_text().replace("    if 'fn load_json(' not in (root/P['APPLE']/'lab218.rs').read_text():","""    lab=(root/P['APPLE']/'lab218.rs').read_text()
    if not all(a in lab for a in ('fn load_json(', 'fn content(', 'fn meta_json(', 'fn diag_on(')):""")
p.write_text(s)
