from pathlib import Path
p=Path('host_hooks.py')
s=p.read_text()
s=s.replace("""    return nora_source,flight_source""","""    # I2's Nora driver and the fixed-shot driver share this command builder.
    # Keep the actual app selectors (never any host/device arguments) in the
    # already-created run record for M5's independent GP audit.
    launch="    log = output / 'launch.log'"
    flight_source=one(flight_source,launch,\"\"\"    if getattr(opts,'arm',None)=='GP':
        runfile=output/'run.json'
        record_meta=json.loads(runfile.read_text())
        if record_meta['run']!=run or record_meta['mode']!=opts.mode:
            raise ValueError('GP launch identity mismatch')
        expected_period=opts.period
        if expected_period is None:
            periods={(int(key)-1)//14 for key in record_meta['ids']}
            expected_period=next(iter(periods)) if len(periods)==1 else None
        record_meta.update(arm='GP',quality=opts.quality,period=expected_period,
                           args=args[args.index('--')+1:])
        runfile.write_text(json.dumps(record_meta,indent=2))
\"\"\"+launch)
    if "    if hasattr(opts,'arm'):\\n"+arm in flight_source:
        flight_source=one(flight_source,"    if hasattr(opts,'arm'):\\n"+arm,
                          "    if getattr(opts,'arm',None):\\n"+arm)
    return nora_source,flight_source""")
p.write_text(s)
p=Path('pair.py')
s=p.read_text().replace("default='G')","required=True)")
s=s.replace('    return (deployment,camera,',"""    if meta['variant']=='GI':
        check(str(deployment[0])=='220','GI requires Build 220')
    return (deployment,camera,""")
p.write_text(s)
p=Path('decode.py')
s=p.read_text()
s=s.replace('@lru_cache(maxsize=16)\ndef read_csv', 'def read_csv')
s=s.replace("""    if run_file.is_file():
        check(json.loads(run_file.read_text())['run'] == meta['run'], 'run label mismatch')""","""    if run_file.is_file():
        launch=json.loads(run_file.read_text())
        check(launch['run']==meta['run'] and launch.get('arm','GP')=='GP'
              and launch.get('quality',q)==q and launch.get('period',period) in (None,period),
              'wrong run label, arm, quality or period')
        args=launch.get('args',[])
        if '--gp219-plane' in args:
            check(args.count('--gp219-plane')==1 and args[args.index('--gp219-plane')+1]==meta['plane'],
                  'wrong requested plane')""")
p.write_text(s)
