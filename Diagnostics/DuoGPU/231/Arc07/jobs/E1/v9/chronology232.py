"""Offline time provenance and drop accounting for one immutable run and ordered groups."""
from datetime import datetime, timezone
from decimal import Decimal, ROUND_CEILING
from itertools import combinations
import hashlib, json, math, re

TICKS=100_000_000
US=1_000_000
COOLDOWN=180*US
CLOCKS=('submit','gpu_start','gpu_end')
SIMILAR_TICKS=10000 # 100 microseconds at 10 ns per tick
SPEC_LAG_US=US      # bounded spec-to-debit delay, independent of 180 s cooldown
REPEAT_PERCENT=90   # exclusion screen, never an authentication test

def require(value, message):
    if not value:raise ValueError(message)

def stamp(row):
    require(type(row) is dict,'Missing controller timestamp record')
    text=row.get('at')
    require(type(text) is str and re.fullmatch(
        r'[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}'
        r'(?:\.[0-9]{1,6})?(?:Z|[+-](?:0[0-9]|1[0-9]|2[0-3]):[0-5][0-9])',text),
        'Missing timezone-aware run timestamp')
    value=datetime.fromisoformat(text.replace('Z','+00:00'))
    elapsed=value-datetime(1970,1,1,tzinfo=timezone.utc)
    return (elapsed.days*86400+elapsed.seconds)*US+elapsed.microseconds

def end_time(ended):
    marker=stamp(ended)
    ep=ended.get('epoch')
    require(type(ep) in (int,float) and math.isfinite(ep) and ep>0,'Missing end marker')
    exact=Decimal(str(ep))*US
    # Controller records the truncated millisecond marker before time.time().
    require(0<=exact-marker<=10000,'End timestamp and epoch disagree')
    return marker,int(exact.to_integral_value(rounding=ROUND_CEILING))

def bounds(before,spec,ended,after):
    b,s,a=map(stamp,(before,spec,after))
    e,end=end_time(ended)
    require(0<b<=s<e<=end<a,'Invalid before, launch, end or after chronology')
    return dict(before_us=b,launch_us=s,ended_us=end,marker_us=e,after_us=a)

def ticks(text):
    require(type(text) is str and re.fullmatch(r'-?\d{1,12}\.\d{8}',text),'Noncanonical device timestamp')
    return int(Decimal(text)*TICKS)

def signature(xs):
    return hashlib.sha256(json.dumps(xs,separators=(',',':')).encode()).hexdigest()

def telemetry(rows,selected,wall):
    submit=[]; start=[]; finish=[]; displayed=[]
    drops={scope:dict(skips=0,retried_serials=[],undisplayed_serials=[]) for scope in ('all','lead','formal','captured')}
    previous_t=None
    previous_display=0
    require(type(rows) in (list,tuple) and len(rows)>0,'Missing frame records')
    for expected,row in enumerate(rows,1):
        require(type(row) is dict and row.get('serial')==str(expected),'Missing or reordered frame serial')
        require(all(type(row.get(key)) is str and row[key] for key in
                    ('submit_s','gpu_start_s','gpu_end_s','present_s','skips','t','displayed','present_seen')),
                'Missing frame timestamp or drawable field')
        require(re.fullmatch(r'-?[0-9]{1,12}\.[0-9]{1,12}',row['t']),'Missing or malformed frame time')
        frame_time=Decimal(row['t'])
        require(previous_t is None or frame_time>previous_t,'Reordered frame time')
        previous_t=frame_time
        serial=int(row['serial'])
        submit.append(ticks(row['submit_s']))
        start.append(ticks(row['gpu_start_s']))
        finish.append(ticks(row['gpu_end_s']))
        displayed.append(ticks(row['present_s']))
        require(0<submit[-1]<=start[-1]<finish[-1] and
                (expected==1 or (submit[-2]<submit[-1] and start[-2]<start[-1] and finish[-2]<finish[-1])),
                'Reordered submit or GPU time')
        show=displayed[-1]
        require(show in (-TICKS,0) or (show>=finish[-1] and show>previous_display),
                'Reordered presentation time')
        require(row['displayed']==str(int(show>0)) and row['present_seen']==str(int(show!=-TICKS)),
                'Missing or inconsistent display marker')
        if show>0:previous_display=show
        require(re.fullmatch(r'0|[1-9][0-9]{0,9}',row['skips']),'Invalid drawable counter')
        skip=int(row['skips'])
        require(0<=skip<=0xffffffff,'Invalid drawable counter')
        failed=displayed[-1]<=0 or row['displayed']!='1' or row['present_seen']!='1'
        groups=['all','lead' if frame_time<0 else 'formal']
        if serial in selected:groups.append('captured')
        for group in groups:
            summary=drops[group]
            summary['skips']+=skip
            if skip:summary['retried_serials'].append(serial)
            if failed:summary['undisplayed_serials'].append(serial)
    for summary in drops.values():
        summary['undisplayed']=len(summary['undisplayed_serials'])
    first=min(submit); last=max(max(finish),max(displayed))
    launch=wall.get('debit',{}).get('at_us',wall['launch_us'])
    require(first>0 and last>first and (last-first)<=100*(wall['ended_us']-launch),
            'Device interval exceeds controller run')
    device=dict(first_tick=first,last_tick=last,ticks_per_second=TICKS)
    for name,stream in [('submit',submit),('gpu_start',start),('gpu_end',finish)]:
        device[name]=dict(first_tick=stream[0],last_tick=stream[-1],sha256=signature(stream),
                          relative_sha256=signature([t-stream[0] for t in stream]),
                          intervals_ticks=[b-a for a,b in zip(stream,stream[1:])])
    return dict(controller=wall,device=device,drawables=drops)

def similarities(clocks):
    # For complete captures only. The caller reopens the raw files and validates
    # both 690-row schedules before reaching this point. Compare *all* pairs.
    results=[]
    for i,j in combinations(range(len(clocks)),2):
        matches={}
        fine={}
        for clock in CLOCKS:
            left,right=(clocks[k]['device'][clock]['intervals_ticks'] for k in (i,j))
            require(min(len(left),len(right))>0 and all(type(t) is int for t in left+right),
                    'Incomparable '+clock+' interval vectors')
            count=sum(abs(a-b)<=SIMILAR_TICKS for a,b in zip(left,right))
            n=min(len(left),len(right))
            matches[clock]=[count,n]
            fine[clock]=[sum(abs(a-b)<=100 for a,b in zip(left,right)),n]
            require(count*100<REPEAT_PERCENT*n,
                    f'Near-repeated {clock} intervals at {i},{j}: {count}/{n}')
        # A row-local shift applied to all three streams keeps the duration
        # unchanged. Check this invariant separately from interval similarity.
        def durations(device):
            start,end=device['gpu_start'],device['gpu_end']
            a,b=start['intervals_ticks'],end['intervals_ticks']
            require(len(a)==len(b),'Missing GPU intervals')
            out=[end['first_tick']-start['first_tick']]
            for x,y in zip(a,b):out.append(out[-1]+y-x)
            return out
        a,b=(durations(clocks[k]['device']) for k in (i,j))
        length=min(len(a),len(b))
        exact=sum(x==y for x,y in zip(a,b))
        require(exact*100<REPEAT_PERCENT*length,
                f'Reused GPU durations at {i},{j}: {exact}/{length}')
        results.append(dict(left=i,right=j,within_1us=fine,within_100us=matches,
                            gpu_duration_equal=[exact,length]))
    return results

def ordered(runs):
    # Each telemetry clock must be independent even after a constant shift.
    clocks=[r['chronology'] for r in runs]
    require(len(clocks)>=2,'Need multiple runs')
    for clock in CLOCKS:
        for key in ('sha256','relative_sha256'):
            require(len({c['device'][clock][key] for c in clocks})==len(clocks),
                    'Reused '+clock+' '+key)
    # Also reject detached interval summaries if ordered() is invoked directly.
    for item in clocks:
        sizes={len(item['device'][name]['intervals_ticks']) for name in CLOCKS}
        require(len(sizes)==1 and 0 not in sizes,'Incomplete three-clock vectors')
        for name in CLOCKS:
            stream=item['device'][name]
            times=[stream['first_tick']]
            for dt in stream['intervals_ticks']:
                require(type(dt) is int,'Malformed clock interval')
                times.append(times[-1]+dt)
            require(times[-1]==stream['last_tick'] and signature(times)==stream['sha256'] and
                    signature([t-times[0] for t in times])==stream['relative_sha256'],
                    'Detached '+name+' interval summary')
    near=similarities(clocks)
    gaps=[]
    for left,right in zip(clocks,clocks[1:]):
        x,y=left['controller'],right['controller']
        require(x['after_us']<y['before_us'] and x['ended_us']<y['ended_us'],
                'Controller windows overlap or run order reversed')
        if 'debit' in x or 'debit' in y:
            require('debit' in x and 'debit' in y and x['debit']['ordinal']<y['debit']['ordinal'],
                    'Reused or misordered launch debit')
        cooldown=y.get('debit',{}).get('at_us',y['launch_us'])-max(x['ended_us'],x['marker_us'])
        require(cooldown>=COOLDOWN,'Cooldown shorter than 180 seconds')
        delta=right['device']['first_tick']-left['device']['last_tick']
        require(delta>0,'Device intervals overlap or run order reversed')
        gaps.append(dict(cooldown_us=cooldown,device_gap_ticks=delta))
    # A common wall-clock offset must place every device interval inside
    # its declared controller window. Unit is 10 ns, exact for eight decimals.
    lo=max(100*c['controller'].get('debit',{}).get('at_us',c['controller']['launch_us'])
           -c['device']['first_tick'] for c in clocks)
    hi=min(100*c['controller']['ended_us']-c['device']['last_tick'] for c in clocks)
    require(lo<=hi,'Inconsistent device and controller windows')
    return dict(gaps=gaps,common_offset_ticks=[lo,hi],tick_seconds=1/TICKS,
                pairwise=near,tolerance_ticks=SIMILAR_TICKS,reject_percent=REPEAT_PERCENT)

def canonical(value):
    return json.dumps(value,sort_keys=True,separators=(',',':'),allow_nan=False).encode()

def seal(value):
    return hashlib.sha256(canonical(value)).hexdigest()

def is_sha(value):
    return type(value) is str and bool(re.fullmatch(r'[0-9a-f]{64}',value)) and value!='0'*64

class RejectedLedger(ValueError):
    """Preserve the number of reported attempts even when a window cannot close."""
    def __init__(self,message,entries):
        self.reported_starts=len(entries) if type(entries) is list else None
        self.grant_timing=False
        self.remaining_verified=False
        super().__init__(message)

def audit_ledger(entries,ledger_sha256):
    try:
        return _checked_ledger(entries,ledger_sha256)
    except (TypeError,ValueError,OverflowError) as error:
        raise RejectedLedger(str(error),entries) from error

def _checked_ledger(entries,ledger_sha256):
    """Verify a supplied independent, closed snapshot. Never issue or write a debit."""
    require(type(entries) is list and 0<len(entries)<=20,'Independent launch ledger required')
    require(is_sha(ledger_sha256) and seal(entries)==ledger_sha256,'Unpinned or changed launch ledger')
    names=set()
    specs=set()
    windows=[]
    keys={'ordinal','name','spec','at','ended','outcome','snapshot_sha256'}
    for number,item in enumerate(entries,1):
        require(type(item) is dict and set(item)==keys and
                type(item['ordinal']) is int and item['ordinal']==number and
                type(item['name']) is str and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,127}',item['name'])
                and is_sha(item['spec']) and type(item['ended']) is dict
                and set(item['ended'])=={'at','epoch'} and
                item['outcome'] in ('exported','failed','aborted','other') and
                (is_sha(item['snapshot_sha256']) if item['outcome']=='exported'
                 else item['snapshot_sha256'] is None),'Malformed launch debit or missing end')
        require(item['name'] not in names and item['spec'] not in specs,'Duplicate launch debit')
        names.add(item['name'])
        specs.add(item['spec'])
        at=stamp(item)
        marker,end=end_time(item['ended'])
        require(0<at<marker<=end,'Invalid debit duration')
        gap=at-windows[-1]['ended_us'] if windows else None
        require(gap is None or gap>=COOLDOWN,'Ledger cooldown shorter than 180 seconds')
        windows.append(dict(ordinal=number,at_us=at,marker_us=marker,ended_us=end,
                            idle_before_us=gap,outcome=item['outcome']))
    return dict(windows=windows,spent=len(entries),next_earliest_us=windows[-1]['ended_us']+COOLDOWN,
                final_idle_observed=False,grant_timing=False)

def debit(folder,wall,entries,ledger_sha256=None):
    """The prefix binds intervening failures while keeping append-only receipts stable."""
    summary=audit_ledger(entries,ledger_sha256)
    chosen=[i for i,item in enumerate(entries) if item['name']==folder.name]
    require(len(chosen)==1,'Missing launch debit')
    index=chosen[0]
    item=entries[index]
    window=summary['windows'][index]
    require(item['outcome']=='exported','Unsuccessful launch cannot supply a receipt')
    require(hashlib.sha256((folder/'spec.json').read_bytes()).hexdigest()==item['spec'],
            'Launch debit spec mismatch')
    require(wall['launch_us']<=window['at_us']<wall['marker_us'] and
            wall['marker_us']==window['marker_us'] and wall['ended_us']==window['ended_us'],
            'Debit outside controller window or different end')
    # Compare against every immediately adjacent ledger item even when it is
    # excluded from the pair, aborted, or reserved for some other purpose.
    if index:
        prior=summary['windows'][index-1]
        require(wall['before_us']>prior['ended_us'] and wall['launch_us']>prior['ended_us'],
                'Controller preflight overlaps previous launch')
    if index+1<len(entries):
        following=summary['windows'][index+1]
        require(wall['after_us']<following['at_us'],'Controller readback overlaps next launch')
    require(0<=window['at_us']-wall['launch_us']<=SPEC_LAG_US,'Stale spec relative to launch debit')
    return dict(**window,spec_sha256=item['spec'],snapshot_sha256=item['snapshot_sha256'],
                prefix_sha256=seal(entries[:index+1]))
