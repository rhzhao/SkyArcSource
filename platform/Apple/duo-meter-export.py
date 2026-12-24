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
    expected=complete and (status=='passed' or
              (checks['mode']=='cancel' and status=='cancelled' and checks['reason']=='auto-cancel') or
              (checks['mode']=='fail' and status=='failed' and checks['injected'] is True
               and checks['errors']==1 and checks['reason'].startswith('injected')))
    return dict(run=checks['run'],build=checks['build'],mode=checks['mode'],status=status,
                expected=expected,drift_incomplete=checks.get('drift_incomplete'),
                drift_reasons=checks.get('drift_reasons'),valid=valid,errors=checks['errors'],drift=checks['drift'],
                submitted=checks['submitted'],completed=checks['completed'],reason=checks['reason'],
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
