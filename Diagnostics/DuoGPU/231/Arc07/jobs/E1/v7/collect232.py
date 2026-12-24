"""Offline-only contract for the controller's collect.py. Nothing here contacts a device.
Call check after the original authorization, certified(232), export and two readbacks.
Then store returned fields plus hashes. Recheck with receipt=True before comparison.
"""
import hashlib
import json
import math
from pathlib import Path
import re
import shutil
import stat
import csv
import runpy

CLOCK=runpy.run_path(str(Path(__file__).resolve().with_name('chronology232.py')))

class Excluded232(ValueError):
    """A failed receipt with structured diagnostics for mandatory stop handling."""
    def __init__(self,result):
        self.result=result
        super().__init__('Excluded 232 run '+', '.join(result['exclude']))

FROZEN_F = {
    'hardware': '761ddc9430bfc54c686267ec08c2d3546d291ebd7c34c0a34a989a57ceabca78',
    'daylight': 'd9148967f64ce605b3cbac2dcfeda91934b2ad2a6ac4b8209141c321d0a47378',
    'clear_dusk': '01fbce1ec3ab591e1ca28dbb06c6e46411f6638687c8a4c2bae5d0ae5bff2fdc',
    'nocturnal': 'c0a675eabd0afd2493ab098552b57ca7dda7328387a92529e30f953131075ebb',
    'night': '968d560064f89653526574a6e6bf98d425830bbf649b28a72f9b94d797d1aca4',
}


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def regular(file):
    return file.is_file() and not file.is_symlink()


def capture(label, kind, arm, period, candidate='FN'):
    """Return the only permitted argument vectors. Does not launch or time anything."""
    require(isinstance(candidate,str) and re.fullmatch(r'F[A-Z][A-Z0-9]?',candidate)
            and candidate not in ('FS','FW','FC'), 'Invalid candidate')
    require(arm in ('F',candidate) and isinstance(label,str) and len(label)<=48
            and re.fullmatch(r'ArcF232-'+arm+r'-[A-Za-z0-9-]+',label) and kind in ('nora','nora-photos')
            and type(period) is int and period in (0,1) and (kind=='nora-photos' or period==0),
            'Out of scope')
    args=['--quality','1','--duo',kind,'--run',label,'--only-period',str(period),'--experiment219',arm]
    if kind=='nora-photos':
        args+=['--settle-photos225','--capture232',('two60','fixed')[period]]
    return args


def capacity(folder, device_available_bytes, period=0):
    """One photo run at a time. A storage estimate is never a measured phone reading."""
    require(type(period) is int and period in (0,1), 'Unsupported period')
    images=(125,5)[period]
    raw=2853*2007*4*images
    # Conservative allowance for PNG expansion, per-row logs and working room.
    required=raw+raw//10+1024**3
    free=shutil.disk_usage(folder).free
    require(type(device_available_bytes) is int and device_available_bytes>=required,'Missing or low phone free space')
    require(free>=required,'Low archive free space')
    return dict(device_available_bytes=device_available_bytes, archive_available_bytes=free,
                png_file_count=images, raw_bytes_including_overlap=raw, suggested_reserve_bytes=required)


def pinned(validator, sha, candidate):
    path=Path(validator)
    require(regular(path) and path.name=='duo-nora.py', 'Frozen validator required')
    code=path.read_bytes()
    require(digest(code)==sha,'Changed validator')
    # Execute exactly the verified bytes, without re-opening the path.
    namespace={'__file__':str(path.resolve()),'__name__':'_arc07_offline232'}
    exec(compile(code,str(path),'exec'),namespace)
    require(namespace['CANDIDATE232']==candidate,'Wrong validator arm')
    return namespace


def package232(bundle, candidate):
    require(bundle['build']==232 and bundle['version']=='0.10.39' and set(bundle['arms'])=={candidate}
            and set(bundle['libs'])==set(FROZEN_F),'Uncertified Build 232 bundle')
    for key,f in FROZEN_F.items():
        pins=bundle['libs'][key]
        require(pins['F']==f and re.fullmatch(r'[a-f0-9]{64}',pins[candidate]) and
                (pins[candidate]!=f)==(key in ('daylight','clear_dusk')), 'Unapproved library '+key)
    return digest(json.dumps(bundle,sort_keys=True,separators=(',',':'),allow_nan=False).encode())


def hashes(folder):
    """Full receipt inputs, including every Motion entry. Validate layout first."""
    folder=Path(folder)
    out={}
    for item in sorted(folder.rglob('*')):
        if item==folder/'record.json':
            continue
        mode=item.lstat().st_mode
        if stat.S_ISDIR(mode):
            continue
        require(stat.S_ISREG(mode) and item.stat().st_nlink==1,'Unexpected link or special file')
        out[item.relative_to(folder).as_posix()]=digest(item.read_bytes())
    return out


def check(folder, *, bundle, validator, validator_sha256, expected_pin, debits=None, candidate='FN', receipt=False):
    """Verify one completed run. A structurally valid recording grants no timing permission."""
    folder=Path(folder)
    require(folder.is_dir() and not folder.is_symlink(), 'Bad run folder')
    package_sha=package232(bundle,candidate)
    n=pinned(validator,validator_sha256,candidate)
    load=lambda p:n['strict232'](p.read_text())
    required={'before.json','after.json','ended.json','spec.json','launch.log','data'}
    contents={p.name for p in folder.iterdir()}
    has_record='record.json' in contents
    require((not receipt or has_record) and contents==required|({'record.json'} if has_record else set())
            and all(regular(folder/k) for k in contents-{'data'}), 'Missing or unexpected run entries')
    ended=load(folder/'ended.json')
    require(type(ended['epoch']) in (float,int) and math.isfinite(ended['epoch']) and
            ended['epoch']>0 and isinstance(ended['at'],str) and ended['at'], 'Missing end marker')
    spec=load(folder/'spec.json')
    label,kind,arm,period=(spec[k] for k in ('label','kind','arm','period'))
    require(spec['build']==232 and spec['args']==capture(label,kind,arm,period,candidate),'Wrong spec or argv')
    before,after=[load(folder/p) for p in ('before.json','after.json')]
    require(all(x['build']==232 and x['matched'] is True and x['bundle']=='org.skyarc.flightlab'
                and x['version']==bundle['version'] for x in (before,after))
            and before['pin']==after['pin']==expected_pin and type(expected_pin) is str
            and re.fullmatch('[a-f0-9]{64}',expected_pin)
            and before['connection']==after['connection']=='wired','Changed device or build')
    wall=CLOCK['bounds'](before,spec,ended,after)
    fixture=bundle.get('synthetic',False)
    if fixture is not True or debits is not None:
        wall['debit']=CLOCK['debit'](folder,wall,debits)
    lib=('daylight','clear_dusk')[period]
    sig=bundle['libs'][lib][arm]
    def telemetry(selected):
        with (folder/'data/flight.csv').open() as first,(folder/'data/nora.csv').open() as second:
            rows=[dict(f,**nora) for f,nora in zip(csv.DictReader(first,strict=True),csv.DictReader(second,strict=True))]
        require(len(rows)==load(folder/'data/nora219.json')['rows'],'Truncated timing evidence')
        return rows,CLOCK['telemetry'](rows,selected,wall)
    try:
        v=n['validate'](folder,run=label,mode=kind,build=232,arm=arm,period=period,
                        quality=1,resources='b7223c8befd5f07a',library_sha256=sig)
    except n['CapturedDrop232'] as drop:
        rows,chronology=telemetry({s for i,s,*_ in n['expected232'](period)})
        heat=sorted({int(x['thermal']) for x in rows}|{load(folder/'data/nora219.json')['end_thermal']})
        raise Excluded232(dict(exclude=[str(drop)],chronology=chronology,critical=max(heat)>=3,
                               heat=heat,skipped_drawables=chronology['drawables']['all']['skips'],
                               identity_verified=False,grant_timing=False,assessment='indeterminate')) from drop
    app=load(folder/'data/nora219.json')
    require(type(fixture) is bool and all(x.get('synthetic',False) is fixture
            for x in (before,after,app,spec,ended)), 'Mixed test and real receipts')
    lines=(folder/'launch.log').read_text().splitlines()
    require(any(x.startswith('SYNTHETIC OFFLINE FIXTURE.') for x in lines) is fixture,
            'Mixed test and real launch logs')
    marker='Duo232 manifest run='+label+' sha256='+digest((folder/'data/nora219.json').read_bytes())
    stamps=[line for line in lines if line.startswith('Duo232')]
    if kind=='nora-photos':
        require(stamps==[marker] and lines.index(marker)<next(j for j,x in enumerate(lines) if x.startswith('Duo done ')),
                'Unbound or stale launch manifest')
    else:
        require(not stamps,'Photo evidence during timing')
    lab=app['lab']
    require(lab['libs']['hardware']['loaded'] is True and lab['libs'][lib]['loaded'] is True,
            'Required hardware or period library inactive')
    for key,item in lab['libs'].items():
        if key=='apple':
            continue
        if item['loaded']:
            require(item['origin']==arm and item['sha256']==bundle['libs'][key][arm]
                    and not item['note'] and not item['error'], 'Wrong companion library '+key)
    selected={r['serial'] for r in v.get('capture232',{}).get('frames',[])}
    _,chronology=telemetry(selected)
    formal=chronology['drawables']['formal']
    exclusions=list(v.get('exclude',[]))
    if v['missing_callbacks']:exclusions.append('missing callback')
    if formal['undisplayed']:exclusions.append('undisplayed formal frame')
    if formal['skips']:exclusions.append('retried formal drawable')
    if len(v['thermal'])!=1 or max(v['thermal'])>=2:
        exclusions.append('thermal change or high heat')
    if len(v['battery'])!=1 or 0 in v['battery']:
        exclusions.append('unknown or unstable supply')
    result=dict(build=232,arm=arm,sha=sig,period=period,rows=v['rows'],heat=v['thermal'],
                battery=v['battery'],mode=kind,connection=before['connection'],
                validator_sha256=validator_sha256,bundle_sha256=package_sha,
                grant_timing=False,exclude=sorted(set(exclusions)),assessment='indeterminate',
                chronology=chronology,critical=max(v['thermal'])>=3,
                skipped_drawables=chronology['drawables']['all']['skips'],
                identity_verified=False,synthetic=fixture,run=label,os=v['os'],pin=before['pin'])
    if kind=='nora-photos':
        result['capture232']=v['capture232']
    if exclusions:
        raise Excluded232(result)
    if has_record:
        record=load(folder/'record.json')
        require(record.get('hashes')==hashes(folder),'Incomplete, stale or damaged receipt')
        require(all(record.get(k)==value for k,value in result.items()),'Receipt summary changed')
    return result


def extra(folder, **options):
    """Recheck a sealed receipt, using the same frozen parser in a fresh namespace."""
    return check(folder,receipt=True,**options)
