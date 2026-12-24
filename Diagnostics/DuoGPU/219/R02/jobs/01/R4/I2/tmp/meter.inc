def check_extensions(c,all_samples):
    submitted=c['submitted']
    require(type(submitted) is int and type(c['completed']) is int and
            0<=c['completed']<=submitted and type(c['recovery_requested']) is bool,
            'Malformed submission count or recovery request')
    modern=any(k in c for k in ('gap_version','retirement_unknown','pre_submit','receipt_grace_commands'))
    unknown=c.get('retirement_unknown',False)
    if not submitted:
        require(c['status'] in ('failed','cancelled') and not all_samples and not c['tests']
                and c['valid']==0 and c['recovery_safe'] is False,'Invalid zero-command receipt')
    if modern:
        require(c['gap_version']==2 and type(unknown) is bool
                and c['pre_submit'] is (submitted==0 and not unknown)
                and (not unknown or (not submitted and c['status']=='failed' and c['retired'] is False))
                and (submitted or (c['metadata_stable'] is False and c['content_bound'] is False)),
                'Unverified pre-submit or retirement')
        grace=c['receipt_grace_commands']
        require(type(grace) is list and all(type(i) is int and 1<=i<=submitted for i in grace)
                and grace==sorted(set(grace)) and (not grace or c['backgrounded'] is True),
                'Invalid callback grace')
        for test in c['tests']:
            group=sorted((s for s in all_samples if s['role']!='reference_warmup' and
                          (s['block'],s['block_n'])==(test['test'],test['n'])),key=lambda s:s['command'])
            gaps=[s['gpu_gap_ms'] for s in group]
            require(all(g is None or type(g) in (int,float) and math.isfinite(g) and g>=0 for g in gaps),
                    'Invalid gap')
            first=next((i for i,s in enumerate(group) if s['role']=='before' and s['ordinal']==0),None)
            last=next((i for i in reversed(range(len(group))) if group[i]['role']=='after'
                       and group[i]['ordinal']==2),None)
            inside=[] if test['drift_incomplete'] or first is None or last is None else gaps[first+1:last+1]
            require(test['pre_warmup_gap_ms']==(gaps[0] if group and group[0]['role']=='warmup' else None)
                    and test['max_gap_ms']==max((g for g in gaps if g is not None),default=None)
                    and test['bracket_max_gap_ms']==(max(inside) if inside and None not in inside else None),
                    'Inconsistent control bracket')
    if any(k in c for k in ('lean_host','fixture_audit','deferred_verified','deferred_verify_ms')):
        ms=c['deferred_verify_ms']
        require(modern and c['lean_host'] is True and c['mode'] in ('quick','full')
                and not c['recovery_requested'] and not c['dvfs_guard']
                and type(c['deferred_verified']) is bool and 'fixture_audit' in c
                and (ms is None or type(ms) in (float,int) and math.isfinite(ms) and ms>=0)
                and (c['status']!='passed' or c['deferred_verified'] and ms is not None
                     and isinstance(c['fixture_audit'],dict) and c['fixture_audit']),
                'Invalid isolated host experiment')
    return modern


