"""Small, pinned metadata and chronology controls. No PNG scan of the day packets."""
from copy import deepcopy
import json
import runpy

import sources232 as src
import fixtures232 as f
import uniforms232 as u
from sources232 import need
C=f.CLOCK
N=f.N

def refusal(call,reason):
    try:call()
    except ValueError as error:
        need(reason in str(error),f'Wrong negative control: {reason} / {error}')
        return str(error)
    raise ValueError('Missed negative control: '+reason)

def merged(first,second):
    a,b=map(src.csv_rows,(first,second))
    need(len(a)==len(b)>100,'Missing telemetry')
    return [dict(x,**y) for x,y in zip(a,b)]

def chronology_231():
    # Independent archival window. Do not rewrite the actual controller ledger.
    frozen=src.index(src.HERE/'archive231.sha256',src.ARCHIVE)
    load=lambda p:json.loads(src.read(src.D/p,frozen[p]))
    entries=[]
    for ordinal in range(1,12):
        item=load(f'device/start-{ordinal:02}.json')
        base='runs/'+item['name']+'/'
        need(item['spec']==frozen[base+'spec.json'],'Wrong archive launch spec')
        end=load(base+'ended.json')
        outcome='other'
        snapshot=None
        if ordinal<=9:
            if base+'record.json' in frozen:
                receipt=load(base+'record.json')
                need(receipt['build']==231,'Wrong 231 archive')
                snapshot=C['seal'](receipt['hashes'])
                outcome='exported'
            else:
                need(base+'exception.json' in frozen,'Unexplained failed archive')
                outcome='failed'
        entries.append(dict(item,ordinal=ordinal,ended=end,outcome=outcome,snapshot_sha256=snapshot))
    digest=C['seal'](entries)
    audit=C['audit_ledger'](entries,digest)
    need(audit['spent']==11 and [w['ordinal'] for w in audit['windows'] if w['outcome']=='failed']==[1,8],
         'Archive ledger state')
    clocks=[]
    failures=[]
    for item in entries[:9]:
        root=src.D/'runs'/item['name']
        base='runs/'+item['name']+'/'
        failed=item['outcome']!='exported'
        receipt=load(base+('exception.json' if failed else 'record.json'))
        pins=receipt['files' if failed else 'hashes']
        get=lambda name:src.read(root/name,pins[name])
        for name in pins:get(name)
        wall=C['bounds'](*(json.loads(get(k+'.json')) for k in ('before','spec','ended','after')))
        if failed:
            failures.append(refusal(lambda:C['debit'](root,wall,entries,digest),'Unsuccessful launch'))
            # View raw timings for the excluded samples, never pair them as valid.
            wall['debit']=audit['windows'][item['ordinal']-1]
        else:
            wall['debit']=C['debit'](root,wall,entries,digest)
        rows=merged(get('data/flight.csv'),get('data/nora.csv'))
        clocks.append(dict(chronology=C['telemetry'](rows,set(),wall)))
    ordered=C['ordered'](clocks)
    return dict(archived_231_only=True,ledger_sha256=digest,attempts=11,
                outcomes=[x['outcome'] for x in entries],excluded_receipts_rejected=failures,
                all_min_idle_us=min(w['idle_before_us'] for w in audit['windows'][1:]),
                comparable_clock_rows_only=9,clock_pairs=len(ordered['pairwise']),
                first9_min_idle_us=min(e['cooldown_us'] for e in ordered['gaps']),
                common_clock_slack_s=(ordered['common_offset_ticks'][1]-ordered['common_offset_ticks'][0])/C['TICKS'],
                warmup=[c['chronology']['drawables']['lead']['skips'] for c in clocks],
                final_idle_observed=False,grant_timing=False,identity_verified=False)

def route_and_warmup():
    entries=src.index(src.HERE/'photos228-230.sha256',src.PHOTOS)
    result={}
    for name in entries:
        root=(src.O/'runs'/name).parent
        receipt=src.receipt(root)
        need(receipt['mode']=='nora-photos' and receipt['build'] in (228,229,230),'Wrong old photo receipt')
        rows=merged(src.original(root,'data/flight.csv'),src.original(root,'data/nora.csv'))
        need(len(rows)==690,'Not a scheduled capture')
        lead=rows[:60]
        formal=rows[60:]
        need(all(float(a['t'])<0 for a in lead) and all(float(a['t'])>=0 for a in formal),'Bad lead split')
        report=[]
        for group in (lead,formal):
            report.extend([sum(int(a['skips']) for a in group),sum(
                a['displayed']!='1' or a['present_seen']!='1' or float(a['present_s'])<=0 for a in group)])
        result[root.name]=report
        if root.name in ('r6-day-F','r6-dusk-F'):
            need(receipt['build']==230 and receipt['arm']=='F','Source arm/build drift')
            route=[[i,*[rows[i+60][k] for k in u.COLUMNS]] for i in u.ROUTE]
            need(src.sha(json.dumps(route,separators=(',',':')).encode())==u.ROUTE_SHA,'Wrong f230 route reference')
            for i,*a in route:
                y,vy,speed=u.vertical_and_speed(N['KNOTS'],i)
                need(f'{speed:.3f}'==a[0] and f'{y:.3f}'==rows[i+60]['y'],'Nora Hermite replay changed')
    need(len(result)==21 and all(x[0]<=4 and x[1]<=4 and x[2:]==[0,0] for x in result.values()),
         'Old photo lead/formal screen')
    return dict(order=['lead_skips','lead_undisplayed','formal_skips','formal_undisplayed'],
                archived_only=result,route230_day_dusk_positions_each=123,route_sha256=u.ROUTE_SHA)

def uniform_sources():
    counts=[]
    dynamic=set()
    max_rate=0.
    max_error=0.
    for period in (0,1):
        gp=src.gp_inputs(period)
        root=src.S/('TEST-DAY-F2' if period==0 else 'TEST-DUSK-FN')
        need(src.receipt(root)['synthetic'] is True,'Fixture mislabeled')
        raw=lambda name:src.original(root,name)
        rows=merged(raw('data/flight.csv'),raw('data/nora.csv'))
        capture={x['index']:x for x in map(json.loads,raw('data/capture232.jsonl').splitlines())}
        app=json.loads(raw('data/nora219.json'))
        tiles={x.split(' t=')[1].split()[0]:x for x in raw('launch.log').decode().splitlines()
               if x.startswith('S07Tiles')}
        prior=None
        accepted=0
        for i,b in sorted(gp.items()):
            row=rows[i+60]
            state=u.check_words(N,i,b,row)
            if prior:
                max_rate=max(max_rate,(prior[1][1]-state[1])*30/(i-prior[0]))
            prior=u.step(prior,i,state)
            for view in ('main','mirror'):
                values=N['floats232'](b[view]['globals'],192)
                N['lighting232'](values,period,i)
                dynamic.update(k for k in u.SLOTS if b[view]['globals'][k])
                max_error=max(max_error,abs(values[155]-sum(values[156:160])))
            if i in capture:
                record=capture[i]
                binding=deepcopy(record['binding'])
                for view in ('main','mirror'):binding[view]['globals']=b[view]['globals']
                N['binding232'](binding,dict(arm=record['arm'],period=period),app,i,i+61,row,tiles[row['t']],{})
                accepted+=1
        counts.append([period,len(gp),accepted])
    need(counts==[[0,34,34],[1,34,5]] and len(dynamic)==42,'Wrong GP cross-check labels')
    return dict(archive='Build 221 GP epAE, two periods, never a 232 reference',
                order=['period','paired_GPs','intersections_with_v7_binding_schedule'],checks=counts,
                nonzero_bit_patterns_in_67=sorted(dynamic),peak_n1_points_per_s=max_rate,
                max_fuel_sum_error=max_error,full_simulation_verified=False)

def historical_clocks():
    old=runpy.run_path(str(src.V7/'chronology232.py'))
    captures=[]
    for name in ('TEST-DAY','TEST-DAY-FN','TEST-DAY-F2'):
        root=src.S/name
        raw=lambda k:src.original(root,k)
        items=[json.loads(raw(k+'.json')) for k in ('before','spec','ended','after')]
        wall=C['bounds'](*items)
        flight=merged(raw('data/flight.csv'),raw('data/nora.csv'))
        captures.append((flight,wall))
    def clock(lib,cap):
        rows,window=cap
        return dict(chronology=lib['telemetry'](rows,set(),window))
    first,second,third=captures
    runs=[clock(C,k) for k in captures]
    good=C['ordered'](runs)
    need([x['within_1us']['submit'][1] for x in good['pairwise']]==[689]*3,'Missing intervals')
    # Match the E2 perturbation. Move wall and device together, then add
    # exactly one 10 ns tick to each of three streams at zero-based row 400.
    shift=round((C['ticks'](third[0][0]['submit_s'])-C['ticks'](first[0][0]['submit_s']))/C['TICKS'])
    def moved(jitter,stream=None):
        rows,wall=deepcopy(first)
        wall={k:v+shift*C['US'] for k,v in wall.items()}
        for j,row in enumerate(rows):
            for k in ('submit','gpu_start','gpu_end','present'):
                key=k+'_s'
                ticks=C['ticks'](row[key])
                if ticks<=0:continue
                extra=jitter(j) if k!='present' and (stream is None or k==stream) else 0
                ticks+=shift*C['TICKS']+extra
                row[key]=f"{ticks//C['TICKS']}.{ticks%C['TICKS']:08d}"
        return rows,wall
    jittered=moved(lambda j:int(j==400))
    old['ordered']([clock(old,k) for k in (first,second,jittered)])
    rejects={}
    for name,clone,reason in (
        ('plain',first,'Reused submit sha256'),
        ('shift_only',moved(lambda j:0),'Reused submit relative_sha256'),
        ('shift_and_row_400_plus_10ns',jittered,'Near-repeated submit'),
        ('all_rows_10ns_ramp',moved(lambda j:j),'Near-repeated submit'),
        ('all_rows_jitter_up_to_1us',moved(lambda j:100*(j%2)),'Near-repeated submit')):
        rejects[name]=refusal(lambda:C['ordered'](runs[:2]+[clock(C,clone)]),reason)
    detached=deepcopy(runs)
    detached[1]['chronology']['device']['gpu_end']['intervals_ticks'][0]+=1
    rejects['detached_clock_intervals']=refusal(lambda:C['ordered'](detached),'Detached gpu_end')
    for name in C['CLOCKS']:
        left=deepcopy(runs[0]['chronology'])
        right=deepcopy(runs[1]['chronology'])
        base=left['device'][name]['intervals_ticks']
        hit_count=(90*len(base)+99)//100
        right['device'][name]['intervals_ticks']=[x+(100 if j<hit_count else 101) for j,x in enumerate(base)]
        rejects['threshold_'+name]=refusal(lambda:C['similarities']([left,right]),'Near-repeated '+name)
        right['device'][name]['intervals_ticks'][hit_count-1]+=1
        below=C['similarities']([left,right])[0]['within_1us'][name][0]
        need(below==hit_count-1,'1 us boundary count')
    return dict(source='v7 synthetic controller times with real historical 228-230 F CSV only',
                good_pairs=good['pairwise'],old_10ns_cloned_clock_passed=True,rejections=rejects,
                just_below_rejection=[below,len(base)],device_repeat_authenticated=False)
