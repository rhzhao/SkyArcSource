from pathlib import Path
p=Path('patch.py')
s=p.read_text().replace('SHA = {', '''HOOK_MARKERS = {RENDER: ['// I2-219 submission','// I2-220 postcommit',
                         't.submitting(&self.submitted);','t.committed219();']}
SHA = {''')
p.write_text(s)
p=Path('probe.rs')
s=p.read_text().replace('            "recovery_safe",','''            "recovery_safe",
            "drift_version",
            "dvfs_guard",
            "content_bound",
            "backgrounded",
            "missing_callback",
            "metal_error",
            "metadata_stable",
            "recovery_requested",''')
p.write_text(s)
p=Path('duo-nora.py')
s=p.read_text().replace(",content=lab.get('content'),seal=lab.get('seal')","").replace('                  **frozen)', """                  content=app['lab'].get('content'),seal=app['lab'].get('seal'),**frozen)""")
s=s.replace("    require((h['mode'] in", """    if int(app['build'])>=221 or h.get('drift_version') is not None:
        require(h['drift_version']==3 and h['content_bound'] is True and h['recovery_requested'] is True
                and h['metadata_stable'] is True and h['dvfs_guard'] is False and h['backgrounded'] is False
                and h['missing_callback'] is None and h['metal_error'] is None,'Invalid recovery guard')
    require((h['mode'] in""")
p.write_text(s)
p=Path('duo-meter-export.py')
s=p.read_text().replace('def validate(dest,run=None,build=None,mode=None):','''def check_drift_v3(device,checks):
    guard=checks['dvfs_guard']
    probes=checks['settle_samples']
    require(checks['drift_version']==3 and type(guard) is bool and isinstance(probes,list)
            and (guard or not probes) and (not guard or (checks['mode'] in ('quick','full')
            and checks['recovery_requested'] is False)),'Invalid DVFS guard')
    base=device['thermal0']
    excursion=base!=device['thermal1']
    for r in checks['tests']+checks['samples']+probes:
        require(all(type(r[k]) is int and r[k] in range(4) for k in ('thermal0','thermal1')),
                'Invalid thermal sample')
        excursion |= r['thermal0']!=base or r['thermal1']!=base
    require(not excursion or checks['drift'],'Unreported thermal excursion')
    require(not any(s['role']=='dvfs_settle' for s in checks['samples']),'Settle in measured sequence')
    all_samples=checks['samples']+probes
    for group in (checks['samples'],probes):
        seq=[s['command'] for s in group]
        require(seq==sorted(seq) and all(type(i) is int and 1<=i<=checks['submitted'] for i in seq),
                'Wrong submission order')
    require(len(set(s['command'] for s in all_samples))==len(all_samples),'Repeated meter command')
    counts={}
    prev=None
    for item in sorted(all_samples,key=lambda s:s['command']):
        if item['role']=='dvfs_settle':
            key=item['block'],item['block_n']
            ordinal=counts.get(key,0)
            require(prev and (prev['block'],prev['block_n'])==key
                    and prev['role']==('warmup' if not ordinal else 'dvfs_settle')
                    and item['command']==prev['command']+1 and item['ordinal']==ordinal<4
                    and item['valid'] is False and (item['test'],item['n'])==('writes',262144),
                    'Invalid settle probe placement or identity')
            counts[key]=ordinal+1
        elif prev and prev['role']=='dvfs_settle':
            require(item['role']=='before' and item['ordinal']==0
                    and (item['block'],item['block_n'])==(prev['block'],prev['block_n']),
                    'Settle outside control bracket')
        prev=item
    if checks['status']=='passed':
        require(prev and prev['role']!='dvfs_settle' and not any(s.get('cancelled') or s['errors'] for s in probes),
                'Unfinished or failed guard')
    seal=checks['recovery_seal']
    lab=device['app_libraries']
    require(seal['seal']==[checks['seal_before'],checks['seal_after']] and
            seal['content']==lab['content'] and seal['seal_version']==lab['seal_version']==2
            and checks['content_bound'] is bool(re.fullmatch('[0-9a-f]{16}',lab['content']))
            and (not checks['recovery_requested'] or checks['content_bound'] is True),
            'Inconsistent content handoff')
    return (device['rt'] is True and checks['backgrounded'] is False and checks['missing_callback'] is None
            and checks['metal_error'] is None and checks['metadata_stable'] is True)


def validate(dest,run=None,build=None,mode=None):''')
s=s.replace('    expected=complete and',"""    if 'drift_version' in checks or int(checks['build'])>=221:
        safe=check_drift_v3(device,checks)
        complete=complete and safe
    expected=complete and""")
s=s.replace('                expected=expected,drift_incomplete=',"""                expected=expected,dvfs_guard=checks.get('dvfs_guard'),settle_count=len(checks.get('settle_samples',[])),
                drift_incomplete=""")
p.write_text(s)
p=Path('motion/selftest.py')
s=p.read_text().replace('/02/R2/', '/02/R3/').replace('R2 trial','R3 trial')
s=s.replace("        result=check(target,'489-518')", """        keep=files.pop('run.json')
        reject(check,target,'489-518')
        files['run.json']=keep
        result=check(target,'489-518')""")
p.write_text(s)
p=Path('motion/cpu.rs')
p.write_text(p.read_text().replace('transformed R2','transformed R3').replace('pub fn finish(mut self)->io::Result<()>{self.0.flush()}','pub fn finish(self)->io::Result<()>{Ok(())}'))
