"""Offline time provenance and drop accounting for one immutable run and ordered groups."""
from datetime import datetime
from decimal import Decimal
import hashlib, json, math, re

TICKS=100_000_000
US=1_000_000

def require(value, message):
    if not value:raise ValueError(message)

def stamp(row):
    text=row.get('at')
    require(type(text) is str and re.fullmatch(r'\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{1,6})?(?:Z|[+-]\d\d:\d\d)',text),
            'Missing timezone-aware run timestamp')
    value=datetime.fromisoformat(text.replace('Z','+00:00'))
    return round(value.timestamp()*US)

def bounds(before,spec,ended,after):
    b,s,e,a=map(stamp,(before,spec,ended,after))
    ep=ended['epoch']
    require(type(ep) in (int,float) and math.isfinite(ep) and ep>0,'Missing end marker')
    end=round(ep*US)
    # now() is truncated to milliseconds immediately before time.time().
    require(abs(e-end)<=10000,'End timestamp and epoch disagree')
    require(0<b<=s<min(e,end)<=max(e,end)<a and b<e<a,'Invalid before, launch, end or after chronology')
    return dict(before_us=b,launch_us=s,ended_us=end,marker_us=e,after_us=a)

def ticks(text):
    require(re.fullmatch(r'-?\d{1,12}\.\d{8}',text),'Noncanonical device timestamp')
    return int(Decimal(text)*TICKS)

def signature(xs):
    return hashlib.sha256(json.dumps(xs,separators=(',',':')).encode()).hexdigest()

def telemetry(rows,selected,wall):
    submit=[]; start=[]; finish=[]; displayed=[]
    drops={scope:dict(skips=0,retried_serials=[],undisplayed_serials=[]) for scope in ('all','lead','formal','captured')}
    for row in rows:
        serial=int(row['serial'])
        submit.append(ticks(row['submit_s']))
        start.append(ticks(row['gpu_start_s']))
        finish.append(ticks(row['gpu_end_s']))
        displayed.append(ticks(row['present_s']))
        require(re.fullmatch(r'0|[1-9][0-9]{0,9}',row['skips']),'Invalid drawable counter')
        skip=int(row['skips'])
        require(0<=skip<=0xffffffff,'Invalid drawable counter')
        failed=displayed[-1]<=0 or row['displayed']!='1' or row['present_seen']!='1'
        groups=['all','lead' if Decimal(row['t'])<0 else 'formal']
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
                          relative_sha256=signature([t-stream[0] for t in stream]))
    return dict(controller=wall,device=device,drawables=drops)

def ordered(runs):
    # Each telemetry clock must be independent even after a constant shift.
    clocks=[r['chronology'] for r in runs]
    for clock in ('submit','gpu_start','gpu_end'):
        for key in ('sha256','relative_sha256'):
            require(len({c['device'][clock][key] for c in clocks})==len(clocks),
                    'Reused '+clock+' '+key)
    gaps=[]
    for left,right in zip(clocks,clocks[1:]):
        x,y=left['controller'],right['controller']
        require(x['after_us']<y['before_us'] and x['ended_us']<y['ended_us'],
                'Controller windows overlap or run order reversed')
        if 'debit' in x or 'debit' in y:
            require('debit' in x and 'debit' in y and x['debit']['ordinal']<y['debit']['ordinal'],
                    'Reused or misordered launch debit')
        cooldown=y.get('debit',{}).get('at_us',y['launch_us'])-max(x['ended_us'],x['marker_us'])
        require(cooldown>=180*US,'Cooldown shorter than 180 seconds')
        delta=right['device']['first_tick']-left['device']['last_tick']
        require(delta>0,'Device intervals overlap or run order reversed')
        gaps.append(dict(cooldown_us=cooldown,device_gap_ticks=delta))
    # A common wall-clock offset must place every device interval inside
    # its declared controller window. Unit is 10 ns, exact for eight decimals.
    lo=max(100*c['controller'].get('debit',{}).get('at_us',c['controller']['launch_us'])
           -c['device']['first_tick'] for c in clocks)
    hi=min(100*c['controller']['ended_us']-c['device']['last_tick'] for c in clocks)
    require(lo<=hi,'Inconsistent device and controller windows')
    return dict(gaps=gaps,common_offset_ticks=[lo,hi],tick_seconds=1/TICKS)

def debit(folder,wall,entries):
    """Authenticate chronology against the controller's independent in-order list.
    No ledger IO and no creation of launch permissions. Do not rebuild it from the trial.
    """
    require(type(entries) is list and 0<len(entries)<=20,'Independent launch ledger required')
    names=[];specs=[];times=[]
    for item in entries:
        require(type(item) is dict and set(item)=={'name','spec','at'} and
                type(item['name']) is str and item['name'] and type(item['spec']) is str and
                re.fullmatch(r'[0-9a-f]{64}',item['spec']),'Malformed launch debit')
        names.append(item['name']);specs.append(item['spec']);times.append(stamp(item))
    require(len(names)==len(set(names)) and len(specs)==len(set(specs)) and folder.name in names,
            'Missing or duplicate launch debit')
    require(all(x<y for x,y in zip(times,times[1:])),'Unordered launch ledger')
    index=names.index(folder.name)
    require(hashlib.sha256((folder/'spec.json').read_bytes()).hexdigest()==specs[index],
            'Launch debit spec mismatch')
    require(wall['launch_us']<=times[index]<min(wall['ended_us'],wall['marker_us']),
            'Debit outside controller window')
    if index+1<len(entries):
        require(times[index+1]-max(wall['ended_us'],wall['marker_us'])>=180*US,
                'Next launch debit violates cooldown')
    return dict(ordinal=index+1,at_us=times[index],spec_sha256=specs[index])
