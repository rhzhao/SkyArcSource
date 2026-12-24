from pathlib import Path
p=Path('check_collect.py')
s=Path('tmp/gate').read_text()+'\n\n'+p.read_text().split('def test_local(')[1].join(['def test_local(',''])
s=s.replace('def test_local(root,arm,mode):',"""def test_local(root,arm,mode,unprobed=False):
    def preflight(run):
        return frames.preflight(run,unprobed=unprobed)""").replace("run=root/(arm+'-'+mode)","run=root/(arm+'-'+mode+('-plain' if unprobed else ''))")
s=s.replace("    app['run']=RUN","""    app.update(run=RUN,build='221',schema=1,period=1,quality=1,recovery=False)
    app['lab'].update(schema=1,seal=SEAL,seal_version=2,build_scope='strict',build_manifest='4'*64)""")
s=s.replace("    (run/'launch.log').write_text(LOG.replace(MODE,mode))\n    v3=arm=='VO' and mode==MODE", """    v3=arm=='VO' and mode==MODE and not unprobed
    log=PREFIX.replace(MODE,mode)+receipt(arm,v3,unexpected=[])
    (run/'launch.log').write_text(log)
    if mode==MODE: (data/'stages.csv').write_bytes(b'fixture\\n')
    else:
        for i in range(1,6): (data/f'Nora-{i:02}.png').write_bytes(b'fixture')
    if v3:
        for label in ('controls','frames','pages','rows','groups'):
            (data/('v3.'+label+'.csv')).write_bytes(b'fixture\\n')""")
s=s.replace('clean=frames.preflight(run)','clean=preflight(run)').replace('reject(frames.preflight,run)','reject(preflight,run)').replace('assert clean==frames.preflight(run)','assert clean==preflight(run)').replace('reject(frames.verify,run,FLIGHT)','reject(frames.verify,run,FLIGHT,unprobed=unprobed)')
s=s.replace("    for file in ('flight.csv'", """    corrupt(console,PREFIX.replace(MODE,mode).encode())
    corrupt(console,log.replace(SEAL,'0'*16).encode())
    for change in (dict(seal='0'*16),dict(seal_version=1),dict(seal_version=2.0),dict(build_manifest='x'),dict(build_scope='unknown')):
        corrupt(path,json.dumps(dict(app,lab=app['lab']|change)).encode())
    for change in (dict(build='222'),dict(quality=2),dict(period=0)):
        corrupt(path,json.dumps(app|change).encode())
    corrupt(path,original[path].replace(b'"schema": 1',b'"schema": 1, "schema": 1'))
    for file in ('flight.csv'""")
s=s.replace("    other[2]['period']=0", """    plain=test_local(root,'VO',MODE,True)
    reject(frames.compare,clean,plain)
    reject(frames.preflight,root/'VO-nora-stages-plain')
    reject(frames.preflight,root/'VO-nora-stages',unprobed=True)
    other[0]['build_manifest']='5'*64
    reject(frames.compare,clean,other)
    other[0]['build_manifest']='4'*64
    other[2]['period']=0""")
p.write_text(s)
