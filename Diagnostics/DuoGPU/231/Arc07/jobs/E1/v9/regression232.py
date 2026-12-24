"""CPU-only v9 regression. Read frozen synthetic fixtures only. No launch or real measurements."""
from copy import deepcopy
from datetime import datetime,timedelta
from pathlib import Path
import csv, hashlib, json, runpy, shutil, sys, zlib

HERE=Path(__file__).resolve().parent
V8=HERE.parent/'v8'
V7=HERE.parent/'v7'
SOURCE=V8/'samples'
S=V7/'samples/v7'
DUSK=('TEST-DUSK-F','TEST-DUSK-FN','TEST-TIMING-OFF')
DAY=('TEST-DAY','TEST-DAY-FN','TEST-DAY-F2')
ROOTS={V8:'b63816be34209b85245ce4a66977aa79e499f832cb4900835804c0ca0545f21b',
       V7:'0ff7db081170d2c5fc169447995eb0c20ea05a5cfb5d300c1957b99ff2ae8065'}
def need(ok,why):
    if not ok:raise AssertionError(why)
def sha(path):
    need(path.is_file() and not path.is_symlink() and path.stat().st_nlink==1,'Unexpected source '+str(path))
    return hashlib.sha256(path.read_bytes()).hexdigest()
def pinned(root):
    listing=root/'handoff.sha256'
    need(sha(listing)==ROOTS[root],'Prior handoff changed')
    items=[x.split('  ',1) for x in listing.read_text().splitlines()]
    pins={k:d for d,k in items}
    need(len(items)==len(pins),'Ambiguous pin')
    return pins
P7,P8=pinned(V7),pinned(V8)
def source(path):
    base,pins=(V7,P7) if V7 in path.parents else (V8,P8)
    need(path.resolve()==path and sha(path)==pins[path.relative_to(base).as_posix()],'Stale source '+str(path))
    return path
for name in ('chronology232.py','collect232.py','compare232.py','uniforms232.py','route230.json'):
    source(V8/name)
source(S/'duo-nora.py')
source(S/'SYNTHETIC-ONLY-BUNDLE.json')
source(SOURCE/'synthetic-ledger.json')
for name in DUSK:
    for path in (SOURCE/name).rglob('*'):
        if not path.is_dir():source(path)
        else:need(not path.is_symlink(),'Linked test directory')
for name in DAY:source(S/name/'record.json')
c=runpy.run_path(str(HERE/'collect232.py'))
v8=runpy.run_path(str(V8/'collect232.py'))
cmp9=runpy.run_path(str(HERE/'compare232.py'))
cmp8=runpy.run_path(str(V8/'compare232.py'))
C,U=c['CLOCK'],c['UNIFORM']
N=c['pinned'](S/'duo-nora.py',c['VALIDATOR_SHA'],'FN')
def read(path):return N['strict232'](path.read_text())
def lines(path):return [N['strict232'](x) for x in path.read_text().splitlines()]
def local(path):
    need(path.resolve()==path and ROOT in path.parents,'Output escapes test root')
    return path
def write(path,value):
    local(path).write_text(json.dumps(value,sort_keys=True,indent=2,allow_nan=False)+'\n')
def write_lines(path,items):
    local(path).write_text(''.join(json.dumps(v,separators=(',',':'),allow_nan=False)+'\n' for v in items))
def csvrows(path):
    with path.open() as s:return list(csv.DictReader(s,strict=True))
def rows(folder):
    left,right=[csvrows(folder/'data'/k) for k in ('flight.csv','nora.csv')]
    need(len(left)==len(right)>0 and all((a['id'],a['t'])==(b['id'],b['t']) for a,b in zip(left,right)),
         'Unpaired telemetry')
    return [dict(a,**b) for a,b in zip(left,right)]
def write_table(path,items):
    with local(path).open('w',newline='') as s:
        w=csv.DictWriter(s,items[0],lineterminator='\n')
        w.writeheader();w.writerows(items)
def patch_json(path,**kwargs):
    doc=read(path);doc.update(kwargs);write(path,doc)
LEDGER=read(SOURCE/'synthetic-ledger.json')
def options(entries):
    return dict(bundle=read(S/'SYNTHETIC-ONLY-BUNDLE.json'),approved_bundle_sha256=c['TEST_BUNDLE_SHA'],
                validator=S/'duo-nora.py',validator_sha256=c['VALIDATOR_SHA'],expected_pin='0'*64,
                debits=entries,ledger_sha256=C['seal'](entries))
def wall(folder):
    return C['bounds'](*(read(folder/(k+'.json')) for k in ('before','spec','ended','after')))
def duplicate(tag,which=0,receipt=False,src=None):
    source_folder=src or SOURCE/DUSK[which]
    target=local(ROOT/tag/source_folder.name)
    need(source_folder.name in DUSK and read(source_folder/'spec.json')['synthetic'] is True,'Fixture only')
    shutil.copytree(source_folder,target,ignore=None if receipt else shutil.ignore_patterns('record.json'))
    return target
def inner(folder,launch=True):
    data=folder/'data';path=data/'nora219.json';app=read(path)
    need(app.get('synthetic') is True and '-TEST-' in app['run'],'Only synthetic rows')
    for key in app['files_crc32']:
        raw=(data/key).read_bytes()
        app['files_crc32'][key]=f'{zlib.crc32(raw):08x}'
        if 'files_sha256' in app:app['files_sha256'][key]=hashlib.sha256(raw).hexdigest()
    write(path,app)
    if launch and app['mode']=='nora-photos':
        log=folder/'launch.log';a=log.read_text().splitlines()
        need(a[0].startswith('SYNTHETIC OFFLINE FIXTURE.'),'Only synthetic launch logs')
        marker='Duo232 manifest run='+app['run']+' sha256='+sha(path)
        local(log).write_text('\n'.join(marker if x.startswith('Duo232 manifest') else x for x in a)+'\n')
def test_ledger(folder,base=None):
    """An independent synthetic test case. Never modify any stored input or actual controller ledger."""
    entries=deepcopy(LEDGER if base is None else base)
    need(ROOT in folder.parents and read(folder/'spec.json')['synthetic'] is True,'Only local test copies')
    item=next(i for i in entries if i['name']==folder.name)
    item.update(spec=sha(folder/'spec.json'),snapshot_sha256=C['seal'](c['hashes'](folder)))
    return entries
def blocked(record):
    need(record.get('synthetic') is True and record['assessment']=='indeterminate' and
         all(record[k] is False for k in ('grant_timing','install_permitted','identity_verified',
             'device_repeat_authenticated','source_authenticated')),'Unexpected permission')
def store_receipt(folder,result):
    write(folder/'record.json',dict(result,hashes=c['hashes'](folder)))
def good(folder,entries,mod=c):
    result=mod['check'](folder,**options(entries))
    blocked(result)
    store_receipt(folder,result)
    need(result==mod['extra'](folder,**options(entries)),'Inconsistent recheck')
    return result
tests={}
def put(name,**values):
    need(name not in tests,'Repeated test '+name)
    tests[name]=values
def rejects(name,action,contains=None):
    try:action()
    except ValueError as exc:
        need(not hasattr(exc,'result'),name+' mislabeled as exclusion')
        need(contains is None or contains in str(exc),name+' wrong error '+str(exc))
        item=dict(result='rejected',reason=str(exc),error_type=type(exc).__name__)
        if hasattr(exc,'reported_starts'):
            need(not exc.remaining_verified and not exc.grant_timing,'Ledger granted')
            item.update(reported_starts=exc.reported_starts,remaining_verified=False)
        put(name,**item)
        return
    raise AssertionError(name+' accepted')
def exclusion(name,action,mod,kind):
    try:action()
    except mod['Excluded232'] as exc:
        r=exc.result
        need(kind in ' '.join(r['exclude']) and not r['grant_timing'],'Wrong exclusion '+name)
        if mod is c:blocked(r);need(r['original_snapshot_matched'] is True,'Unchecked exclusion')
        put(name,result='excluded',reason=r['exclude'],heat=r['heat'],critical=r['critical'],
            grant_timing=r['grant_timing'],snapshot_check=r.get('original_snapshot_matched'))
        return r
    raise AssertionError(name+' not excluded')
def baseline():
    folders=[duplicate('',j) for j in range(3)]
    results=[good(f,LEDGER) for f in folders]
    need([r['rows'] for r in results]==[690,690,958] and 'capture232' not in results[-1],'Wrong timing test')
    pair=cmp9['compare'](folders[:2],**options(LEDGER))
    blocked(pair)
    need(not pair['repeat_F_checked'] and len(pair['pairs'][0]['frames'])==5 and
         not pair['fan_trend_calibrated'],'Wrong dusk compare')
    write(ROOT/'synthetic-ledger.json',LEDGER)
    write(ROOT/'pair.json',pair)
    put('baseline',result='synthetic-only',rows=[r['rows'] for r in results],
        comparisons=pair['separation']['pairwise'],fan_warnings=pair['fan_warnings'],grant_timing=False)
    return folders
def exclusion_cases(base):
    stale='Original transcript or external export snapshot changed'
    for tag,index,key,value,receipt,kind in [
        ('CE-V8-1A',99,'thermal','3',True,'thermal change'),
        ('CE-V8-1B',210,'skips','1',False,'captured frame 150')]:
        folder=duplicate(tag,receipt=receipt)
        flight=folder/'data/flight.csv'
        table=csvrows(flight);table[index][key]=value;write_table(flight,table)
        inner(folder,launch=receipt)
        if receipt:patch_json(folder/'record.json',forged_approval=True)
        method='extra' if receipt else 'check'
        need(C['seal'](c['hashes'](folder))!=LEDGER[0]['snapshot_sha256'],'Unchanged test')
        exclusion(tag+'-v8',lambda:v8[method](folder,**options(LEDGER)),v8,kind)
        rejects(tag+'-v9',lambda:c[method](folder,**options(LEDGER)),stale)
        own=test_ledger(folder)
        if receipt:
            rejects(tag+'-stale-record',lambda:c['extra'](folder,**options(own)),'stale or damaged receipt')
            tagged=duplicate(tag+'-key',receipt=True,src=folder)
            patch_json(tagged/'record.json',hashes=c['hashes'](tagged))
            rejects(tag+'-extra-key',lambda:c['extra'](tagged,**options(own)),'Unexpected receipt keys')
        else:
            rejects(tag+'-stale-launch',lambda:c['check'](folder,**options(own)),'Unbound or stale launch manifest')
        fresh=duplicate(tag+'-diagnostic',src=folder)
        inner(fresh)
        own=test_ledger(fresh)
        write(fresh.parent/'synthetic-ledger.json',own)
        r=exclusion(tag+'-consistent',lambda:c['check'](fresh,**options(own)),c,kind)
        store_receipt(fresh,r)
        rechecked=exclusion(tag+'-rechecked',lambda:c['extra'](fresh,**options(own)),c,kind)
        need(r==rechecked and (r['critical'] is receipt),'Unexpected heat classification')
        wrong=duplicate(tag+'-wrong-record',receipt=True,src=fresh)
        patch_json(wrong/'record.json',forged_approval=True)
        rejects(tag+'-rechecked-extra-key',lambda:c['extra'](wrong,**options(own)),'Unexpected receipt keys')
        alternate=duplicate(tag+'-wrong-type',receipt=True,src=fresh)
        patch_json(alternate/'record.json',grant_timing=0)
        rejects(tag+'-wrong-type',lambda:c['extra'](alternate,**options(own)),'Receipt value or type changed')
    fake=duplicate('normal-extra',receipt=True,src=base[0])
    patch_json(fake/'record.json',forged_approval=True)
    rejects('normal-extra-key',lambda:c['extra'](fake,**options(LEDGER)),'Unexpected receipt keys')
    rejects('normal-extra-pair',lambda:cmp9['compare']([fake,base[1]],**options(LEDGER)),'Unexpected receipt keys')
    blank=duplicate('empty-receipt')
    write(blank/'record.json',{})
    rejects('empty-receipt',lambda:c['extra'](blank,**options(LEDGER)),'stale or damaged receipt')
    no_end=duplicate('missing-done')
    log=no_end/'launch.log'
    local(log).write_text('\n'.join(x for x in log.read_text().splitlines() if not x.startswith('Duo done '))+'\n')
    rejects('missing-done',lambda:c['check'](no_end,**options(test_ledger(no_end))),'Unbound or stale launch manifest')

def window_cases(base):
    end=datetime.fromisoformat(LEDGER[0]['ended']['at'])
    start=end+timedelta(seconds=185)
    finish=start+timedelta(seconds=2)
    middle=dict(ordinal=2,name='ABORT-MID',spec='a'*64,at=start.isoformat(timespec='milliseconds'),
                ended=dict(at=finish.isoformat(timespec='milliseconds'),epoch=finish.timestamp()),
                outcome='failed',snapshot_sha256=None)
    seq=[LEDGER[0],middle,dict(LEDGER[1],ordinal=3)]
    audit=lambda entries:C['audit_ledger'](entries,C['seal'](entries))
    pre='Controller preflight overlaps previous launch'
    post='Controller readback overlaps next launch'
    for tag,which,error in [('CE-V8-2A',1,pre),('CE-V8-2B',0,post)]:
        items=[duplicate(tag,j) for j in range(2)]
        altered=items[which]
        if which==1:
            patch_json(altered/'before.json',at=(end+timedelta(seconds=1)).isoformat(timespec='milliseconds'))
            patch_json(altered/'spec.json',at=(end+timedelta(seconds=2)).isoformat(timespec='milliseconds'))
        else:
            patch_json(altered/'after.json',at=(finish+timedelta(seconds=10)).isoformat(timespec='milliseconds'))
        entries=test_ledger(altered,seq)
        write(altered.parent/'synthetic-ledger.json',entries)
        summary=audit(entries)
        need(summary['spent']==3 and summary['windows'][1]['idle_before_us']==185000000,'Bad failed test')
        for f in items:good(f,entries,v8)
        v8_pair=cmp8['compare'](items,**options(entries))
        blocked(v8_pair)
        put(tag+'-v8',result='accepted-structure-only',accepted=['check','extra','compare'],
            grant_timing=False,windows=summary['windows'])
        for kind in ('check','extra'):
            rejects(tag+'-'+kind,lambda:c[kind](altered,**options(entries)),error)
        # The unmodified first receipt must have the v9 schema to reach the
        # second entry when replaying 2A. Its ledger prefix remains unchanged.
        pair=[base[0],altered] if which==1 else [altered,base[1]]
        rejects(tag+'-compare',lambda:cmp9['compare'](pair,**options(entries)),error)
    clean=[duplicate('intervening',j) for j in range(2)]
    for folder in clean:good(folder,seq)
    coupled=cmp9['compare'](clean,**options(seq))
    blocked(coupled)
    need(coupled['ledger']['spent']==3 and not coupled['ledger']['final_idle_observed'],'Lost debit')
    write(clean[0].parent/'synthetic-ledger.json',seq)
    put('intervening-counted',result='synthetic-only',ledger=coupled['ledger'])
    last,first=wall(clean[1]),wall(clean[0])
    def debit(which,w,entries):
        return C['debit'](clean[which],w,entries,C['seal'](entries))
    for outcome in ('failed','aborted','other','exported'):
        entries=[seq[0],dict(middle,outcome=outcome,snapshot_sha256='d'*64 if outcome=='exported' else None),seq[2]]
        w=audit(entries)['windows'][1]
        equal_start=dict(last,before_us=w['ended_us'])
        equal_end=dict(first,after_us=w['at_us'])
        rejects('previous-equality-'+outcome,lambda:debit(1,equal_start,entries),pre)
        rejects('following-equality-'+outcome,lambda:debit(0,equal_end,entries),post)
        debit(1,dict(last,before_us=w['ended_us']+1),entries)
        debit(0,dict(first,after_us=w['at_us']-1),entries)
        put('strict-adjacent-'+outcome,result='one-microsecond-open-boundaries',spent=3)
    shift=last['launch_us']-C['US']
    delayed=dict(last,launch_us=shift,before_us=shift-5)
    debit(1,delayed,seq)
    put('one-second-spec',result='boundary-accepted',lag_us=C['US'])
    rejects('spec-too-old',lambda:debit(1,dict(delayed,launch_us=shift-1),seq),'Stale spec')
    rejects('spec-after-debit',lambda:debit(1,dict(last,launch_us=last['launch_us']+1),seq),'Debit outside')
    for seconds in (179999999,180000000):
        probe=deepcopy(seq)
        probe[1]['at']=(end+timedelta(microseconds=seconds)).isoformat(timespec='microseconds')
        if seconds<180000000:
            rejects('short-failure-cooldown',lambda:audit(probe),'cooldown shorter')
            need(tests['short-failure-cooldown']['reported_starts']==3,'Missing failed debit')
        else:
            a=audit(probe)
            need(a['spent']==3,'Budget mismatch')
            put('exact-failure-cooldown',result='boundary-accepted',spent=a['spent'],idle_us=seconds)
    late=deepcopy(seq)
    future=datetime.fromisoformat(seq[2]['at'])-timedelta(microseconds=179999999)
    late[1]['ended']=dict(at=future.isoformat(timespec='microseconds'),epoch=future.timestamp())
    rejects('short-after-failure',lambda:audit(late),'cooldown shorter')
    unfinished=deepcopy(seq);unfinished[1]['ended']=None
    rejects('unclosed-failure',lambda:audit(unfinished),'missing end')
    rejects('unaccounted-failure',lambda:audit([seq[0],seq[2]]),'Malformed launch debit')
    rejects('changed-ledger',lambda:C['audit_ledger'](seq,C['seal'](LEDGER)),'Unpinned or changed')
    oversized=deepcopy(seq)
    for number in range(4,22):
        start=datetime.fromisoformat(oversized[-1]['ended']['at'])+timedelta(seconds=180)
        finish=start+timedelta(seconds=1)
        oversized.append(dict(middle,ordinal=number,name='failure-'+str(number),spec=f'{number:064x}',
                            at=start.isoformat(),ended=dict(at=finish.isoformat(),epoch=finish.timestamp())))
    need(audit(oversized[:20])['spent']==20,'20-step budget')
    rejects('attempt-21',lambda:audit(oversized),'Independent launch ledger required')
    need(tests['attempt-21']['reported_starts']==21,'Counter lost')
    put('attempt-20',result='fully-spent',remaining_granted=False)
    return seq

def time_cases(base):
    original=rows(base[0]);w=wall(base[0]);T=C['TICKS'];us=C['US']
    reference=C['telemetry'](original,set(),w)
    def encode(ticks):
        a,b=divmod(ticks,T)
        return f'{a}.{b:08d}'
    def shifted(amount,limited=690,pattern=None):
        changed=deepcopy(original)
        for j,row in enumerate(changed):
            for field in ('submit_s','gpu_start_s','gpu_end_s','present_s'):
                ticks=C['ticks'](row[field])
                if ticks>0:
                    extra=0 if field=='present_s' else amount*(j%2) if j<limited else 0
                    if pattern is not None and field!='present_s':extra=pattern(j,field)
                    row[field]=encode(ticks+400*T+extra)
        alt=C['telemetry'](changed,set(),{k:v+400*us for k,v in w.items()})
        return [dict(chronology=x) for x in (reference,alt)]
    def run(pair):return C['ordered'](pair)
    rejects('same-raw-clock',lambda:run([dict(chronology=reference)]*2),'Reused submit sha256')
    rejects('constant-offset',lambda:run(shifted(0)),'Reused submit relative_sha256')
    for name,value,limit in [('ten-ns',1,690),('one-us',100,690),('1.01-us',101,690),
                             ('2-us',200,690),('sparse-35',200,70),('100-us',10000,690),
                             ('above-100-us-same-duration',10001,690)]:
        pair=shifted(value,limit)
        if value<=100:
            rejects(name+'-v8',lambda:v8['CLOCK']['ordered'](pair),'Near-repeated')
        else:
            old=v8['CLOCK']['ordered'](pair)['pairwise'][0]
            need(old['within_1us']['submit']==[619 if limit==70 else 0,689],'Bad v8 control')
            put(name+'-v8',result='accepted-structure-only',metrics=old)
        reason='Reused GPU durations' if value>10000 else 'Near-repeated submit'
        rejects(name+'-v9',lambda:run(pair),reason)
        if value<=10000:
            need('689/689' in tests[name+'-v9']['reason'],'Expected full similarity')
            counts={}
            for clock in C['CLOCKS']:
                x,y=(z['chronology']['device'][clock]['intervals_ticks'] for z in pair)
                counts[clock]=sum(abs(a-b)<=10000 for a,b in zip(x,y))
            need(set(counts.values())=={689},'Expected three matching series')
            tests[name+'-v9']['independent_counts_100us']=counts
    for count in (620,621):
        # Pure interval arithmetic for the 90% boundary, independent of capture validity.
        def vectors(n):
            clock={'device':{}}
            for k in C['CLOCKS']:
                durations=[3000000]*n+[3010001]*(689-n)
                clock['device'][k]=dict(first_tick=(5000 if n==689 else 6000) if k=='gpu_end' else 0,
                                         intervals_ticks=durations)
            return clock
        sample=[vectors(689),vectors(count)]
        if count==621:
            rejects('ratio-621',lambda:C['similarities'](sample),'621/689')
        else:
            result=C['similarities'](sample)
            need(result[0]['within_100us']['submit']==[620,689],'Ratio boundary')
            put('ratio-620',result='outside-screen',metrics=result)
    # Independent per-stream jitter outside the screen can pass. This is only
    # an arithmetic boundary test. It does not represent an actual device run.
    limit_case=shifted(0,pattern=lambda j,k:(j%2)*10100+(20+(j%2)*50 if k=='gpu_end_s' else 0))
    limit_result=run(limit_case)
    put('independent-jitter-limit',result='outside-screen',metrics=limit_result['pairwise'],authenticated=False)
    different=dict(chronology=deepcopy(reference))
    different['chronology']['device']['gpu_start']['intervals_ticks'][0]+=1
    rejects('detached-time-series',lambda:run([different,shifted(1)[1]]),'Detached gpu_start')
    rejects('empty-sequence',lambda:C['telemetry']([],set(),w),'Missing frame records')
    for key in ('submit_s','gpu_start_s','gpu_end_s','present_s','skips','t','displayed','present_seen'):
        probe=deepcopy(original);probe[99][key]=''
        rejects('missing-'+key,lambda:C['telemetry'](probe,set(),w),'Missing frame timestamp')
    rejects('missing-row',lambda:C['telemetry'](original[:99]+original[100:],set(),w),'reordered frame serial')
    rejects('duplicate-row',lambda:C['telemetry'](original[:99]+original[98:],set(),w),'reordered frame serial')
    rejects('missing-stamp',lambda:C['ticks'](None),'Noncanonical')
    rejects('nonfinite-stamp',lambda:C['ticks']('NaN'),'Noncanonical')
    rejects('empty-wall',lambda:C['stamp']({}),'Missing timezone')
    rejects('unbound-timezone',lambda:C['stamp']({'at':'2026-12-20T12:00:00'}),'Missing timezone')

def adjust(item,slot,amount):
    for view in ('main','mirror'):
        bits=item['binding'][view]['globals']
        bits[slot]=U['bit'](N['floats232'](bits,192)[slot]+amount)

def fan_cases(base):
    fixtures=[duplicate('fan-warning',j) for j in range(2)]
    entries=deepcopy(LEDGER)
    for f in fixtures:
        p=f/'data/capture232.jsonl'
        items=lines(p);adjust(items[0],140,.5);write_lines(p,items);inner(f)
        entries=test_ledger(f,entries)
    write(fixtures[0].parent/'synthetic-ledger.json',entries)
    rejects('fan-changed-unpinned',lambda:c['check'](fixtures[0],**options(LEDGER)),'Original transcript')
    rejects('fan-v8-stop',lambda:v8['check'](fixtures[0],**options(entries)),'Fan outlier')
    for f in fixtures:
        r=good(f,entries)
        check=r['uniforms_v9']
        need(check['fan_warnings'] and check['fan_trend_calibrated'] is False and
            check['complete_simulation_verified'] is False and check['world_generation_authenticated'] is False,
            'Warning not retained')
    pair=cmp9['compare'](fixtures,**options(entries))
    blocked(pair)
    need(not pair['fan_trend_calibrated'] and all(row['alerts'] for row in pair['fan_warnings']),'Hidden warning')
    put('fan-v9-warning',result='warning-only',warnings=pair['fan_warnings'],grant_timing=False)
    original=lines(base[0]/'data/capture232.jsonl')
    data=rows(base[0])
    def inspect(items):
        prior=None;warnings=[]
        for item in items:
            i=item['index']
            prior=U['step'](prior,i,U['check_words'](N,i,item['binding'],data[i+60]),warnings)
        return warnings
    need(not inspect(original),'Unexpected initial warning')
    alerts={};failures={}
    for offset,item in enumerate(original):
        for slot in U['SLOTS']:
            changed=list(original);changed[offset]=deepcopy(item)
            adjust(changed[offset],slot,.5)
            key=f"{item['index']}/{slot}"
            try:warn=inspect(changed)
            except ValueError as error:
                need(slot!=140,'Uncalibrated trend still rejected')
                failures[key]=str(error)
            else:
                need(slot==140 and warn,'Unexpected acceptance '+key)
                alerts[key]=warn
    need(len(alerts)==5 and len(failures)==330,'Incomplete single-word controls')
    write(ROOT/'word-controls.json',dict(perturbation=.5,rejected=failures,warnings=alerts))
    put('335-slot-checks',result='screen-only',rejected=len(failures),warnings=len(alerts),
        open_integrated_slots=list(U['DYNAMIC']),complete_simulation_verified=False)
    changed=deepcopy(original)
    for item in changed:adjust(item,140,.5)
    need(not inspect(changed),'Uniform offset limit changed')
    put('constant-fan-offset-limit',result='outside-screen',offset=.5,authenticated=False)
    altered=deepcopy(original)
    adjust(altered[0],140,20.)
    rejects('absolute-fan-bounds',lambda:inspect(altered),'Wrong power or engine state')
    rejects('nondecreasing-fuel',lambda:U['step']((0,(4100.,82.)),1,(4100.,81.),[]),'Fuel failed')
    zeros=deepcopy(original)
    for view in ('main','mirror'):
        for slot in U['SLOTS']:zeros[0]['binding'][view]['globals'][slot]=0
    rejects('uniform-zero',lambda:inspect(zeros),'Wrong static Uniforms')
    # Preserve a counterexample to independent fuel split reconstruction.
    tanks=deepcopy(original)
    adjust(tanks[0],158,1000.)
    adjust(tanks[0],159,-1000.)
    inspect(tanks)
    put('tank-split-limit',result='outside-screen',amount=1000.,authenticated=False)

def fill_day(entry,row):
    """Make a deterministic synthetic state, with no claimed physical reference."""
    i=entry['index']
    frac=(i-150)/400.
    y,vy,speed=U['vertical_and_speed'](N['KNOTS'],i)
    pitch=.005-.008*frac;spool=.7435+.002*frac
    fuel=U['f32'](4480.-45.*frac);tank=U['f32'](fuel*.48)
    values=dict(U['STATIC'])
    values.update({104:speed,136:speed,132:y,167:vy,107:float(row['agl']),133:float(row['agl']),
                   92:pitch,96:-.42*pitch,97:-.42*pitch,105:spool,135:-.001+.003*frac,
                   140:82.4-1.4*frac,141:62.+38.*spool**.58,142:fuel/8200.,
                   143:1.+.02*frac,153:415.+475.*spool**.85,155:fuel,158:tank,
                   159:fuel-tank,165:.005-.003*frac})
    need(set(values)==set(U['SLOTS']),'Incomplete synthetic dynamic inputs')
    for view in ('main','mirror'):
        for slot,value in values.items():entry['binding'][view]['globals'][slot]=U['bit'](value)

def day_series():
    expected=list(N['expected232'](0))
    positions=[i for i,*_ in expected]
    indices=sorted(set([150,264,429,504,549]+list(range(228,288))+list(range(459,519))))
    overlap=[i for i,_,_,names in expected if len(names)==2]
    need(positions==indices and len(indices)==123 and overlap==[264,504] and
         sum(len(files) for *_,files in expected)==125,'Incorrect day schedule')
    runs=[];summary=[];states=[]
    for label,arm in zip(DAY,['F','FN','F']):
        folder=S/label
        rec=read(source(folder/'record.json'))
        need(rec['synthetic'] is True and rec['arm']==arm and rec['period']==0 and
             c['hashes'](folder)==rec['hashes'],'Unpinned day inputs')
        data=rows(folder)
        need(len(data)==690 and all(x['t']==f"{N['f32232']((j-60)/30):.5f}" for j,x in enumerate(data)),
             'Day schedule shifted')
        chronology=C['telemetry'](data,{serial for _,serial,*_ in expected},wall(folder))
        runs.append(dict(chronology=chronology))
        records=lines(folder/'data/capture232.jsonl')
        need(len(records)==123,'Incomplete frame metadata')
        app=read(folder/'data/nora219.json')
        tiles=[x for x in (folder/'launch.log').read_text().splitlines() if x.startswith('S07Tiles')]
        need(len(tiles)==123,'Incomplete tile schedule')
        counters={};track=[]
        for item,(i,serial,mark,files),tile in zip(records,expected,tiles):
            row=data[serial-1]
            need(item['index']==i and item['id']==mark and item['files']==files and
                 item['run']==rec['run'] and item['arm']==arm and item['same_city_buffers'] is True and
                 row['serial']==str(serial) and row['id']==f'{mark:02}' and
                 item['clock_bits']==N['f32bits232'](i/30.),'Wrong capture association')
            need(len({rec['hashes']['data/'+name] for name in files})==1,'Overlap PNG mismatch')
            fill_day(item,row)
            binding=N['binding232'](item['binding'],dict(arm=arm,period=0),app,i,serial,row,tile,counters)
            track.append([i,serial,mark,binding['binding_sha256']])
        states.append(track)
        out=local(ROOT/'day-metadata'/label)
        (out/'data').mkdir(parents=True)
        write_lines(out/'data/capture232.jsonl',records)
        screened=U['packet'](out,N,0,data)
        need(screened['frames']==123 and not screened['fan_warnings'],'Day packet issue')
        summary.append(dict(name=label,arm=arm,source_record_sha256=sha(folder/'record.json'),
                            synthetic_uniforms=screened,metadata_sha256=C['seal'](track),
                            rows=len(data),files=125,overlaps=overlap))
    separation=C['ordered'](runs)
    need(len(separation['pairwise'])==3 and states[0]==states[1]==states[2],'Changed day binding or clock pair')
    put('day-metadata',result='synthetic-metadata-only',sources=summary,ordered_positions=indices,
        ordered_clock_pairs=separation['pairwise'],decoded_pngs=0,full_day_compare_executed=False,
        repeat_F_checked=False,grant_timing=False)
    rejects('day-backwards',lambda:C['ordered'](list(reversed(runs))),'order reversed')
    rejects('day-repeat-first',lambda:C['ordered']([runs[0],runs[1],runs[0]]),'Reused submit')
    for case,changed,why in [
        ('missing-last',records[:-1],'Missing Uniforms frames'),
        ('missing-228', [row for row in records if row['index']!=228],'Changed Uniforms sequence'),
        ('duplicate-459', [item for row in records for item in ([row,row] if row['index']==459 else [row])],
         'Changed Uniforms sequence'),
        ('reordered',[records[1],records[0]]+records[2:],'Changed Uniforms sequence')]:
        # Each synthetic negative has a separate immutable result directory.
        target=local(ROOT/'day-metadata'/('negative-'+case))
        (target/'data').mkdir(parents=True)
        write_lines(target/'data/capture232.jsonl',changed)
        rejects('day-'+case,lambda:U['packet'](target,N,0,data),why)
        tests['day-'+case]['positions']=[row['index'] for row in changed]

def pipeline_time_cases(base):
    """Exercise paired collection after a 2 microsecond alternating perturbation."""
    target=duplicate('alternating-2us',1)
    donor=base[0]
    shift=(wall(target)['launch_us']-wall(donor)['launch_us'])*100
    for name,keys in [('flight.csv',('gpu_start_s','gpu_end_s','present_s')),('nora.csv',('submit_s',))]:
        path=target/'data'/name
        a=csvrows(donor/'data'/name);b=csvrows(path)
        need(len(a)==len(b)==690,'Mismatched synthetic frame count')
        for j,(src,dst) in enumerate(zip(a,b)):
            for key in keys:
                t=C['ticks'](src[key])
                if t>0:
                    whole,part=divmod(t+shift+(200 if j%2 else 0),C['TICKS'])
                    dst[key]=f'{whole}.{part:08d}'
                else:dst[key]=src[key]
            if name=='nora.csv':
                for key in ('displayed','present_seen'):dst[key]=src[key]
        write_table(path,b)
    inner(target)
    entries=test_ledger(target)
    write(target.parent/'synthetic-ledger.json',entries)
    prior=duplicate('alternating-2us-v8',1,src=target)
    good(prior,entries,v8)
    pair=cmp8['compare']([SOURCE/DUSK[0],prior],**options(entries))
    blocked(pair)
    old_separation=pair['separation']['pairwise'][0]
    need(all(m==[0,689] for m in old_separation['within_1us'].values()),'Malformed alternation')
    put('2us-pipeline-v8',result='accepted-structure-only',metrics=old_separation,grant_timing=False)
    good(target,entries)
    rejects('2us-pipeline-v9',lambda:cmp9['compare']([base[0],target],**options(entries)),'689/689')

def missing_cases(base):
    data=rows(base[0]);window=wall(base[0]);test=C['telemetry']
    for name,key,reason in [('submit','submit_s','Reordered submit'),
                            ('gpu','gpu_start_s','Reordered submit'),
                            ('end','gpu_end_s','Reordered submit'),
                            ('display','present_s','Reordered presentation'),
                            ('t','t','Reordered frame time')]:
        trial=deepcopy(data)
        trial[100][key]=trial[99][key]
        rejects('nonmonotone-'+name,lambda:test(trial,set(),window),reason)
    for key,value,why in [('displayed','0','inconsistent display'),('present_seen','0','inconsistent display'),
                          ('t','nan','malformed frame time'),('skips','-1','Invalid drawable counter'),
                          ('gpu_end_s','0','Noncanonical device timestamp')]:
        trial=deepcopy(data);trial[100][key]=value
        rejects('inconsistent-'+key,lambda:test(trial,set(),window),why)
    summaries=[dict(chronology=test(rows(f),set(),wall(f))) for f in base[:2]]
    summaries[1]['chronology']['device']['gpu_start']['intervals_ticks'].pop()
    rejects('truncated-series',lambda:C['ordered'](summaries),'Incomplete three-clock vectors')
    for name,key in [('empty-records','capture232.jsonl'),('empty-telemetry','flight.csv')]:
        changed=duplicate(name)
        local(changed/'data'/key).write_bytes(b'')
        rejects(name,lambda:c['check'](changed,**options(LEDGER)),'Missing or invalid 232 file')
    for name,index,key,new,why in [('warmup-loss',2,'skips','50','abnormal warm-up'),
                                  ('formal-loss',100,'skips','1','retried formal drawable')]:
        changed=duplicate(name)
        p=changed/'data/flight.csv';raw=csvrows(p);raw[index][key]=new
        write_table(p,raw);inner(changed)
        entries=test_ledger(changed)
        write(changed.parent/'synthetic-ledger.json',entries)
        result=exclusion(name,lambda:c['check'](changed,**options(entries)),c,why)
        store_receipt(changed,result)
        exclusion(name+'-recheck',lambda:c['extra'](changed,**options(entries)),c,why)
    altered=duplicate('missing-last-frame')
    p=altered/'data/flight.csv';raw=csvrows(p)
    write_table(p,raw[:-1]);inner(altered)
    rejects('absent-last-frame',lambda:c['check'](altered,**options(test_ledger(altered))),'Incomplete telemetry')
    for path,key,reason in [('ended.json','epoch','Missing end marker'),
                            ('spec.json','at','Missing controller specification'),
                            ('before.json','at','Unexpected controller keys'),
                            ('data/nora219.json','startup_ms','Missing app fields')]:
        tag='missing-key-'+path.replace('/','-')
        case=duplicate(tag)
        item=read(case/path);del item[key];write(case/path,item)
        rejects(tag,lambda:c['check'](case,**options(test_ledger(case))),reason)
    rejects('missing-end-epoch',lambda:C['end_time']({'at':LEDGER[0]['ended']['at']}),'Missing end marker')
    unchanged=read(base[0]/'record.json')
    rejects('unbound-record-field',lambda:c['exact_record'](dict(unchanged,grant_timing=1),
            {k:v for k,v in unchanged.items() if k!='hashes'},unchanged['hashes']),'Receipt value or type changed')

def main(destination):
    global ROOT
    import collections
    import re
    need(re.fullmatch(r'samples|tmp/[a-zA-Z][a-zA-Z0-9_-]{0,64}',destination),'Use samples or tmp/new-name')
    ROOT=HERE/destination
    need(ROOT.resolve()==ROOT,'Linked output')
    ROOT.mkdir()
    need(C['seal'](LEDGER)=='81ac85c19988a18a2e43b04cc1c68071eeebbc985f8c44a5fd084aca8d60ce5f',
         'Wrong synthetic ledger')
    baseline_runs=baseline()
    exclusion_cases(baseline_runs)
    window_cases(baseline_runs)
    time_cases(baseline_runs)
    pipeline_time_cases(baseline_runs)
    missing_cases(baseline_runs)
    fan_cases(baseline_runs)
    day_series()
    counts=dict(collections.Counter(row['result'] for row in tests.values()))
    write(ROOT/'checks.json',tests)
    result=dict(offline_synthetic=True,tests=len(tests),results=counts,
                checks_sha256=sha(ROOT/'checks.json'),
                previous_handoffs={p.name:v for p,v in ROOTS.items()},
                ledger_sha256=C['seal'](LEDGER),validator_sha256=c['VALIDATOR_SHA'],
                collector_sha256=cmp9['COLLECT_SHA'],clock_sha256=c['CLOCK_SHA'],uniforms_sha256=c['UNIFORM_SHA'],
                series_sha256=sha(ROOT/'word-controls.json'),assessment='indeterminate',
                grant_timing=False,install_permitted=False,identity_verified=False,
                repeat_F_checked=False,source_authenticated=False,device_repeat_authenticated=False,
                full_day_compare_executed=False,actual_device_runs=0,calibrated_fan_trend=False)
    write(ROOT/'summary.json',result)
    print(json.dumps(result,sort_keys=True,allow_nan=False))
if __name__=='__main__':
    if len(sys.argv)!=2:raise SystemExit('Usage: python3 -B regression232.py samples | tmp/new-name')
    main(sys.argv[1])
