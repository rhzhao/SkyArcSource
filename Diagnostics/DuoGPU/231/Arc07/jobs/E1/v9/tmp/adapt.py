from pathlib import Path
import re, hashlib
p=Path('chronology232.py')
s=p.read_text().replace('SIMILAR_TICKS=100   # 1 microsecond', '''SIMILAR_TICKS=10000 # 100 microseconds at 10 ns per tick
SPEC_LAG_US=US      # bounded spec-to-debit delay, independent of 180 s cooldown''')
s=s.replace('        matches={}', '        matches={}\n        fine={}')
s=s.replace('            matches[clock]=[count,n]', '''            matches[clock]=[count,n]
            fine[clock]=[sum(abs(a-b)<=100 for a,b in zip(left,right)),n]''')
s=s.replace('        results.append(dict(left=i,right=j,within_1us=matches))', '''        # A row-local shift applied to all three streams keeps the duration
        # unchanged. Check this invariant separately from interval similarity.
        def durations(device):
            start,end=device['gpu_start'],device['gpu_end']
            a,b=start['intervals_ticks'],end['intervals_ticks']
            require(len(a)==len(b),'Missing GPU intervals')
            out=[end['first_tick']-start['first_tick']]
            for x,y in zip(a,b):out.append(out[-1]+y-x)
            return out
        a,b=(durations(clocks[k]['device']) for k in (i,j))
        length=min(len(a),len(b))
        exact=sum(x==y for x,y in zip(a,b))
        require(exact*100<REPEAT_PERCENT*length,
                f'Reused GPU durations at {i},{j}: {exact}/{length}')
        results.append(dict(left=i,right=j,within_1us=fine,within_100us=matches,
                            gpu_duration_equal=[exact,length]))''')
s=s.replace("    return dict(**window,spec_sha256=item['spec'],snapshot_sha256=item['snapshot_sha256'],", """    # Compare against every immediately adjacent ledger item even when it is
    # excluded from the pair, aborted, or reserved for some other purpose.
    if index:
        prior=summary['windows'][index-1]
        require(wall['before_us']>prior['ended_us'] and wall['launch_us']>prior['ended_us'],
                'Controller preflight overlaps previous launch')
    if index+1<len(entries):
        following=summary['windows'][index+1]
        require(wall['after_us']<following['at_us'],'Controller readback overlaps next launch')
    require(0<=window['at_us']-wall['launch_us']<=SPEC_LAG_US,'Stale spec relative to launch debit')
    return dict(**window,spec_sha256=item['spec'],snapshot_sha256=item['snapshot_sha256'],""")
p.write_text(s)
p=Path('uniforms232.py')
s=p.read_text().replace('def step(prior,index,current):','def step(prior,index,current,alerts):').replace('    # Keep a 0.16 points/s stop threshold and report the unresolved state.','    # v9 records this uncalibrated trend without treating it as evidence.')
s=s.replace("        require(0.<old_fan-fan<=.16*(index-j)/30.,f'Fan outlier at {index}')","""        if not 0.<old_fan-fan<=.16*(index-j)/30.:
            alerts.append(dict(code='unverified_fan_trend',previous=j,index=index,
                               previous_n1=old_fan,current_n1=fan,
                               change_per_s=(fan-old_fan)*30./(index-j)))""")
s=s.replace('    prior=None','    prior=None\n    alerts=[]').replace('prior=step(prior,i,current)','prior=step(prior,i,current,alerts)')
s=s.replace('fan_outlier_limit_per_s=.16,complete_simulation_verified=False,world_generation_authenticated=False)', '''fan_trend_calibrated=False,fan_warning_threshold_per_s=.16,fan_warnings=alerts,
                complete_simulation_verified=False,world_generation_authenticated=False)''')
p.write_text(s)
def h(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
p=Path('collect232.py')
s=p.read_text().replace('v8','v9')
s=re.sub("CLOCK_SHA='[a-f0-9]+'","CLOCK_SHA='"+h('chronology232.py')+"'",s)
s=re.sub("UNIFORM_SHA='[a-f0-9]+'","UNIFORM_SHA='"+h('uniforms232.py')+"'",s)
first=s.index('    def telemetry(selected):')
middle=s.index("    app=load(folder/'data/nora219.json')")
last=s.index("    selected={r['serial']")
v=s[first:middle]
v=v.replace("        raise Excluded232(dict(exclude=[str(drop)]","        result=dict(exclude=[str(drop)]")
v=v.replace('device_repeat_authenticated=False)) from drop',"""device_repeat_authenticated=False,contract='E1-v9-offline',
                               original_snapshot_matched=True,synthetic=fixture,run=label)
        finish(result)
        raise Excluded232(result) from drop""")
new="""    # Integrity precedes all interpretation of heat or drawable loss.
    data=folder/'data'
    require(data.is_dir() and not data.is_symlink(),'Linked or missing data')
    inputs=hashes(folder)
    require(CLOCK['seal'](inputs)==wall['debit']['snapshot_sha256'],
            'Original transcript or external export snapshot changed')
    record=load(folder/'record.json') if has_record else None
    if has_record:
        require(type(record) is dict and record.get('hashes')==inputs,
                'Incomplete, stale or damaged receipt')

    def finish(result):
        # A failed run may never bypass an existing receipt or use a file
        # that changed between initial seal verification and interpretation.
        require({p.name for p in folder.iterdir()}==contents and hashes(folder)==inputs,
                'Export changed during verification')
        if has_record:
            require(regular(folder/'record.json'),'Changed receipt file')
            exact_record(record,result,inputs)
            exact_record(load(folder/'record.json'),result,inputs)

"""
s=s[:first]+new+s[middle:last]+v+s[last:]
s=s.replace("    if exclusions:\n        raise Excluded232(result)\n    if kind=='nora-photos':","    if kind=='nora-photos':")
a=s.index("    # External controller snapshot must")
b=s.index("    return result\n\n\ndef extra",a)
s=s[:a]+"""    result['original_snapshot_matched']=True
    finish(result)
    if exclusions:
        raise Excluded232(result)
"""+s[b:]
p.write_text(s)
p=Path('compare232.py')
s=p.read_text().replace('v8','v9')
s=re.sub("COLLECT_SHA='[a-f0-9]+'","COLLECT_SHA='"+h('collect232.py')+"'",s)
s=s.replace("    for j in ([2,1,0] if period==0 else [1]):","""    result['fan_warnings']=[dict(run=r['run'],alerts=r['uniforms_v9']['fan_warnings']) for r in runs]
    result['fan_trend_calibrated']=False
    for j in ([2,1,0] if period==0 else [1]):""")
p.write_text(s)
