"""Run synthetic examples against untouched v9, then report separate timing observations."""
from copy import deepcopy
from datetime import datetime,timedelta,timezone
import json,sys
from fixture_support import (ARCHIVE,C,DAY,DUSK,E2,HERE,K,NE,Output,S7,S9,SCOPE,TIMING,blocked,
                             historical_inputs,inputs,ledger_for,metadata,need,options,pinned,read,
                             read_lines,sha,source,table,walls)
import timechain

US=K['US']
T=K['TICKS']
UTC=datetime(1970,1,1,tzinfo=timezone.utc)
PST=timezone(timedelta(hours=-8))
SCOPE_PIN=K['seal'](SCOPE)
DAYSHA='c436b23b5e52951b48ec8b7e002b977e5ff4fb08613dd2c012f83f600d754a38'
def iso(us):
    return (UTC+timedelta(microseconds=us)).astimezone(PST).isoformat(timespec='microseconds')
def encode(ticks):
    whole,part=divmod(ticks,T)
    return f'{whole}.{part:08d}'
def codes(result):
    return [a['code'] for a in result['alerts']]
def unknown(result):
    return [a['code'] for a in result['unresolved']]
def report_assertion(result):
    need(all(result.get(k) is False for k in ('gate','install_permitted','grant_timing','identity_verified',
         'source_authenticated','device_repeat_authenticated','freshness_authenticated','final_idle_observed'))
         and result['assessment']=='indeterminate','Companion cannot grant admission')
def refusal(name,fn,reason):
    try:fn()
    except ValueError as exc:
        need(reason in str(exc),name+' produced a different error '+str(exc))
        result=dict(reason=str(exc),type=type(exc).__name__,grant_timing=False)
        if hasattr(exc,'reported_starts'):
            result.update(starts=exc.reported_starts,remaining_verified=exc.remaining_verified)
        return result
    raise ValueError(name+' unexpectedly accepted')

def middle_item(first_end,outcome):
    a=first_end+185*US
    b=a+21*US
    return dict(ordinal=2,name='TEST-DUSK-FN-BAD' if outcome=='exported' else 'TEST-MIDDLE-'+outcome.upper(),
                spec='b'*64,at=iso(a),ended=dict(at=iso(b),epoch=b/US),outcome=outcome,
                snapshot_sha256='c'*64 if outcome=='exported' else None)

def retime(out,folder,before,at,end,after):
    out.change(folder/'before.json',at=iso(before))
    out.change(folder/'spec.json',at=iso(at))
    out.change(folder/'ended.json',at=iso(end),epoch=end/US)
    out.change(folder/'after.json',at=iso(after))

def copy_clock(out,donor,recipient,kind):
    # Use this only to create local data-quality fixtures, never an external run.
    offset=(walls(recipient)['launch_us']-walls(donor)['launch_us'])*100
    for name,keys in [('flight.csv',('gpu_start_s','gpu_end_s','present_s')),('nora.csv',('submit_s',))]:
        src=table(donor/'data'/name);dst=table(recipient/'data'/name)
        need(len(src)==len(dst),'Clock source length')
        for j,(a,b) in enumerate(zip(src,dst)):
            for key in keys:
                t=K['ticks'](a[key])
                if t<=0:
                    b[key]=a[key];continue
                delta=0
                if kind in ('neon-full','neon-sparse'):
                    active=kind=='neon-full' or j<70
                    if active:
                        delta=(j%2)*10001+int(key in ('gpu_end_s','present_s'))
                elif kind=='e2-uneven':
                    delta=(j%2)*dict(submit_s=12000,gpu_start_s=15000,gpu_end_s=32000,present_s=32000)[key]
                elif kind!='constant':raise ValueError('Unknown synthetic series')
                b[key]=encode(t+offset+delta)
            if name=='nora.csv':
                b['displayed']=a['displayed'];b['present_seen']=a['present_seen']
        out.csv(recipient/'data'/name,dst)
    out.inner(recipient)

def mid_candidate(out,tag,first):
    original=S7/'TEST-DUSK'
    donor=read(pinned(original/'record.json'))
    need(donor['synthetic'] is True and donor['hashes']==C['hashes'](original),'Dusk timing source changed')
    folder=out.copy(tag,DUSK[1],renamed='TEST-DUSK-FN-MID')
    old=read(folder/'spec.json')['label'];new='ArcF232-FN-'+folder.name
    # A separate v7 dusk series gives this artificial middle export a
    # distinct clock pattern. All labels and file changes stay in the copy.
    for name in ('spec.json','launch.log','data/nora219.json','data/capture232.jsonl'):
        p=out.owned(folder/name);raw=p.read_text();need(old in raw,'Missing fixture label')
        p.write_text(raw.replace(old,new))
    t=walls(first)['ended_us']+185*US;w=walls(original)
    end=t+w['ended_us']-w['launch_us']
    retime(out,folder,t-150000,t,end,end+100000)
    # A one-pixel marker from an existing synthetic test input gives the
    # skipped export a visible difference. This makes no real-frame claim.
    fixture=source('TEST-DAY-ONE-PIXEL-FN')
    donor_frame=next(x for x in read_lines(fixture/'data/capture232.jsonl') if x['index']==459)
    data=folder/'data'
    records=read_lines(data/'capture232.jsonl')
    changed=next(x for x in records if x['index']==429)
    need(changed['files']==['Nora-03.png'],'Wrong fixed-frame fixture')
    out.owned(data/'Nora-03.png').write_bytes((fixture/'data'/donor_frame['files'][0]).read_bytes())
    changed['rgba_crc32']=donor_frame['rgba_crc32']
    out.lines(data/'capture232.jsonl',records)
    copy_clock(out,original,folder,'constant')
    return folder

def inspect_case(out,tag,folders,ledger,pick,expected_flags,extra_compare=False):
    where=out.root/tag
    grouped={f.name:f for f in folders}
    destinations=[grouped[ledger[i-1]['name']] for i in pick]
    out.put(where/'ledger.json',ledger)
    for f in folders:
        out.receipt(f,ledger)
        if f not in destinations:
            r=C['extra'](f,**options(ledger));blocked(r)
    original=out.comparison(destinations,ledger) # repeats extra on both selected v9 receipts
    need(original['comparison']=='identical decoded RGBA only','Unexpected synthetic dusk outcome')
    details=dict(selected=pick,checked_and_reopened=[f.name for f in folders],
                 v9_comparison=original['comparison'],synthetic=True,grant_timing=False,
                 v9_pairwise=original['separation']['pairwise'],assessment=original['assessment'],
                 v9_ledger=original['ledger'])
    if extra_compare:
        early=out.comparison(folders[:2],ledger)
        details['comparison_with_middle']=early['comparison']
        changed=[x for x in early['pairs'][0]['frames'] if x['nonzero_pixels']]
        need(early['comparison']=='different decoded RGBA' and len(changed)==1 and
             changed[0]['index']==429 and changed[0]['nonzero_pixels']==1,
             'Intervening negative not detected')
        details['middle_marker']=changed[0]
        details['all_three_clocks']=K['ordered']([read(f/'record.json') for f in folders])
        need(len(details['all_three_clocks']['pairwise'])==3,'Distinct time series required')
        out.put(where/'compare-1-2.json',early)
        out.put(where/'compare-1-3.json',original)
    out.put(where/'v9-comparison.json',details)
    descriptor=dict(group='dusk',pick=pick,folders=[f.name for f in folders],ledger_sha256=K['seal'](ledger),
                    scope_sha256=SCOPE_PIN)
    job=where/'scenario.json'
    out.put(job,descriptor)
    observation=timechain.replay(job,sha(job))
    report_assertion(observation)
    need(codes(observation)==expected_flags,tag+' wrong alerts '+str(codes(observation)))
    out.put(where/'observations.json',observation)
    print(tag,pick,codes(observation),unknown(observation),flush=True)
    return dict(scenario_sha256=sha(job),observations_sha256=sha(where/'observations.json'),
                windows=[v['observation'] for v in observation['windows']],edges=observation['edges'],
                alerts=observation['alerts'],unresolved=observation['unresolved'],
                intervening=observation['intervening'],spent=observation['spent'],**details)

def dusk(out,tag):
    return [out.copy(tag,name) for name in DUSK]

def chronology_examples(out):
    results={}
    normal=dusk(out,'control')
    base=ledger_for(normal)
    results['control']=inspect_case(out,'control',normal,base,[1,2],[])
    for tag,first,last,wanted in [
            ('b1-outside','1970-01-01T00:00:01.000Z','2099-12-31T23:59:59.000Z',
             ['before_session','after_session']),
            ('b1-equality',SCOPE['opens'],SCOPE['closes'],[])]:
        fs=dusk(out,tag)
        out.change(fs[0]/'before.json',at=first);out.change(fs[1]/'after.json',at=last)
        entries=ledger_for(fs)
        r=inspect_case(out,tag,fs,entries,[1,2],wanted)
        missing=timechain.analyse(entries,K['seal'](entries),fs,[1,2],'dusk')
        report_assertion(missing)
        need(not codes(missing) and 'session_extent_unknown' in unknown(missing),'Invented lag limit')
        r['without_session']=missing['unresolved']
        out.put(out.root/tag/'unbounded.json',missing)
        if tag=='b1-outside':
            need(r['windows'][0]['before_to_spec_us']==1797834842452000 and
                 r['windows'][1]['end_to_after_us']==2304609520424000,'Wrong 1970/2099 example')
        results[tag]=r
    for tag,gap,flag in [('b2-prior-overlap',-29*US,'readback_overlap'),('b2-equality',0,'readbacks_equal'),
                         ('b2-positive-us',1,None)]:
        timing=out.copy(tag,TIMING)
        a,b=dusk(out,tag)
        e=walls(a)['launch_us']-205*US;t=e-25*US
        retime(out,timing,t-US,t,e,e+30*US)
        # Same wall times as the reviewed example, with the synthetic device
        # clock shifted as well so an unrelated cross-run order is not implied.
        copy_clock(out,source(TIMING),timing,'constant')
        out.change(a/'before.json',at=iso(e+30*US+gap))
        group=[timing,a,b]
        r=inspect_case(out,tag,group,ledger_for(group),[2,3],[] if flag is None else [flag])
        need(r['edges'][0]['readback_gap_us']==gap and r['edges'][0]['debit_idle_us']==205*US,
             'Incorrect pre-pair edge')
        if gap<0:need(r['windows'][1]['before_to_spec_us']==204*US,'Wrong preflight lag')
        results[tag]=r
    tag='b2-following-overlap'
    a,b=dusk(out,tag);timing=out.copy(tag,TIMING)
    end=walls(b)['ended_us']
    out.change(b/'after.json',at=iso(end+30*US));out.change(timing/'before.json',at=iso(end+US))
    group=[a,b,timing]
    r=inspect_case(out,tag,group,ledger_for(group),[1,2],['readback_overlap'])
    need(r['edges'][1]['readback_gap_us']==-29*US,'Incorrect post-pair edge')
    results[tag]=r
    for outcome in ('exported','failed','aborted','other'):
        tag='b3-ledger-'+outcome
        group=dusk(out,tag)
        entries=[metadata(group[0],1),middle_item(walls(group[0])['ended_us'],outcome),metadata(group[1],3)]
        flags=['skipped_export'] if outcome=='exported' else []
        r=inspect_case(out,tag,group,entries,[1,3],flags)
        need(r['spent']==3 and len(r['intervening'])==1 and
             r['intervening'][0]['outcome']==outcome and
             not r['intervening'][0]['readbacks_available'] and
             all(e['readback_gap_us'] is None for e in r['edges']),'Missing terms counted as known')
        results[tag]=r
    tag='b3-complete-middle'
    a,b=dusk(out,tag);mid=mid_candidate(out,tag,a)
    group=[a,mid,b]
    ledger=ledger_for(group)
    r=inspect_case(out,tag,group,ledger,[1,3],['skipped_export'],True)
    need(r['intervening'][0]['readbacks_available'] and not r['unresolved'],'Middle receipt absent')
    alternate=timechain.analyse(ledger,K['seal'](ledger),group,[1,2],'dusk',SCOPE,SCOPE_PIN)
    need(codes(alternate)==['selection_differs_from_declaration'],'Unexpected selection not marked')
    out.put(out.root/tag/'alternate-pair.json',alternate)
    results[tag]=r
    # With the same reported ledger and one omitted folder, the skipped entry
    # stays visible but its missing readback must be explicit.
    absent=timechain.analyse(ledger,K['seal'](ledger),[a,b],[1,3],'dusk',SCOPE,SCOPE_PIN)
    need(codes(absent)==['skipped_export'] and 'missing_export' in unknown(absent),'Missing item suppressed')
    out.put(out.root/tag/'missing-middle.json',absent)
    return results

def clocks(folder):
    flight,nora=[table(folder/'data'/k) for k in ('flight.csv','nora.csv')]
    result={name:[K['ticks'](row[name+'_s']) for row in table_in] for name,table_in in
            [('submit',nora),('gpu_start',flight),('gpu_end',flight)]}
    need(all(len(series)==690 for series in result.values()),'Incomplete clock stream')
    return result

def raw_metrics(left,right):
    def differences(data):return [b-a for a,b in zip(data,data[1:])]
    intervals={key:[sum(abs(a-b)<=K['SIMILAR_TICKS'] for a,b in
                    zip(differences(left[key]),differences(right[key]))),689] for key in left}
    d=lambda series:[a-b for a,b in zip(series['gpu_end'],series['gpu_start'])]
    du,dv=d(left),d(right)
    equal=sum(a==b for a,b in zip(du,dv))
    return dict(within_100us=intervals,gpu_duration_equal=[equal,690],
                even_row_duration_equal=sum(du[i]==dv[i] for i in range(0,690,2)),
                odd_row_duration_equal=sum(du[i]==dv[i] for i in range(1,690,2)))

def raw_v9_metrics(a,b):
    def synthesise(data):
        result={}
        for name,v in data.items():
            result[name]=dict(first_tick=v[0],last_tick=v[-1],intervals_ticks=[y-x for x,y in zip(v,v[1:])])
        return dict(device=result)
    return K['similarities']([synthesise(a),synthesise(b)])[0]

def repeat_examples(out):
    result={}
    sources=historical_inputs()
    base=clocks(ARCHIVE/'runs/r4-day-F')
    need(clocks(source('TEST-DAY'))==base,'r4-day-F source values differ from day fixture')
    weights={'submit':12000,'gpu_start':15000,'gpu_end':32000}
    alternate={k:[value+weights[k]*(i%2) for i,value in enumerate(v)] for k,v in base.items()}
    direct=raw_metrics(base,alternate)
    via_v9=raw_v9_metrics(base,alternate)
    review=read(pinned(E2/'v9.json'))['light']
    recorded=review['screen_copy_uneven_120_150_320us']
    need(recorded['accepted'] and 'gpu_duration_equal' not in recorded and
         direct['within_100us']==via_v9['within_100us']==recorded['within_100us'] and
         direct['gpu_duration_equal']==via_v9['gpu_duration_equal']==[345,690] and
         direct['even_row_duration_equal']==345 and direct['odd_row_duration_equal']==0,
         'E2 arithmetic mismatch')
    result['e2-r4-exact-formula']=dict(archived_record=sources['r4-day-F'],source_clocks_identical_to_v7_day=True,
            increments_10ns_ticks_for_odd_rows=weights,e2_saved_fields=recorded,independent=direct,actual_v9=via_v9,
            note='345 unchanged even rows, 345 changed odd rows. Both counts remain below the v9 stop line.')
    for tag,offset in [('one-10ns',lambda i:int(i==400)),('alternate-2us',lambda i:200*(i%2))]:
        altered={k:[v+offset(j) for j,v in enumerate(row)] for k,row in base.items()}
        result[tag]=refusal(tag,lambda:raw_v9_metrics(base,altered),'689/689')
    expected_neon=read(NE/'verify_v9_results.json')['4_order_misgroup_replay']
    for tag,n,m,key in [('neon-full',0,0,'tight_100_01us_plus_10ns_all'),
                        ('neon-sparse',619,620,'sparse_35_plus_70_10ns'),
                        ('e2-uneven',0,345,None)]:
        folders=dusk(out,tag)
        copy_clock(out,*folders,tag)
        observations=inspect_case(out,tag,folders,ledger_for(folders),[1,2],[])
        pairwise=observations['v9_pairwise'][0]
        metric=raw_metrics(*(clocks(f) for f in folders))
        need(all(count==[n,689] for count in pairwise['within_100us'].values()) and
             metric['within_100us']==pairwise['within_100us'] and
             metric['gpu_duration_equal']==pairwise['gpu_duration_equal']==[m,690],
             'Difference from time count '+tag)
        if key:need(pairwise==expected_neon[key]['pairwise'],'Different Neon replay')
        observations['independent_arithmetic']=metric
        observations['case_meaning']='Known heuristic limit. No proof of an independent run.'
        result[tag]=observations
    return result

def retained_controls(out):
    # Only closed local copies enter the existing collector. The inputs come
    # from the unchanged v9 regression and are not modified in place.
    folder=out.root/'retained'
    folder.mkdir()
    original=read(pinned(S9/'synthetic-ledger.json'))
    def copy_closed(src,dst):
        import shutil
        for file in src.rglob('*'):
            if file.is_file():pinned(file)
        shutil.copytree(src,out.owned(dst))
    results={}
    for case in ('CE-V8-1A','CE-V8-1B'):
        bad=folder/case/DUSK[0]
        copy_closed(S9/case/DUSK[0],bad)
        results[case]=refusal(case,lambda:C['check'](bad,**options(original)),'Original transcript')
        need(results[case]['type']=='ValueError','Old stale file classified as diagnostic')
        diagnosis=case+'-diagnostic'
        proper=folder/diagnosis/DUSK[0]
        copy_closed(S9/diagnosis/DUSK[0],proper)
        lg=read(pinned(S9/diagnosis/'synthetic-ledger.json'))
        out.put(proper.parent/'ledger.json',lg)
        try:C['extra'](proper,**options(lg))
        except C['Excluded232'] as error:
            r=error.result;blocked(r)
            need(r['critical']==(case=='CE-V8-1A') and r['original_snapshot_matched'],'Unexpected diagnostic')
            if case=='CE-V8-1B':need(r['diagnostic_only'] and not r['complete_capture_verified'],'Full verification claimed')
            results[diagnosis]={k:r[k] for k in ('exclude','heat','critical','grant_timing','diagnostic_only',
                                                'complete_capture_verified') if k in r}
        else:raise ValueError('Accepted an excluded case')
    for case,index,reason in [('CE-V8-2A',1,'preflight overlaps'),('CE-V8-2B',0,'readback overlaps')]:
        bad=folder/case/DUSK[index]
        copy_closed(S9/case/DUSK[index],bad)
        lg=read(pinned(S9/case/'synthetic-ledger.json'))
        out.put(bad.parent/'ledger.json',lg)
        results[case]=refusal(case,lambda:C['extra'](bad,**options(lg)),reason)
    return results

def guards(out):
    cases={}
    base=out.root/'control'
    items=read(base/'ledger.json');pin=K['seal'](items)
    files=[base/tag for tag in DUSK]
    def inspect(ledger=items,ledger_pin=pin,folders=files,pick=None,scope=SCOPE,scope_pin=SCOPE_PIN):
        return timechain.analyse(ledger,ledger_pin,folders,[1,2] if pick is None else pick,'dusk',scope,scope_pin)
    def reject(key,fn,why):
        cases[key]=refusal(key,fn,why)
    for key,pick in [('equal-ids',[1,1]),('reversed',[2,1]),('out-of-range',[1,3]),
                     ('too-short',[1]),('wrong-type',[True,2])]:
        reject(key,lambda:inspect(pick=pick),'Selected ordinals')
    reject('repeated-directory',lambda:inspect(folders=files+files[:1]),'duplicate export')
    reject('wrong-scope',lambda:inspect(scope=dict(SCOPE,opens=SCOPE['closes'])),'Session declaration changed')
    bad_scope=dict(SCOPE,opens=SCOPE['closes'])
    reject('empty-scope',lambda:inspect(scope=bad_scope,scope_pin=K['seal'](bad_scope)),'Reversed session')
    bad=deepcopy(items);bad[1]['at']=bad[0]['at']
    reject('wrong-ledger',lambda:inspect(ledger=bad),'changed launch ledger')
    reject('short-cooldown',lambda:inspect(ledger=bad,ledger_pin=K['seal'](bad)),'cooldown shorter')
    failed=deepcopy(items)
    failed.insert(1,middle_item(walls(files[0])['ended_us'],'failed'));failed[-1]['ordinal']=3
    failed[1]['ended']=None
    reject('missing-failed-end',lambda:inspect(ledger=failed,ledger_pin=K['seal'](failed),pick=[1,3]),'missing end')
    missing=inspect(folders=files[:1])
    need('missing_selected_readback' in unknown(missing) and missing['edges'][0]['readback_gap_us'] is None,
         'Missing readback not reported')
    cases['missing-selected']=missing['unresolved']
    modified=out.root/'untrusted'/DUSK[0]
    import shutil
    shutil.copytree(files[0],out.owned(modified))
    receipt=read(modified/'record.json')
    receipt['chronology']['controller']['before_us']+=1
    out.put(modified/'record.json',receipt)
    reject('altered-controller-field',lambda:inspect(folders=[modified,files[1]]),'Receipt controller window')
    stale=out.root/'stale'/DUSK[0]
    shutil.copytree(files[0],out.owned(stale))
    out.change(stale/'before.json',at='1970-01-01T00:00:01Z')
    reject('altered-source',lambda:inspect(folders=[stale,files[1]]),'Source snapshot differs')
    reject('unbound-label',lambda:timechain.replay(base/'scenario.json','c'*64),'Wrong example descriptor')
    # Like E2's trace observation, a readback earlier than an end is not
    # a v9 receipt. This local test does not replay a device trace.
    wall=[read(files[0]/(k+'.json')) for k in ('before','spec','ended','after')]
    wall[-1]['at']=iso(K['stamp'](wall[2])-1)
    reject('readback-before-end',lambda:K['bounds'](*wall),'Invalid before, launch, end or after chronology')
    return cases

def day_observation():
    base=HERE/'day'
    need(sha(base/'summary.json')==DAYSHA,'Missing or changed prior day exercise')
    captures=base/'all-equal'
    ledger=read(captures/'ledger.json')
    data=timechain.analyse(ledger,read(base/'summary.json')['all_equal']['ledger_sha256'],
            [captures/k for k in DAY],[1,2,3],'day',SCOPE,SCOPE_PIN)
    report_assertion(data)
    need(not data['alerts'] and not data['unresolved'] and all(e['readback_gap_us']>0 for e in data['edges']),
         'Unexpected day chronology')
    return data

def main(destination):
    out=Output(destination)
    out.put(out.root/'inputs.json',dict(**inputs(),prior_day_summary_sha256=DAYSHA,scope_canonical=SCOPE_PIN))
    windows=chronology_examples(out)
    clocks=repeat_examples(out)
    day=day_observation()
    negatives=guards(out)
    previous=retained_controls(out)
    result=dict(offline_only=True,synthetic=True,gate=False,assessment='indeterminate',grant_timing=False,
                install_permitted=False,source_authenticated=False,device_repeat_authenticated=False,
                fixture_declaration_sha256=SCOPE_PIN,readback_cases=windows,day=day,clock_cases=clocks,
                malformed_or_incomplete=negatives,retained_controls=previous,
                unchanged_v9_thresholds=dict(similar_ticks=K['SIMILAR_TICKS'],repeat_percent=K['REPEAT_PERCENT'],
                            spec_lag_us=K['SPEC_LAG_US'],cooldown_us=K['COOLDOWN']))
    out.put(out.root/'summary.json',result)
    print(json.dumps(dict(controller_cases=len(windows),clock_cases=len(clocks),retained=len(previous),
                          malformed_or_incomplete=len(negatives),day_exports=len(day['windows']),
                          summary_sha256=sha(out.root/'summary.json'),assessment='indeterminate',gate=False,
                          grant_timing=False),sort_keys=True),flush=True)
if __name__=='__main__':
    if len(sys.argv)!=2:raise SystemExit('Usage: python3 -B chain_check.py chain | tmp/new-name')
    main(sys.argv[1])
