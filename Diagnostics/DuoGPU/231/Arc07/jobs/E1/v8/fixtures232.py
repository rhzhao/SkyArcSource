"""Test data only. Read small, frozen samples and write to a fresh v8 subdirectory.
No capture, device commands, application launch, shader/Rust generation or builds.
"""
import csv
from datetime import datetime,timedelta
import json
from pathlib import Path
import zlib

import sources232 as src
import collect232 as collect
import uniforms232 as u

CLOCK=collect.CLOCK
N=collect.pinned(src.S/'duo-nora.py',src.V7_APP,'FN')
BUNDLE=json.loads(src.read(src.S/'SYNTHETIC-ONLY-BUNDLE.json',
                          '25b43bee0ce9056a34ba0724dc7dcdc78c6a773834e9cbb1e07ae1e1cc912156'))
BASE_OPTIONS=dict(bundle=BUNDLE,validator=src.S/'duo-nora.py',validator_sha256=src.V7_APP,expected_pin='0'*64)

def options(ledger):
    return dict(BASE_OPTIONS,approved_bundle_sha256=collect.TEST_BUNDLE_SHA,
                debits=ledger,ledger_sha256=CLOCK['seal'](ledger))

def need_local(path):
    path=Path(path)
    src.need(path.resolve()==path.absolute() and src.HERE in path.resolve().parents,'Test writes must stay in v8')

def write(path,value):
    need_local(path)
    path.write_text(json.dumps(value,sort_keys=True,indent=2,allow_nan=False)+'\n')

def get(path):
    return N['strict232'](path.read_text())

def entries(path):
    return [N['strict232'](line) for line in path.read_text().splitlines()]

def write_entries(path,items):
    need_local(path)
    path.write_text(''.join(json.dumps(item,separators=(',',':'))+'\n' for item in items))

def table(path,rows):
    need_local(path)
    with path.open('w',newline='') as out:
        csvout=csv.DictWriter(out,rows[0],lineterminator='\n')
        csvout.writeheader()
        csvout.writerows(rows)

def reseal(folder):
    """Recompute only synthetic inner checks, never an external production seal."""
    need_local(folder)
    root=folder/'data'
    app=get(root/'nora219.json')
    src.need(app.get('synthetic') is True and '-TEST-' in app['run'],'Fixture only')
    files=sorted(p for p in root.iterdir() if p.name!='nora219.json')
    app['files_crc32']={p.name:f'{zlib.crc32(p.read_bytes()):08x}' for p in files}
    if app['mode']=='nora-photos':
        app['files_sha256']={p.name:src.sha(p.read_bytes()) for p in files}
    write(root/'nora219.json',app)
    if app['mode']=='nora-photos':
        log=folder/'launch.log'
        lines=[x for x in log.read_text().splitlines() if not x.startswith('Duo232 manifest')]
        src.need(lines[0].startswith('SYNTHETIC OFFLINE FIXTURE.'),'Original files forbidden')
        stop=next(i for i,line in enumerate(lines) if line.startswith('Duo done '))
        lines.insert(stop,'Duo232 manifest run='+app['run']+' sha256='+src.sha((root/'nora219.json').read_bytes()))
        log.write_text('\n'.join(lines)+'\n')

def packet(parent,arm,gp):
    # Both sources are Build 230 archives. Labels, the fake FN library, end
    # marker and all 232 diagnostics are synthetic. There is no 232 device run.
    folder=parent/('TEST-DUSK-'+arm)
    need_local(folder)
    folder.mkdir()
    data=folder/'data'
    data.mkdir()
    template=src.S/'TEST-DUSK-FN'
    original=src.O/'runs'/('r6-dusk-F' if arm=='F' else 'r6-dusk-FC')
    receipt=src.receipt(original)
    src.need(receipt['build']==230 and receipt['period']==1 and receipt['arm']==('F' if arm=='F' else 'FC'),
             'Wrong source build, arm or period')
    get_raw=lambda path:src.original(original,path)
    get_template=lambda path:src.original(template,path)
    label='ArcF232-'+arm+'-'+folder.name
    stamps={k:json.loads(get_raw(k+'.json'))['at'] for k in ('before','spec','after')}
    for k in ('before','after'):
        readback=json.loads(get_template(k+'.json'))
        readback.update(at=stamps[k])
        write(folder/(k+'.json'),readback)
    end=datetime.fromisoformat(stamps['after'])-timedelta(milliseconds=100)
    write(folder/'ended.json',dict(at=end.isoformat(timespec='milliseconds'),epoch=end.timestamp(),synthetic=True))
    write(folder/'spec.json',dict(arm=arm,build=232,label=label,period=1,kind='nora-photos',
        args=collect.capture(label,'nora-photos',arm,1),synthetic=True,source=str(original),at=stamps['spec']))
    app=json.loads(get_raw('data/nora219.json'))
    source_label=app['run']
    app.update(build='232',run=label,capture232='fixed',synthetic=True)
    lab=app['lab']
    lab['actual']=lab['requested']=arm
    old_hashes={}
    for k,item in lab['libs'].items():
        if k!='apple' and item['loaded']:
            old_hashes[k]=item['sha256']
            item.update(origin=arm,sha256=BUNDLE['libs'][k][arm])
    lab['seal']=N['generation'](lab)
    write(data/'nora219.json',app)
    for filename in ('flight.csv','nora.csv'):
        (data/filename).write_bytes(get_raw('data/'+filename))
    route=src.csv_rows(get_raw('data/route218.csv'))
    for row in route:
        row.update(arm=arm,requested=arm,actual=arm,library_origin=arm,
                   library_sha256=BUNDLE['libs']['clear_dusk'][arm])
    table(data/'route218.csv',route)
    logs=[get_template('launch.log').decode().splitlines()[0]]
    for line in get_raw('launch.log').decode().splitlines():
        if line.startswith(('S07Tiles','Duo done ','App terminated')):continue
        if line.startswith('Duo219'):
            line=line.replace('='+receipt['arm'],'='+arm)
            for k,h in old_hashes.items():line=line.replace(h,BUNDLE['libs'][k][arm])
        logs.append(line.replace(source_label,label))
    logs.extend(x for x in get_template('launch.log').decode().splitlines() if x.startswith(('S07Tiles','Duo done ')))
    (folder/'launch.log').write_text('\n'.join(logs)+'\n')
    captures=[]
    for line in get_template('data/capture232.jsonl').splitlines():
        item=json.loads(line)
        i=item['index']
        item.update(arm=arm,run=label,seal=lab['seal'])
        # Real nonzero GP221 values improve the synthetic control only. They are
        # never used as an expected 232 runtime simulation state.
        for view in ('main','mirror'):
            v=item['binding'][view]
            v.update(origin=arm,sha=BUNDLE['libs']['clear_dusk'][arm])
            for k in u.SLOTS:v['globals'][k]=gp[i][view]['globals'][k]
        for filename in item['files']:(data/filename).write_bytes(get_template('data/'+filename))
        captures.append(item)
    write_entries(data/'capture232.jsonl',captures)
    reseal(folder)
    return folder

def nocapture(parent):
    folder=parent/'TEST-TIMING-OFF'
    need_local(folder)
    folder.mkdir()
    (folder/'data').mkdir()
    old=src.S/folder.name
    for name in src.receipt(old)['hashes']:
        need_local(folder/name)
        (folder/name).write_bytes(src.original(old,name))
    src.need(get(folder/'spec.json')['synthetic'] is True,'Timing fixture only')
    return folder

def debit(folder,number):
    need_local(folder)
    spec=get(folder/'spec.json')
    end=get(folder/'ended.json')
    src.need(spec['synthetic'] and end['synthetic'],'Only synthetic test ledgers can be generated')
    return dict(ordinal=number,name=folder.name,spec=src.sha((folder/'spec.json').read_bytes()),
                at=spec['at'],ended={k:end[k] for k in ('at','epoch')},outcome='exported',
                snapshot_sha256=CLOCK['seal'](collect.hashes(folder)))

def record(folder,ledger):
    need_local(folder)
    result=collect.check(folder,**options(ledger))
    src.need(result['synthetic'] and result['assessment']=='indeterminate' and
             not any(result[k] for k in ('grant_timing','identity_verified','install_permitted')),
             'No timing or installation permission')
    write(folder/'record.json',dict(result,hashes=collect.hashes(folder)))
    return result
