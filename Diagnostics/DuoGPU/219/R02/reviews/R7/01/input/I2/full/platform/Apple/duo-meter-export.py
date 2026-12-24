#!/usr/bin/env python3
"""Copy only a completed I1 export from an authorized Duo, or check local files.
Never launches, installs or deletes. Failed and cancelled samples stay labelled.
"""
import argparse
import csv
import hashlib
import json
import math
from pathlib import Path
import re
import statistics
import runpy
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
BUNDLE = 'org.skyarc.flightlab'
FILES = ('meter.csv','device.json','checks.json')
FIELDS = ('run mode test n loops valid gpu_median_ms gpu_p95_ms hits errors thermal0 '
          'thermal1 peak_bytes cancelled drift').split()
COMMON = 'schema run mode status cancelled build library_sha256'.split()
STANDARD = {'anyCoherent','closestCoherent','narrowCoherent'}


def require(ok,reason):
    if not ok:
        raise ValueError(reason)


def copy_one(device,run,name,dest):
    require(name in FILES and re.fullmatch('[a-zA-Z0-9-]{1,48}',run),'Unsafe export path')
    target = dest/name
    require(not target.exists() and not target.is_symlink(), 'Destination already exists')
    subprocess.run(['xcrun','devicectl','device','copy','from','--device',device,
                    '--domain-type','appDataContainer','--domain-identifier',BUNDLE,
                    '--source',f'Documents/SkyTrials/{run}/{name}',
                    '--destination',str(target),'--timeout','90'],check=True)
    require(target.is_file() and not target.is_symlink(), 'Missing file '+name)


def passed_samples(checks,seen):
    # I1 plan.rs v1. Boundary jobs are checks, not timed workloads.
    base=262144
    full=checks['mode']=='full'
    plan={('empty',0),('nop1',1),('nop',base),('alu',base),('writes',base)}
    plan.update((name,base) for name in STANDARD)
    for n in ((65536,base,4194304) if full else (base,)):
        plan.update((label,n) for label in ('contiguous','scattered','texlin','texrand'))
    if full:
        plan.update((k,base) for k in ('anySpread','closestSpread','narrowSpread',
                    'checkTraceCoherent','checkTraceSpread','repeatWrites'))
    require(plan==seen,'Incomplete meter workload plan')
    times={k:[] for k in plan}
    roles={k:[] for k in plan}
    for sample in checks['samples']:
        require(not sample.get('cancelled') and sample['errors']==0,'Bad passing sample')
        key=(sample['block'],sample['block_n'])
        role=sample['role']
        require(key in plan and role in ('reference_warmup','warmup','before','after','sample','check'),
                'Unknown sample block or role')
        if role in ('before','after','reference_warmup'):
            require((sample['test'],sample['n'])==('writes',base),'Bad reference probe')
        else:
            require((sample['test'],sample['n'])==key,'Mixed workload block')
        if role!='reference_warmup':
            roles[key].append((role,sample['ordinal']))
        if sample['valid']:
            key=(sample['block'],sample['block_n'])
            require(sample['role']=='sample' and (sample['test'],sample['n'])==key
                    and sample['gpu_ms']>=0 and math.isfinite(sample['gpu_ms']),'Invalid sample')
            if sample['test'] in STANDARD:
                require(sample['hits']==131072, 'Reference sample hit mismatch')
            times[key].append(sample['gpu_ms'])
    for row in checks['tests']:
        label=row['test']
        ms=sorted(times[label,row['n']])
        count=16 if label=='repeatWrites' else 8 if full else 4
        if label.startswith('checkTrace'):
            count=0
            require(row['checks']==2, 'Missing non-timed trace checks')
        sequence=[('warmup',0)]+[('before',i) for i in range(3)]
        sequence+=([('sample',i) for i in range(count)] if count else [('check',0),('check',1)])
        sequence+=[('after',i) for i in range(3)]
        require(roles[label,row['n']]==sequence,'Wrong boundary or sample count/order')
        require(len(ms)==row['valid'] and (len(ms)==count or (label=='empty' and len(ms)<count)),
                'Unexpected sample count')
        if ms:
            require(math.isclose(statistics.median(ms),row['gpu_median_ms']) and
                    math.isclose(ms[math.ceil(.95*len(ms))-1],row['gpu_p95_ms']),
                    'Unreproducible sample summary')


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
        if c['status']=='passed':
            a=c['fixture_audit']
            full=c['mode']=='full'
            sizes=[65536,262144,4194304] if full else [262144]
            words=max(sizes)+sum(sizes)
            require(a['schema']==a['source_count']==1 and a['source_words']==max(sizes)
                    and a['readers']==4*len(sizes)+1 and sorted(a['texture_words'])==sizes
                    and a['planned_input_bytes']==words*16 and a['input_words_checked']==words
                    and a['alu_outputs']==(9 if full else 5) and a['alu_words_checked']==262144
                    and a['sealed_at']==submitted==c['completed'] and a['errors']==0
                    and a['first_error'] is None and type(a['max_abs']) in (int,float)
                    and math.isfinite(a['max_abs']) and 0<=a['max_abs']<=1e-5
                    and all(s['oracle_checked'] is True and s['max_abs']==a['max_abs']
                            for s in all_samples if s['test']=='alu'),'Incomplete deferred fixture audit')
    return modern


def check_drift_v3(device,checks):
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
    modern=check_extensions(checks,all_samples)
    seal=checks['recovery_seal']
    lab=device['app_libraries']
    observed=bool(re.fullmatch('[0-9a-f]{16}',lab['content']))
    require(seal['seal']==[checks['seal_before'],checks['seal_after']] and
            seal['content']==lab['content'] and seal['seal_version']==lab['seal_version']==2
            and (observed or lab['content']=='')
            and checks['content_bound'] is (observed and (not modern or checks['submitted']>0))
            and (not checks['submitted'] or not checks['recovery_requested'] or checks['content_bound'] is True),
            'Inconsistent content handoff')
    if int(checks.get('build','0'))>=221 or 'libs' in lab:
        # Standalone meter uses the unchanged v1 field order when content is empty.
        nora=runpy.run_path(str(ROOT/'duo-nora.py'))
        bound=dict(lab)
        if not observed:
            require(bound.pop('content')=='','Malformed unbound content')
            bound.pop('seal_version')
        require(bound['requested']==bound['actual']=='A' and bound['partial']==''
                and bound['seal']==nora['generation'](bound),'Unverified meter generation')
        require(seal['thermal']==[device['thermal0'],device['thermal1']]
                and all(seal[k]==checks[k] for k in ('submitted','completed','retired','metadata_stable'))
                and seal['live']==checks['resources']['live'],'Inconsistent retirement snapshot')
    return (checks['submitted']>0 and device['rt'] is True and checks['backgrounded'] is False and checks['missing_callback'] is None
            and checks['metal_error'] is None and checks['metadata_stable'] is True)


def validate(dest,run=None,build=None,mode=None):
    dest=Path(dest)
    device,checks=(json.loads((dest/f).read_text()) for f in FILES[1:])
    require(all(device[k]==checks[k] for k in COMMON) and device['schema']==1,
            'Mixed meter runs or schema')
    require(re.fullmatch('[a-zA-Z0-9-]{1,48}',checks['run']) and run in (None,checks['run'])
            and checks['build'].isdigit() and int(checks['build'])>=219
            and build in (None,int(checks['build'])) and mode in (None,checks['mode'])
            and re.fullmatch('[a-f0-9]{64}',checks['library_sha256']), 'Wrong meter identity')
    status=checks['status']
    require(status in ('passed','failed','cancelled') and checks['mode'] in ('quick','full','cancel','fail')
            and checks['cancelled'] is (status=='cancelled') and isinstance(checks['drift'],bool),
            'Invalid meter outcome')
    require(isinstance(checks['samples'],list) and isinstance(checks['tests'],list)
            and isinstance(checks['reason'],str) and checks['errors']>=0 and checks['valid']>=0,
            'Missing meter evidence')
    require(device['model']=='iPhone19,4' and device['os'] and device['gpu']
            and all(math.isfinite(device[k]) and device[k]>=0
                    for k in ('compile_ms','warmup_ms','peak_bytes'))
            and all(device[k] in range(4) for k in ('thermal0','thermal1')), 'Invalid device readings')
    with (dest/'meter.csv').open(newline='') as file:
        reader=csv.DictReader(file,strict=True)
        header=reader.fieldnames
        require(header and len(set(header))==len(header) and set(FIELDS)<=set(header),'Bad meter header')
        rows=list(reader)
    require(len(rows)==len(checks['tests']), 'Meter row count mismatch')
    seen=set()
    valid=0
    for row,test in zip(rows,checks['tests']):
        require(None not in row and None not in row.values(), 'Malformed meter row')
        for k in header:
            v=checks[k] if k in ('run','mode','cancelled') else test[k]
            if k.endswith('_ms') and v is not None:
                require(math.isfinite(v) and v>=0 and abs(float(row[k])-v)<=1e-8, 'Bad timing '+k)
            else:
                text='' if v is None else str(v).lower() if type(v) is bool else str(v)
                require(row[k]==text, 'Meter mismatch '+k)
        key=(test['test'],test['n'])
        require(key not in seen and test['test'] and test['loops']>=1 and
                all(test[k]>=0 for k in ('n','valid','errors','hits','peak_bytes')), 'Bad workload')
        seen.add(key)
        valid+=test['valid']
        med,p95=test['gpu_median_ms'],test['gpu_p95_ms']
        require((test['valid']==0 and med is None and p95 is None) or
                (test['valid']>0 and 0<=med<=p95), 'Invalid duration summary')
        if status=='passed':
            require(test['errors']==0, 'Passing row contains an error')
            if test['test'] in STANDARD:
                require(test['n']==262144 and test['hits']==131072 and test['valid']>0,
                        'Bad reference hit count')
    require(valid==checks['valid'], 'Valid sample total mismatch')
    if status=='passed':
        require(checks['mode'] in ('quick','full') and checks['errors']==0 and not checks['injected']
                and checks['samples'] and device['rt'] is True and valid>0
                and STANDARD<={label for label,_ in seen}, 'Incomplete passing meter')
        passed_samples(checks,seen)
    if status=='failed':
        require(checks['errors']>0, 'Failed run has no recorded error')
    complete=(checks['completed']==checks['submitted'] and checks['submitted']>0
              and checks['resources']['live']==0)
    if int(checks['build'])>=220:
        require(isinstance(checks['drift_incomplete'],bool) and isinstance(checks['drift_reasons'],list),
                'Missing drift evidence')
        complete=(complete and checks['retired'] is True and checks['recovery_safe'] is True
                  and checks['seal_before']==checks['seal_after']==device['app_libraries']['seal']
                  and bool(re.fullmatch('[a-f0-9]{16}',checks['seal_before'])))
        if status=='passed':
            require(not checks['drift_incomplete'],'Incomplete passing drift block')
    if 'drift_version' in checks or int(checks['build'])>=221:
        safe=check_drift_v3(device,checks)
        complete=complete and safe
    expected=complete and (status=='passed' or
              (checks['mode']=='cancel' and status=='cancelled' and checks['reason']=='auto-cancel') or
              (checks['mode']=='fail' and status=='failed' and checks['injected'] is True
               and checks['errors']==1 and checks['reason'].startswith('injected')))
    return dict(run=checks['run'],build=checks['build'],mode=checks['mode'],status=status,
                expected=expected,dvfs_guard=checks.get('dvfs_guard'),settle_count=len(checks.get('settle_samples',[])),
                drift_incomplete=checks.get('drift_incomplete'),
                drift_reasons=checks.get('drift_reasons'),valid=valid,errors=checks['errors'],drift=checks['drift'],
                submitted=checks['submitted'],completed=checks['completed'],reason=checks['reason'],
                pre_submit=checks.get('pre_submit'),retirement_unknown=checks.get('retirement_unknown'),
                content_bound=checks.get('content_bound'),lean_host=checks.get('lean_host',False),
                receipt_grace_commands=checks.get('receipt_grace_commands'),
                recovery_eligible=bool(expected and checks.get('recovery_requested') and checks.get('content_bound')),
                sha256={k:hashlib.sha256((dest/k).read_bytes()).hexdigest() for k in FILES})


def main():
    parser=argparse.ArgumentParser(description=__doc__,allow_abbrev=False)
    parser.add_argument('--run')
    parser.add_argument('--build',type=int)
    parser.add_argument('--mode',choices=('quick','full','cancel','fail'))
    how=parser.add_mutually_exclusive_group(required=True)
    how.add_argument('--offline',type=Path)
    how.add_argument('--output',type=Path)
    opts=parser.parse_args()
    if opts.offline:
        result=validate(opts.offline,opts.run,opts.build,opts.mode)
    else:
        if not re.fullmatch('[A-Za-z0-9-]{1,48}',opts.run or ''):
            parser.error('Supply the exact meter --run label')
        helpers=runpy.run_path(str(ROOT/'duo-nora.py'))['device_helpers']()
        device,udid=helpers['duo']()
        build=int(helpers['device_build'](device) or 0)
        require(build>=219 and opts.build in (None,build), 'Wrong installed Build')
        dest=opts.output.resolve()/opts.run
        dest.mkdir(parents=True,exist_ok=False)
        print(dest,flush=True)
        for name in FILES:  # checks.json last; I1 reserves the directory once
            copy_one(device,opts.run,name,dest)
        require(helpers['duo']()==(device,udid) and int(helpers['device_build'](device))==build,
                'Device or Build changed')
        result=validate(dest,opts.run,build,opts.mode)
    print(json.dumps(result,indent=2,ensure_ascii=False))
    if not result['expected']:
        sys.exit('Export retained. Unexpected meter outcome.')


if __name__=='__main__':
    try:
        main()
    except (OSError,KeyError,ValueError,TypeError,RuntimeError,csv.Error,subprocess.SubprocessError) as exc:
        sys.exit('Invalid meter export: '+str(exc))
