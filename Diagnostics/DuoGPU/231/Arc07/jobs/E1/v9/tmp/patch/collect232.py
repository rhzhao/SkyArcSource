"""Offline-only contract for the controller's collect.py. Nothing here contacts a device.
Only inspect closed, externally pinned archives. No permission to launch, install or time.
There is no certified real 232 package here. The supplied bundle is a synthetic test.
"""
import hashlib
import math
from pathlib import Path
import re
import shutil
import stat
import csv

VALIDATOR_SHA='c5192ff0a387569a406ba26932d2c44ac8cd0d98c583c7b49634b3f590dbb834'
TEST_BUNDLE_SHA='a85259afedc1f53db81e8a8c975a1ba44b0200476adaf5c907ac32bf134e15e4'
CLOCK_SHA='d8aa958f4cd01376b2f6167e3123a1941eef08a5927b8ae62a43ad50d81e34a0'
UNIFORM_SHA='a9cf302fbee3da1b0ae1d5c1734d0b3dac73963f78da8f5f6692e4beed35ab09'


class Excluded232(ValueError):
    """A failed receipt with structured diagnostics for mandatory stop handling."""
    def __init__(self,result):
        self.result=result
        super().__init__('Excluded 232 run '+', '.join(result['exclude']))

FROZEN_A = {
    'daylight': '390d1659a8f578c7ccb524aaf35a5ff3ec726028457f7ba1777967c6130d124d',
    'clear_dusk': 'ddbc937ce4bf473ee8b5971ea0df4bdcb5b11adc4db4e1cc13719227d1892877',
    'hardware': '20a0a8c643175b3644bca7d691c5c75bcd8a0a041e8ea80da849f91fe2e7f6d9',
    'nocturnal': '89ba634a6c14d253b61ef9b0f741c11b5828fc7e208fcf968ce16961d1956896',
    'night': '231dfbd80d4627b0b204a730088411a581a7ce90c60ddecf2734d841c0dd6ce6',
}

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
    return file.is_file() and not file.is_symlink() and file.stat().st_nlink==1


def sibling(name,sha):
    path=Path(__file__).resolve().with_name(name)
    require(regular(path),'Missing or linked v9 module')
    raw=path.read_bytes()
    require(digest(raw)==sha,'Changed v9 module '+name)
    module={'__file__':str(path),'__name__':'_arc07_offline_v9'}
    exec(compile(raw,str(path),'exec'),module)
    return module


CLOCK=sibling('chronology232.py',CLOCK_SHA)
UNIFORM=sibling('uniforms232.py',UNIFORM_SHA)


def capture(label, kind, arm, period, candidate='FN'):
    """Return the only permitted argument vectors. Does not launch or time anything."""
    require(candidate=='FN','Unreviewed v7 arm')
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
    require(digest(code)==sha==VALIDATOR_SHA and candidate=='FN','Changed or unapproved v7 validator')
    # Execute exactly the verified bytes, without re-opening the path.
    namespace={'__file__':str(path.resolve()),'__name__':'_arc07_offline232'}
    exec(compile(code,str(path),'exec'),namespace)
    require(namespace['CANDIDATE232']==candidate,'Wrong validator arm')
    return namespace


def package232(bundle, candidate):
    require(candidate=='FN' and type(bundle['build']) is int and bundle['build']==232 and
            bundle['version']=='0.10.39' and type(bundle['arms']) is dict and set(bundle['arms'])=={candidate}
            and set(bundle['libs'])==set(FROZEN_F),'Uncertified Build 232 bundle')
    test=bundle.get('synthetic') is True
    expected_libraries={'F',candidate} if test else {'A','F',candidate}
    for key,f in FROZEN_F.items():
        pins=bundle['libs'][key]
        require(set(pins)==expected_libraries and pins['F']==f and CLOCK['is_sha'](pins[candidate]) and
                (pins[candidate]!=f)==(key in ('daylight','clear_dusk')), 'Unapproved library '+key)
        if not test:
            require(pins['A']==FROZEN_A[key] and pins[candidate]!=digest(('TEST-ONLY-'+key).encode()),
                    'Changed A library or synthetic candidate '+key)
    return CLOCK['seal'](bundle)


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


def exact_record(record,result,inputs):
    # Canonical JSON distinguishes false, 0 and 0.0, recursively. Parsing also
    # rejects duplicate keys and non-finite tokens in the frozen v7 strict parser.
    require(type(record) is dict and set(record)==set(result)|{'hashes'},'Unexpected receipt keys')
    require(record['hashes']==inputs,'Incomplete, stale or damaged receipt')
    require(CLOCK['canonical'](record)==CLOCK['canonical'](dict(result,hashes=inputs)),
            'Receipt value or type changed')


def profile(bundle,package_sha,approved_bundle_sha256,expected_pin):
    fixture=bundle.get('synthetic',False)
    require(type(fixture) is bool and package_sha==approved_bundle_sha256,'Unpinned or changed bundle')
    require((package_sha==TEST_BUNDLE_SHA) is fixture and
            (expected_pin=='0'*64) is fixture,'Synthetic identity mismatch')
    if not fixture:
        require('synthetic' not in bundle,'Synthetic field in production manifest')
    return fixture


def controller_schema(spec,before,after,ended,fixture):
    extra={'synthetic'} if fixture else set()
    fields={'at','build','bundle','connection','matched','pin','version'}
    require(all(set(x)==fields|extra and type(x['build']) is int for x in (before,after))
            and set(ended)=={'at','epoch'}|extra and
            set(spec)=={'at','args','arm','build','kind','label','period'}|extra|({'source'} if fixture else set()),
            'Unexpected controller keys or types')
    if fixture:
        require(type(spec['source']) is str and spec['source'] and '-TEST-' in spec['label'],
                'Synthetic source or run label missing')
    else:
        require('-TEST-' not in spec['label'],'Test label on production data')


def app_schema(app,fixture):
    require(type(app) is dict and {'lab','schema','startup_ms','process_peak_bytes','end_footprint_bytes'}<=set(app)
            and type(app['lab']) is dict and type(app['lab'].get('libs')) is dict
            and all(type(item) is dict for item in app['lab']['libs'].values()),'Missing app fields')
    lab=app['lab']
    require(('synthetic' in app) is fixture and type(app['schema']) is int and
            type(app['startup_ms']) in (int,float) and
            all(type(app[k]) is int for k in ('process_peak_bytes','end_footprint_bytes')) and
            set(lab)==set('actual content libs partial post requested resources rt schema seal seal_version table'.split())
            and type(lab['schema']) is int and type(lab['seal_version']) is int and
            all(set(item)=={'id','origin','sha256','loaded','note','error'} and type(item['id']) is int
                for item in lab['libs'].values()),'Unexpected app keys or types')


def check(folder, *, bundle, validator, validator_sha256, expected_pin, debits=None, candidate='FN',
          approved_bundle_sha256=None, ledger_sha256=None, receipt=False):
    """Verify one completed run. A structurally valid recording grants no timing permission."""
    folder=Path(folder)
    require(folder.is_dir() and not folder.is_symlink(), 'Bad run folder')
    package_sha=package232(bundle,candidate)
    fixture=profile(bundle,package_sha,approved_bundle_sha256,expected_pin)
    n=pinned(validator,validator_sha256,candidate)
    load=lambda p:n['strict232'](p.read_text())
    required={'before.json','after.json','ended.json','spec.json','launch.log','data'}
    contents={p.name for p in folder.iterdir()}
    has_record='record.json' in contents
    require((not receipt or has_record) and contents==required|({'record.json'} if has_record else set())
            and all(regular(folder/k) for k in contents-{'data'}), 'Missing or unexpected run entries')
    ended=load(folder/'ended.json')
    require(type(ended) is dict and {'at','epoch'}<=set(ended),'Missing end marker')
    require(type(ended['epoch']) in (float,int) and math.isfinite(ended['epoch']) and
            ended['epoch']>0 and isinstance(ended['at'],str) and ended['at'], 'Missing end marker')
    spec=load(folder/'spec.json')
    require(type(spec) is dict and {'at','args','arm','build','kind','label','period'}<=set(spec),
            'Missing controller specification')
    label,kind,arm,period=(spec[k] for k in ('label','kind','arm','period'))
    require(type(spec['build']) is int and spec['build']==232 and spec['args']==capture(label,kind,arm,period,candidate),'Wrong spec or argv')
    before,after=[load(folder/p) for p in ('before.json','after.json')]
    require(type(before) is dict and type(after) is dict,'Missing controller readback')
    controller_schema(spec,before,after,ended,fixture)
    require(all(x['build']==232 and x['matched'] is True and x['bundle']=='org.skyarc.flightlab'
                and x['version']==bundle['version'] for x in (before,after))
            and before['pin']==after['pin']==expected_pin and type(expected_pin) is str
            and re.fullmatch('[a-f0-9]{64}',expected_pin)
            and before['connection']==after['connection']=='wired','Changed device or build')
    wall=CLOCK['bounds'](before,spec,ended,after)
    wall['debit']=CLOCK['debit'](folder,wall,debits,ledger_sha256)
    # Compare the full external end value, not only the rounded microsecond.
    trusted_end=debits[wall['debit']['ordinal']-1]['ended']
    require(CLOCK['canonical'](trusted_end)==CLOCK['canonical']({k:ended[k] for k in ('at','epoch')}),
            'Changed launch end value')
    lib=('daylight','clear_dusk')[period]
    sig=bundle['libs'][lib][arm]
    # Integrity precedes all interpretation of heat or drawable loss.
    data=folder/'data'
    require(data.is_dir() and not data.is_symlink(),'Linked or missing data')
    # Retain the pinned parser's size and tree limits before reading data.
    names={'nora.csv','flight.csv','route218.csv','nora219.json'}
    if kind=='nora-photos':
        names.add('capture232.jsonl')
        names.update(path for *_,files in n['expected232'](period) for path in files)
    def frozen_inputs():
        top={name.split('/')[0] for name in names}
        require(data.is_dir() and not data.is_symlink() and {p.name for p in data.iterdir()}==top,
                'Unexpected 232 file or directory')
        if 'Motion' in top:
            motion=data/'Motion'
            require(motion.is_dir() and not motion.is_symlink() and
                    {'Motion/'+p.name for p in motion.iterdir()}=={name for name in names if '/' in name},
                    'Missing, linked or unexpected Motion entries')
        for name in names:
            path=data/name
            require(regular(path) and 0<path.stat().st_size<=(128 if name=='capture232.jsonl' else 32)*1024**2,
                    'Missing or invalid 232 file '+name)
        return hashes(folder)
    inputs=frozen_inputs()
    require(CLOCK['seal'](inputs)==wall['debit']['snapshot_sha256'],
            'Original transcript or external export snapshot changed')
    record=load(folder/'record.json') if has_record else None
    if has_record:
        require(type(record) is dict and record.get('hashes')==inputs,
                'Incomplete, stale or damaged receipt')

    def finish(result):
        # A failed run may never bypass an existing receipt or use a file
        # that changed between initial seal verification and interpretation.
        require({p.name for p in folder.iterdir()}==contents and frozen_inputs()==inputs,
                'Export changed during verification')
        if has_record:
            require(regular(folder/'record.json'),'Changed receipt file')
            exact_record(record,result,inputs)
            exact_record(load(folder/'record.json'),result,inputs)

    app=load(folder/'data/nora219.json')
    app_schema(app,fixture)
    require(type(fixture) is bool and all(x.get('synthetic',False) is fixture
            for x in (before,after,app,spec,ended)), 'Mixed test and real receipts')
    lines=(folder/'launch.log').read_text().splitlines()
    require(any(x.startswith('SYNTHETIC OFFLINE FIXTURE.') for x in lines) is fixture,
            'Mixed test and real launch logs')
    marker='Duo232 manifest run='+label+' sha256='+digest((folder/'data/nora219.json').read_bytes())
    stamps=[line for line in lines if line.startswith('Duo232')]
    if kind=='nora-photos':
        require(stamps==[marker] and lines.index(marker)<next((j for j,x in enumerate(lines) if x.startswith('Duo done ')),-1),
                'Unbound or stale launch manifest')
    else:
        require(not stamps,'Photo evidence during timing')
    lab=app['lab']
    require({'hardware',lib}<=set(lab['libs']),'Missing period or hardware library')
    require(lab['libs']['hardware']['loaded'] is True and lab['libs'][lib]['loaded'] is True,
            'Required hardware or period library inactive')
    for key,item in lab['libs'].items():
        if key=='apple':
            continue
        if item['loaded']:
            require(key in bundle['libs'] and item['origin']==arm and item['sha256']==bundle['libs'][key][arm]
                    and not item['note'] and not item['error'], 'Wrong companion library '+key)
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
        result=dict(exclude=[str(drop)],chronology=chronology,critical=max(heat)>=3,
                               heat=heat,skipped_drawables=chronology['drawables']['all']['skips'],
                               identity_verified=False,grant_timing=False,assessment='indeterminate',
                               install_permitted=False,source_authenticated=False,
                               device_repeat_authenticated=False,contract='E1-v9-offline',
                               original_snapshot_matched=True,synthetic=fixture,run=label,
                               diagnostic_only=True,complete_capture_verified=False,
                               clock_module=CLOCK_SHA,uniform_module=UNIFORM_SHA)
        finish(result)
        raise Excluded232(result) from drop
    selected={r['serial'] for r in v.get('capture232',{}).get('frames',[])}
    rows,chronology=telemetry(selected)
    formal=chronology['drawables']['formal']
    exclusions=list(v.get('exclude',[]))
    lead=chronology['drawables']['lead']
    # Maximum observed over 21 old photo archives. New outliers stop review.
    if lead['skips']>4 or lead['undisplayed']>4:
        exclusions.append('abnormal warm-up retries or missing displays')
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
    result.update(contract='E1-v9-offline',clock_module=CLOCK_SHA,uniform_module=UNIFORM_SHA,
                  manifest_in_launch=kind=='nora-photos',device_repeat_authenticated=False,
                  source_authenticated=False,install_permitted=False)
    if kind=='nora-photos':
        result['uniforms_v9']=UNIFORM['packet'](folder,n,period,rows)
    result['original_snapshot_matched']=True
    finish(result)
    if exclusions:
        raise Excluded232(result)
    return result


def extra(folder, **options):
    """Recheck a sealed receipt, using the same frozen parser in a fresh namespace."""
    return check(folder,receipt=True,**options)
