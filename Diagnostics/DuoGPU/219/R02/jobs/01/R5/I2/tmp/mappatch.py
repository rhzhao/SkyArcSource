from pathlib import Path
p=Path('duo-map-cut.py')
s=p.read_text().replace('import tempfile','import tempfile\nimport zlib').replace("'overflow','timeout','invalid','unsettled'","'overflow','timeout','invalid','unsettled','unconfirmed'").replace("'invalid','overflow','unsettled'","'invalid','overflow','unsettled','unconfirmed'")
s=s.replace("    lab=ready['lab']","""    lab=ready['lab']
    require(lab['build_scope'] in ('legacy','strict') and re.fullmatch('[0-9a-f]{64}',lab['build_manifest']),
            'Missing R5 build binding')""")
s=s.replace("    require(meta['schema']==2","    require(meta.get('protocol')==PROTOCOL and meta['schema']==2")
s=s.replace("            sub=row['submit_s']","""            require(type(row['epoch']) is int and row['epoch']==row['seq']+1
                    and type(row['drawable_id']) is int and 0<=row['drawable_id']<2**64
                    and type(row['settle_epoch']) is int and
                    (row['settle_epoch']>0 and (i==1 or row['settle_epoch']>maps[-2]['settle_epoch'])
                     if is_map else row['settle_epoch']==0),'Wrong map generation')
            sub=row['submit_s']""")
s=s.replace("            if done:\n                a,b=", """            for cb in (shown,done):
                if cb:
                    require(type(cb['epoch']) is int and cb['epoch']==row['epoch']
                            and cb['seq']>row['seq'] and 0<=cb['s']-row['submit_s']<5,
                            'Stale, late or premature callback')
            if done:
                a,b=""")
s=s.replace("and done['status']==4 and row['submit_s']<=a<b","and type(done['status']) is int and done['status']==4 and row['submit_s']<=a<b<=done['s']")
s=s.replace("                require(finite(t) and t>prev","""                row['present_cb_s']=shown['s']
                row['present_callback_before_gpu_end']=shown['s']<done['gpu_end_s'] if done else None
                require(type(shown['drawable_id']) is int and shown['drawable_id']==row['drawable_id']
                        and type(shown['settle_epoch']) is int and shown['settle_epoch']==row['settle_epoch']
                        and finite(t) and t<=shown['s'] and t>prev""")
s=s.replace("    notes=rows('notes')","""    handoff_confirmed=False
    try:
        last_map=maps[-1]
        stale=any(r['event'] in STREAM|{'cut','skip'} and r['seq']>last_map['seq'] for r in events)
        require(settled and not stale and last_map['streaming'] is False and
                samples[-1]['seq']<last_map['seq'],'Stale or non-static terminal capture')
        expected_state=dict(schema=2,map_frames=n,final_epoch=last_map['epoch'],
                            settle_epoch=last_map['settle_epoch'],settled=True,confirmed=True,
                            gpu_callbacks=len(callbacks),present_callbacks=len(callbacks),zero_present=0)
        require(canonical(one('end')['handoff'])==canonical(expected_state),'No terminal presentation proof')
        handoff_confirmed=not (zero or gaps or bad or errors)
    except ERRORS as err:
        errors.append('Unconfirmed map handoff: '+str(err))
    notes=rows('notes')""")
s=s.replace('        unit_digest=meta.get','        handoff_confirmed=handoff_confirmed,unit_digest=meta.get')
s=s.replace('def write_results(',Path('tmp/mapio').read_text()+'def write_results(')
s=s.replace("        save(dest,name,files[name])\n\n\ndef launch_args", "        save(dest,name,files[name])\n    seal_result(dest,json.loads((dest/'run.json').read_text()))\n\n\ndef launch_args")
s=s.replace("        meta['unit_digest']=", "        meta['protocol']=PROTOCOL\n        meta['unit_digest']=")
s=s.replace("        meta['stop']=record(device,meta,dest)","""        meta['stop']=record(device,meta,dest)
        received=terminal(plain(dest/'launch.log').decode(errors='replace'),meta['run'])
        require(received is not None and received==meta['stop'],'Missing or inconsistent terminal receipt')
        pull_pair(device,meta,dest)
        check_pair(dest,meta)""")
s=s.replace("        save(dest,'metrics.json',files['metrics.json'])\n    except OSError as exc:", """        save(dest,'metrics.json',files['metrics.json'])
        if not failures and 'error' not in meta:
            seal_result(dest,meta)
    except ERRORS as exc:""")
s=s.replace("    meta=json.loads((dest/'run.json').read_text())\n    for k,v in expected.items():","""    stamp=plain(dest/'complete.json')
    meta=unique(plain(dest/'run.json'))
    require(canonical(unique(stamp))==canonical(closure(dest,meta,True)),'Unsealed or altered map files')
    for k,v in expected.items():""")
s=s.replace('    return result\n\n\ndef pair(flight',"""    require(plain(dest/'complete.json')==stamp,'Archive changed')
    return result


def pair(flight""")
p.write_text(s)
