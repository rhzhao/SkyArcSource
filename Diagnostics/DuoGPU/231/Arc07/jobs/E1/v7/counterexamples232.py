"""Independent mutations of cloned synthetic packets. Includes the original v6 temporal and FA cases."""
import csv, hashlib, json, runpy, struct, sys
from pathlib import Path
from datetime import datetime,timedelta
from decimal import Decimal
from reproduce_v6 import HERE,OLD,SRC,read,store,change,sha,appseal,clone,relabel,inject
from sample232 import anchor,opts,put
import collect232 as c
import compare232 as compare

def f32(x):
    return struct.unpack('<I',struct.pack('<f',x))[0]

def modify_csv(path,keys,func):
    with path.open() as f:
        source=csv.DictReader(f,strict=True)
        header=source.fieldnames
        rows=list(source)
    for j,r in enumerate(rows,1):
        if keys is None or j in keys:func(r)
    with path.open('w') as f:
        writer=csv.DictWriter(f,fieldnames=header,lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)

def active(root,ids):
    log=root/'launch.log'
    rows=log.read_text().splitlines()
    log.write_text(''.join((line.split(' active=')[0]+f' active={ids}' if line.startswith('S07Tiles') else line)+'\n' for line in rows))

def stage(root,case,validator,which=0):
    data=root/'data'
    file=data/'capture232.jsonl'
    rows=[json.loads(s) for s in file.read_text().splitlines()] if file.exists() else []
    selected={x['binding']['serial'] for x in rows}
    if case in ('mirror','base','vehicle','fine','swap','drawables','heat','stale','sky','district','leaf'):
        inject(root,case)
        return
    if case in ('FA1','FA2','FA3','FA4','body','direction','sun','light','seat','mirror-mix','feature',
                'counts20','size20c','mirror-facade','mirror-base','mirror-psos','tile-range','fixed-tiles',
                'active-single','pose-bit','base-main-gap','base-mirror-gap','day-tile-missing','day-zero-faked','day-nonzero-deleted','fine-outside'):
        for r in rows:
            b=r['binding']
            if case=='FA1': b['draws_mirror']=[]
            if case=='base-main-gap': b['draws_main'].pop(0)
            if case=='base-mirror-gap': b['draws_mirror'].pop(0)
            if case=='day-tile-missing' and r['index']==499:b['fine'].pop()
            if case=='FA2': b['draws_main']=[d for d in b['draws_main'] if d[0]]
            if case=='FA4': b.update(active=[0],fine=[],vehicles=[])
            if case=='mirror-facade':b['draws_mirror']=[d for d in b['draws_mirror'] if not d[0]]
            if case=='mirror-base':b['draws_mirror']=[d for d in b['draws_mirror'] if d[0]]
            if case=='mirror-psos':
                row=next(d for d in b['draws_mirror'] if d[0])
                row[1]='facade_vs + '+('facade_clip_fs' if row[1].endswith(' facade_fs') else 'facade_fs')
            if case=='tile-range':b.update(active=[100,2304],fine=[100])
            if case=='active-single': b.update(active=[0],fine=[0])
            if case=='fixed-tiles':b.update(active=[1,2,3],fine=[1])
            if case=='fine-outside':b['fine']=[0]
            if case=='pose-bit' and b['vehicles']:b['vehicles'][0][0]^=1
            if case=='day-zero-faked' and r['index']==272:b['vehicles']=rows[0]['binding']['vehicles']
            if case=='day-nonzero-deleted' and r['index']==271:b['vehicles']=[]
            for key in ('main','mirror'):
                view=b[key];u=view['globals']
                if case in ('FA3','body'):u[32:48]=[0]*16
                if case in ('FA3','light'):u[48:64]=[0]*16
                if case=='direction':u[116:119]=[0]*3
                if case in ('FA3','sun'):u[88:91]=[0,f32(-1),0]
                if case in ('FA3','seat'):u[146]=f32(99)
                if case in ('FA3','feature'):u[183]=f32(1)
                if case in ('FA3','mirror-mix'):u[179]=0
                if case in ('FA3','counts20'):
                    u[180]=f32(1)
                    view['sizes20']=[16,59522528,16]
                if case=='size20c':view['sizes20'][2]=16
                if case=='FA3':u[64:80]=[0]*16;u[188:192]=[0]*4
        if case in ('FA4','tile-range','active-single','fixed-tiles'):
            active(root,rows[0]['binding']['active'])
        file.write_text(''.join(json.dumps(r,separators=(',',':'))+'\n' for r in rows))
    elif case=='upload-change':
        modify_csv(data/'nora.csv',{410},lambda r:r.update(uploads='999',charged_bytes='123456'))
        modify_csv(data/'route218.csv',{410},lambda r:r.update(uploads='999',charged='123456'))
    elif case in ('FA5','undisplayed-formal'):
        keys=selected if case=='FA5' else {100}
        modify_csv(data/'flight.csv',keys,lambda r:r.update(present_s='0.00000000'))
        modify_csv(data/'nora.csv',keys,lambda r:r.update(displayed='0'))
    elif case in ('FA6','pin'):
        for marker in ('before.json','after.json'):
            change(root/marker,lambda r:r.update(pin='a'*64))
        if case=='FA6':change(root/'ended.json',lambda r:r.update(epoch=300-100*which))
    elif case in ('FA7','skip-formal'):
        if which or case=='skip-formal':
            modify_csv(data/'flight.csv',{325} if case=='FA7' else {102},lambda x:x.update(skips='99'))
    elif case=='FA8':
        app=read(data/'nora219.json')
        lab=app['lab']
        hw=lab['libs']['hardware']
        log=root/'launch.log'
        log.write_text(log.read_text().replace(' hardware='+hw['origin']+':'+hw['sha256']+' ',' hardware=-:- '))
        hw.update(loaded=False,sha256='',origin='-',note='',error='')
        lab['seal']=runpy.run_path(str(validator))['generation'](lab)
        for r in rows:r['seal']=lab['seal']
        file.write_text(''.join(json.dumps(r,separators=(',',':'))+'\n' for r in rows))
        store(data/'nora219.json',app)
    elif case in ('hot-stable','end-hot','warm-change','battery-loss','unknown-supply'):
        if case=='hot-stable':
            modify_csv(data/'flight.csv',None,lambda r:r.update(thermal='2'))
            change(data/'nora219.json',lambda r:r.update(end_thermal=2))
        if case=='end-hot':change(data/'nora219.json',lambda r:r.update(end_thermal=3))
        if case=='warm-change':modify_csv(data/'flight.csv',{131},lambda r:r.update(thermal='0'))
        if case=='battery-loss':modify_csv(data/'nora.csv',{166},lambda r:r.update(battery_state='1'))
        if case=='unknown-supply':change(data/'nora219.json',lambda r:r.update(end_battery_state=0))
    elif case=='naive':change(root/'before.json',lambda r:r.update(at=r['at'][:-6]))
    elif case=='epoch':change(root/'ended.json',lambda r:r.update(epoch=r['epoch']-1))
    elif case=='after-before':change(root/'after.json',lambda r:r.update(at=read(root/'before.json')['at']))
    elif case=='early-launch':change(root/'spec.json',lambda r:r.update(at='2020-01-01T00:00:00+00:00'))
    elif case=='short-window':
        s=datetime.fromisoformat(read(root/'spec.json')['at'])+timedelta(seconds=3)
        change(root/'ended.json',lambda r:r.update(at=s.isoformat(),epoch=s.timestamp()))
    elif case in ('no-anchor','double-anchor','late-anchor','timing-anchor'):
        log=root/'launch.log'
        lines=log.read_text().splitlines()
        old=next((x for x in lines if x.startswith('Duo232 manifest ')),'Duo232 manifest run=unrequested')
        if case in ('no-anchor','late-anchor'):lines.remove(old)
        if case!='no-anchor':lines.append(old)
        log.write_text('\n'.join(lines)+'\n')
    else:raise ValueError('unrecognized case '+case)
    appseal(root)

def legacy():
    assert sha(OLD/'handoff.sha256')=='c8018d8163632193f1216cd3f446a85698c7b543e962334c657778a42e1571bb'
    v=SRC/'duo-nora.py'
    options=dict(bundle=read(SRC/'SYNTHETIC-ONLY-BUNDLE.json'),validator=v,validator_sha256=sha(v))
    C=runpy.run_path(str(OLD/'collect232.py'))
    D=runpy.run_path(str(OLD/'compare232.py'))
    path=HERE/'repro-neon'
    path.mkdir()
    output=[]
    tests=[('FA'+str(k),'dusk') for k in range(1,9)]+[('FA1','day'),('FA3','single'),('FA5','single')]
    for case,kind in tests:
        source={'dusk':['TEST-DUSK','TEST-DUSK-FN'],'day':['TEST-DAY','TEST-DAY-FN','TEST-DAY-F2'],
                'single':['TEST-DAY']}[kind]
        roots=[]
        for j,name in enumerate(source):
            root=clone(SRC/name,path/f'{case}-{kind}-{j}')
            stage(root,case,v,j)
            result=C['check'](root,**options)
            store(root/'record.json',dict(**result,hashes=C['hashes'](root)))
            assert C['extra'](root,**options)==result
            roots.append(root)
        verdict=D['compare'](roots,**options)['comparison'] if len(roots)>1 else 'single only'
        assert verdict in ('identical decoded RGBA only','single only')
        output.append(dict(fault=case,profile=kind,accepted=len(roots),verdict=verdict))
        print(output[-1],flush=True)
    store(path/'v6-neon.json',output)

REJECT={
    'FA1':'Missing base city draws','FA2':'Missing base city draws','FA3':'RT sizes',
    'FA4':'Wrong terrain tiles','FA5':'Undisplayed or retried captured frame',
    'FA6':'Changed device or build','FA7':'Undisplayed or retried captured frame 264','FA8':'Required library inactive hardware',
    'mirror':'Missing base city draws','base':'Missing base city draws','vehicle':'Off CPU vehicle schedule',
    'fine':'Wrong terrain tiles','sky':'Wrong sun','district':'Wrong light','leaf':'Wrong light',
    'body':'Wrong body','direction':'Wrong body','sun':'Wrong sun','light':'Wrong light',
    'seat':'Wrong model','mirror-mix':'Wrong model','feature':'Wrong model',
    'counts20':'RT sizes','size20c':'RT sizes','mirror-facade':'Off mirror facade schedule',
    'mirror-base':'Missing base city draws','mirror-psos':'Off mirror facade schedule',
    'tile-range':'Wrong terrain tiles','fixed-tiles':'Off settled terrain schedule',
    'active-single':'Wrong terrain tiles','pose-bit':'Off CPU vehicle schedule',
    'day-tile-missing':'Off settled terrain schedule 499','upload-change':'Off settled upload schedule',
    'base-main-gap':'Off base schedule 150 mirror=False','base-mirror-gap':'Off base schedule 150 mirror=True',
    'day-zero-faked':'Off CPU vehicle schedule 272','day-nonzero-deleted':'Off CPU vehicle schedule 271',
    'fine-outside':'Wrong terrain tiles','heat':'thermal change or high heat',
    'hot-stable':'thermal change or high heat','end-hot':'thermal change or high heat',
    'warm-change':'thermal change or high heat','battery-loss':'unknown or unstable supply',
    'unknown-supply':'unknown or unstable supply','pin':'Changed device or build',
    'drawables':'Undisplayed or retried captured frame','skip-formal':'retried formal drawable',
    'undisplayed-formal':'undisplayed formal frame','swap':'Unbound or stale launch manifest',
    'naive':'Missing timezone-aware','epoch':'End timestamp and epoch disagree',
    'after-before':'Invalid before, launch','early-launch':'Invalid before, launch','stale':'Invalid before, launch',
    'short-window':'Device interval exceeds controller','no-anchor':'Unbound or stale launch manifest',
    'double-anchor':'Unbound or stale launch manifest','late-anchor':'Unbound or stale launch manifest',
    'timing-anchor':'Photo evidence during timing',
}

def shift_wall(root,offset):
    for key in ('before','after','ended','spec'):
        path=root/(key+'.json')
        row=read(path)
        t=datetime.fromisoformat(row['at'])+timedelta(microseconds=offset)
        row['at']=t.isoformat(timespec='microseconds')
        if key=='ended':row['epoch']=t.timestamp()
        store(path,row)

def shift_device(root,shift):
    for name,columns in [('flight.csv',('gpu_start_s','gpu_end_s','present_s')),('nora.csv',('submit_s',))]:
        def move(row):
            for k in columns:
                x=Decimal(row[k])
                if x>0:row[k]=f'{x+Decimal(shift)/100_000_000:.8f}'
        modify_csv(root/'data'/name,None,move)

def retime(root,case,controls):
    first,second,third=controls
    cold,warm,final=[read(p/'record.json')['chronology'] for p in controls]
    if case in ('clone-F','shifted-clone'):
        for k in ('flight.csv','nora.csv'):
            (root/'data'/k).write_bytes((first/'data'/k).read_bytes())
        change(root/'data/nora219.json',lambda d:d.update(process_peak_bytes=read(first/'data/nora219.json')['process_peak_bytes']))
        if case=='shifted-clone':
            shift_device(root,final['device']['first_tick']-cold['device']['first_tick'])
    elif case in ('cooldown','overlap-wall'):
        margin=179_999_999 if case=='cooldown' else -1_000_000
        shift_wall(root,warm['controller']['ended_us']+margin-final['controller']['launch_us'])
    elif case=='overlap-device':
        shift_device(root,warm['device']['last_tick']-250_000_000-final['device']['first_tick'])
    elif case=='device-drift':shift_device(root,1234*100_000_000)
    else:raise ValueError('bad alteration '+case)
    appseal(root)
    anchor(root)

def negatives(out):
    assert out.parent.samefile(HERE/'samples')
    target=out/'negative/v7'
    target.mkdir()
    settings=opts(out)
    summary=[]
    def fails(test,case,expected,kind,packet):
        try:test()
        except ValueError as e:
            details=getattr(e,'result',{})
            item=dict(case=case,source=kind,path=str(packet.relative_to(out)),reason=str(e),expected=expected,
                      passed=expected in str(e))
            if details:
                assert not details['grant_timing'] and not details['identity_verified']
                item.update(excluded=details['exclude'],critical=details['critical'],heat=details['heat'],
                            drawables=details['chronology']['drawables'])
        else:item=dict(case=case,source=kind,reason='UNEXPECTED ACCEPTANCE',expected=expected,passed=False)
        print('OK' if item['passed'] else 'FAILED',case,kind,item['reason'],flush=True)
        summary.append(item)
        with (target/'results.jsonl').open('a') as f:f.write(json.dumps(item)+'\n')
    for case,expected in REJECT.items():
        sources=['TEST-DUSK']
        if case in ('day-zero-faked','day-nonzero-deleted','day-tile-missing','swap','drawables','heat','stale'):sources=['TEST-DAY']
        if case in ('FA1','FA3','FA5'):sources+=['TEST-DAY']
        if case=='FA7':sources=['TEST-DUSK-FN','TEST-DAY-FN']
        if case=='timing-anchor':sources=['TEST-TIMING-OFF']
        if case=='hot-stable':sources+=['TEST-TIMING-OFF']
        for source in sources:
            root=clone(out/source,target/(case+'-'+source))
            stage(root,case,settings['validator'],1)
            if case not in ('swap','no-anchor','double-anchor','late-anchor','timing-anchor') and source!='TEST-TIMING-OFF':
                anchor(root)
            fails(lambda:c.check(root,**settings),case,expected,source,root)
    day=[out/k for k in ['TEST-DAY','TEST-DAY-FN','TEST-DAY-F2']]
    assert len({sha(p/'data/flight.csv') for p in day})==len({sha(p/'data/nora.csv') for p in day})==3
    for case,expected in [('clone-F','Reused submit sha256'),('shifted-clone','Reused submit relative_sha256'),
                          ('overlap-wall','Controller windows overlap'),('cooldown','Cooldown shorter'),
                          ('overlap-device','Device intervals overlap'),('device-drift','Inconsistent device and controller'),
                          ('backwards','Controller windows overlap')]:
        if case=='backwards':
            group=day[::-1];root=group[0]
        else:
            root=clone(day[2],target/case)
            retime(root,case,day)
            result=c.check(root,**settings)
            store(root/'record.json',dict(**result,hashes=c.hashes(root)))
            group=day[:2]+[root]
        fails(lambda:compare.compare(group,**settings),case,expected,'ordered group',root)
    # Exercise independent time-stream keys separately from ordering checks.
    for key in ('submit','gpu_start','gpu_end'):
        for field in ('sha256','relative_sha256'):
            runs=[read(p/'record.json') for p in day]
            runs[2]['chronology']['device'][key][field]=runs[0]['chronology']['device'][key][field]
            item=target/f'{key}-{field}.json'
            store(item,[r['chronology'] for r in runs])
            fails(lambda:c.CLOCK['ordered'](runs),key+'-'+field,'Reused '+key+' '+field,'unit',item)
    result=dict(tests=len(summary),passed=sum(r['passed'] for r in summary),failed=[x for x in summary if not x['passed']])
    store(target/'summary.json',result)
    print('v7',result,flush=True)
    assert not result['failed']

if __name__=='__main__':
    name=sys.argv[1]
    assert name.isalnum()
    negatives(HERE/'samples'/name)
