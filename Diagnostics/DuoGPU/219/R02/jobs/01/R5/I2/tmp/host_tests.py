from pathlib import Path
p=Path('map_test.py')
s=p.read_text().replace('import json','import json,zlib')
s=s.replace("meta=dict(run='map-fixture'", "meta=dict(protocol=MAP['PROTOCOL'],run='map-fixture'").replace('lab=dict(libs=libs,',"lab=dict(build_scope='legacy',build_manifest='c'*64,libs=libs,")
s=s.replace("    return meta,events", """    identity(events)
    return meta,events


def identity(events):
    frames={}
    for i,r in enumerate(events):
        r['seq']=i
        if r['event']=='frame':
            frames[r['map'],r['serial']]=r
            r.update(epoch=i+1,drawable_id=i,settle_epoch=r['serial'] if r['map'] else 0)
        elif r['event'] in ('complete','present'):
            row=frames[r['map'],r['serial']]
            r['epoch']=row['epoch']
            if r['event']=='present':
                r.update(drawable_id=row['drawable_id'],settle_epoch=row['settle_epoch'])
    maps=[r for (m,i),r in frames.items() if m]
    count=len(maps)+int((False,60) in frames)
    events[-1].update(reserved=len(events)-1,handoff=dict(schema=2,map_frames=len(maps),
        final_epoch=maps[-1]['epoch'],settle_epoch=maps[-1]['settle_epoch'],settled=True,
        gpu_callbacks=count,present_callbacks=count,zero_present=0,confirmed=True))


def device_pair(meta,ev,dest):
    d=dest/'device'
    d.mkdir()
    body=b''.join((json.dumps(e,separators=(',',':'))+'\\n').encode() for e in ev)
    (d/MAP['RAW']).write_bytes(body)
    marker=dict(schema=2,run=meta['run'],build=meta['build'],entry=meta['entry'],bytes=len(body),
                lines=len(ev),crc32=f'{zlib.crc32(body):08x}',stop=ev[-1]['stop'],reserved=len(ev)-1)
    (d/MAP['COMMIT']).write_text(json.dumps(marker))
""")
s=s.replace("            return 'timeout' if kind=='timeout' else 'observed'","            return 'timeout' if kind=='timeout' else 'invalid' if kind=='invalid' else 'observed'")
s=s.replace("mock.dict(MAP['collect'].__globals__,record=fake)","mock.dict(MAP['collect'].__globals__,record=fake,pull_pair=lambda dev,m,d:device_pair(m,ev,d))")
s=s.replace("            assert MAP['offline'](dest,entry='flight',build=221)==result","""            if kind in ('exception','truncated','timeout','invalid'):
                assert not (dest/'complete.json').exists()
                continue
            assert MAP['offline'](dest,entry='flight',build=221)==result""")
s=s.replace("                except ValueError:","                except (ValueError,OSError):")
s=s.replace("            (dest/'run.json').write_text(json.dumps(meta))","""            identity(ev)
            device_pair(meta,ev,dest)
            (dest/'run.json').write_text(json.dumps(meta))""")
s=s.replace("        try:\n            MAP['pair'](flight,cold)","""        (cold/'complete.json').unlink()
        MAP['seal_result'](cold,cfg)
        try:
            MAP['pair'](flight,cold)""")
p.write_text(s)
p=Path('map_replay.py')
s=p.read_text().replace('import argparse','import argparse\nimport runpy')
s=s.replace('    hashes = seal[\'hashes\']',"""    if seal.get('protocol')=='map219-r5':
        host=runpy.run_path(str(Path(__file__).with_name('duo-map-cut.py')))
        summary=host['offline'](path)
        meta=record(read(path/'run.json'))
        data={k:read(path/'device'/k) for k in (RAW,COMMIT)}
        data.update({k:read(path/k) for k in ('launch.log','metrics.json')})
        require(read(path/'complete.json')==stamp and
                all(sha(v)==seal['hashes'][('device/' if k in (RAW,COMMIT) else '')+k] for k,v in data.items()),
                'changed R5 archive')
        return meta,data,summary,sha(stamp)
    hashes = seal['hashes']""")
s=s.replace("    a, b = (record(data[k+'.json'])","""    require('protocol' not in meta,'Unsealed R5 receipt')
    a, b = (record(data[k+'.json'])""")
s=s.replace("'invalid','unsettled')","'invalid','unsettled','unconfirmed')")
s=s.replace("    if RAW in data or COMMIT in data or meta['build']!=221:", """    modern=meta.get('protocol')=='map219-r5'
    if RAW in data or COMMIT in data or meta['build']!=221:""")
s=s.replace("marker==dict(schema=1,", "marker==dict(schema=2 if modern else 1,")
s=s.replace("    export['qualified_source'] = bool(usable and not flags)", """    if modern:
        usable=usable and old.get('handoff_confirmed') is True and old['status'] in ('complete','settled_short')
    elif meta['build']!=221:
        usable=False
        export['legacy_only']=True
    export['qualified_source'] = bool(usable and not flags)""")
p.write_text(s)
