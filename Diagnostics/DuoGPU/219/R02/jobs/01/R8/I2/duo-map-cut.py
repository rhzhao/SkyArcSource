#!/usr/bin/env python3
"""A-only, read-only map diagnostic. Cold entry or same-process cut after live flight."""
import argparse
import csv
import hashlib
import io
import json
import math
from pathlib import Path
import re
import runpy
import secrets
import subprocess
import sys
import time
import tempfile
import zlib

ROOT=Path(__file__).resolve().parent
N=runpy.run_path(str(ROOT/'duo-nora.py'))
require=N['require']
PREFIX='DuoMap219 '
STREAM={'stream','request','expand','upload','discard'}
KNOWN=STREAM|{'frame','complete','present','renderer','ready','load','shell','texture','skip',
              'invalid','notes','cut','end'}
STOPS={'observed','idle','missing','overflow','timeout','invalid','unsettled','unconfirmed'}
ENTRIES={'cold':'cold-map','flight':'flight-map'}
ERRORS=(OSError,KeyError,TypeError,ValueError,RuntimeError,OverflowError,IndexError,subprocess.SubprocessError)


def finite(x):
    return type(x) in (float,int) and math.isfinite(x)


def parse(text,run,final=True):
    events=[]
    errors=[]
    for flag in ('Duo219 stale','Duo219 unbound','Metal submission error','A1 scene error:',
                 'Terrain worker disconnected','Terrain worker unavailable','DuoMapFile219 error',
                 'Metal render target allocation failed'):
        if flag in text:
            errors.append('Console error: '+flag)
    # Physical LF only. A CR CR LF anomaly is retained as evidence, never
    # expanded into a spurious missing event or accepted as a clean run.
    def fields(items):
        obj=dict(items)
        require(len(obj)==len(items),'Duplicate event field')
        return obj
    def number(value):
        n=float(value)
        require(math.isfinite(n),'Nonfinite number')
        return n
    expected=0
    parts=text.split('\n')
    for i,line in enumerate(parts):
        if not line.startswith(PREFIX):
            if 'DuoMap219' in line and (final or i<len(parts)-1):
                errors.append('Broken event prefix')
            continue
        if i==len(parts)-1:
            if final:
                errors.append('Truncated last event')
            continue
        if '\r' in line.removesuffix('\r'):
            errors.append(f'Delimiter anomaly at physical line {i+1}')
        try:
            row=json.loads(line[len(PREFIX):],parse_constant=number,parse_float=number,object_pairs_hook=fields)
            require(type(row) is dict and row['run']==run and row['event'] in KNOWN
                    and finite(row['s']) and row['s']>0,'Foreign or malformed event')
            seq=row['seq']
            if type(seq) is not int or not 0<=seq<=4096:
                errors.append('Invalid event sequence')
            else:
                if seq!=expected:
                    errors.append(f'Event sequence gap or duplicate at {expected}, received {seq}')
                expected=max(expected,seq+1)
            if row['event']=='invalid':
                errors.append('Device rejected: '+str(row.get('reason')))
            if len(events)>4096:
                errors.append('Event overflow')
                break
            events.append(row)
        except ERRORS as err:
            errors.append('Invalid line: '+str(err))
    return events,errors


def lab_check(ready,phases):
    lab=ready['lab']
    require(lab['build_scope'] in ('legacy','strict') and re.fullmatch('[0-9a-f]{64}',lab['build_manifest']),
            'Missing R5 build binding')
    require(lab['table']=='on' and lab['schema']==1 and lab['requested']==lab['actual']=='A' and not lab['partial']
            and re.fullmatch('[0-9a-f]{16}',lab['resources']) and lab['seal_version']==2
            and all(k+'=true' in lab['rt'].split() for k in ('apple9','rt','rt_render','requested','active')),
            'Map requires active hardware RT, seal v2 and arm A')
    N['check_libraries'](lab,'A',1,True)
    require(lab['post']=='799513c3f15bac4a84bc4945ab5ab2f2aa2b573e6ee055007841c4dfada2e1e9',
            'Map post shader changed')
    required={'init','scene_build_start','scene_build_end','rt_gate','lib_hardware','lib_apple','content_digest'}
    require(required<={r['phase'] for r in phases} and all(finite(r['ms']) and r['ms']>=0
            for r in phases),'Missing or invalid load phase')
    for name in ('content_digest','scene_build_end'):
        stamps=[p['extra'].split() for p in phases if p['phase']==name]
        require(len(stamps)==1 and [v for v in stamps[0] if v.startswith('content=')]==['content='+lab['content']]
                and (name!='scene_build_end' or [v for v in stamps[0] if v.startswith('res=')]==['res='+lab['resources']]),
                'Missing or mixed mesh generation')
    for phase in phases:
        match=re.search(r'(?:^| )compile_ms=(\d+(?:\.\d+)?)',phase['extra'])
        phase['compile_ms']=float(match.group(1)) if match else None
    return lab


def analyze(meta,text):
    require(meta.get('protocol')==PROTOCOL and meta['schema']==2 and ENTRIES[meta['entry']]==meta['mode']
            and re.fullmatch('map-[A-Za-z0-9-]{1,44}',meta['run'])
            and type(meta['period']) is int and meta['period'] in (0,1)
            and type(meta['quality']) is int and meta['quality'] in (1,2)
            and type(meta['build']) is int and meta['build']>=220,'Wrong map identity')
    events,errors=parse(text,meta['run'])
    if not console_ok(meta):
        errors.append('Unconfirmed map console exit')
    if meta.get('error'):
        errors.append('Host error: '+str(meta['error']))
    def rows(kind):
        return [r for r in events if r['event']==kind]
    def one(kind):
        found=rows(kind)
        require(len(found)==1,'Missing or duplicate '+kind)
        return found[0]
    def note(ok,reason):
        if not ok:
            errors.append(reason)
    is_flight=meta['entry']=='flight'
    phases=[]
    lab={}
    start=ready=cut=None
    try:
        launch=one('renderer')
        start=launch['s']
        note(launch['entry']==meta['entry'] and launch['build']==meta['build'] and launch['seq']==0,
             'Wrong launch entry or build')
        transition=one('cut')
        cut=transition['s']
        note(transition['flight_frames']==(60 if is_flight else 0) and cut>=start,'Wrong cut')
        ready_record=one('ready')
        ready=ready_record['s']
        note(ready>=start and (ready<=cut if is_flight else cut<=ready),'Bad cut order')
        lab=ready_record['lab']
        detail=one('load')['detail']
        phases=detail['phases']
        require(detail['schema']==1 and detail['enabled'] is True,'Missing load trace')
        lab_check(ready_record,phases)
        end=one('end')
        note(end is events[-1] and type(end['reserved']) is int and end['reserved']==end['seq']
             and end['stop']==meta['stop'] and end['stop'] in ('idle','observed'),'Incomplete event export')
    except ERRORS as err:
        errors.append(str(err))
    by_kind={k:{} for k in ('frame','present','complete')}
    streams=[]
    startup=[]
    for row in events:
        k=row['event']
        try:
            if 'start_s' in row:
                require(finite(row['start_s']) and (start or 0)<=row['start_s']<=row['s'],'Invalid event interval')
                row['cpu_event_ms']=(row['s']-row['start_s'])*1000
            if k in by_kind:
                key=(row['map'],row['serial'])
                require(type(key[0]) is bool and type(key[1]) is int and 1<=key[1]<=60
                        and key not in by_kind[k],'Duplicate or invalid frame/callback')
                by_kind[k][key]=row
            elif k in STREAM:
                row['scope']='map' if cut is not None and row.get('start_s',row['s'])>=cut else 'pre_cut'
                streams.append(row)
            elif k not in ('ready','load'):
                startup.append(row)
        except ERRORS as err:
            errors.append(str(err))
    frames=by_kind['frame']
    n=sum(k[0] for k in frames)
    expected=([(False,i) for i in range(1,61)] if is_flight else [])+[(True,i) for i in range(1,n+1)]
    note(n>0 and list(frames)==expected,'Missing or unordered map/flight submissions')
    note((n==60 and meta['stop']=='observed') or (0<n<60 and meta['stop']=='idle'),'Wrong terminal count')
    callbacks={key for key in frames if key[0] or key[1]==60}
    for k in ('complete','present'):
        note(set(by_kind[k])<=callbacks,'Unmatched '+k)
    maps=[]
    flights=[]
    gaps=[]
    zero=[]
    bad=[]
    prev=prev_submit=prev_gpu=0
    for (is_map,i),original in frames.items():
        row=dict(original)
        (maps if is_map else flights).append(row)
        try:
            q,p=meta['quality'],meta['period']
            lib=1 if is_map or q==2 else 2+p
            require(all(type(row[k]) is int for k in ('quality','period','library','w','h','out_w','out_h','camera','allocated_bytes'))
                    and (row['quality'],row['period'])==(q,p) and row['rt'] is True and row['preview'] is False
                    and row['library']==lib and (row['w'],row['h'],row['out_w'],row['out_h'])==N['SIZES'][q]
                    and row['fx'] is (q==1) and row['camera']==0,'Quality, RT, library or view changed')
            N['check_libraries'](lab,'A',lib,True)
            require(type(row['epoch']) is int and row['epoch']==row['seq']+1
                    and type(row['drawable_id']) is int and 0<=row['drawable_id']<2**64
                    and type(row['settle_epoch']) is int and
                    (row['settle_epoch']>0 and (i==1 or row['settle_epoch']>maps[-2]['settle_epoch'])
                     if is_map else row['settle_epoch']==0),'Wrong map generation')
            sub=row['submit_s']
            require(all(finite(row[k]) for k in ('x','y','z','encode_ms','drawable_ms','submit_s'))
                    and ready<=row['start_s']<=sub<=row['s'] and sub>prev_submit
                    and (row['start_s']>=cut if is_map else row['s']<=cut)
                    and type(row['streaming']) is bool
                    and all(type(row[k]) is int and row[k]>=0 for k in ('uploads','charged_bytes'))
                    and row['allocated_bytes']>0 and min(row['encode_ms'],row['drawable_ms'])>=0,
                    'Invalid submission or transition')
            prev_submit=sub
            require(type(row['vp']) is list and len(row['vp'])==16 and any(row['vp']) and all(finite(v) for v in row['vp']),'Invalid view matrix')
            if is_map:
                require(all(maps[0][k]==row[k] for k in ('x','y','z','vp')),'Unexpected map motion')
        except ERRORS as err:
            errors.append(f'Frame {is_map}/{i}: {err}')
        if (is_map,i) not in callbacks:
            continue
        done=by_kind['complete'].get((is_map,i))
        shown=by_kind['present'].get((is_map,i))
        row.update(present_seen=shown is not None,complete_seen=done is not None,displayed=False)
        key=('map' if is_map else 'flight')+'-'+str(i)
        if not done or not shown:
            gaps.append(key)
        if done:
            row.update({k:done.get(k) for k in ('gpu_start_s','gpu_end_s','status')})
        if shown:
            t=shown.get('present_s')
            row.update(present_s=t,displayed=finite(t) and t>0)
            if t==0:
                zero.append(key)
        try:
            for cb in (shown,done):
                if cb:
                    require(type(cb['epoch']) is int and cb['epoch']==row['epoch']
                            and cb['seq']>row['seq'] and 0<=cb['s']-row['submit_s']<5,
                            'Stale, late or premature callback')
            if done:
                a,b=done['gpu_start_s'],done['gpu_end_s']
                require(finite(a) and finite(b) and type(done['status']) is int and done['status']==4 and row['submit_s']<=a<b<=done['s']
                        and prev_gpu<a,'Bad GPU completion')
                prev_gpu=a
            if shown:
                row['present_cb_s']=shown['s']
                row['present_callback_before_gpu_end']=shown['s']<done['gpu_end_s'] if done else None
                require(type(shown['drawable_id']) is int and shown['drawable_id']==row['drawable_id']
                        and type(shown['settle_epoch']) is int and shown['settle_epoch']==row['settle_epoch']
                        and finite(t) and t<=shown['s'] and t>prev and t>row['submit_s'] and (not done or t>=done['gpu_end_s']),
                        'Zero or unordered presentation')
                prev=t
        except ERRORS as err:
            bad.append(key)
            errors.append(key+': '+str(err))
    samples=[]
    failures=[]
    for row in streams:
        try:
            k=row['event']
            if k=='stream':
                missing=row['missing']
                require(isinstance(missing,list) and len(set(missing))==len(missing)
                        and all(type(i) is int and 0<=i<2304 for i in missing)
                        and row['stopped'] is False and row['settle'] is False
                        and all(type(row[a]) is int and row[a]>=0 for a in
                                ('jobs','wanted','active','uploads','charged_bytes','resident_bytes'))
                        and len(missing)<=row['wanted']<=168 and row['active']<=168
                        and row['pending'] is bool(row['jobs'] or missing),'Malformed stream snapshot')
                row['missing_count']=len(missing)
                row['during_draw']=next((r['serial'] for r in maps
                    if r['start_s']<=row['start_s']<=r['submit_s']),None)
                if row['scope']=='map':
                    samples.append(row)
            else:
                require(type(row['tile']) is int and 0<=row['tile']<2304,'Invalid tile')
                if k=='discard':
                    require(row['reason'] in ('outside_plan','empty','resident','slots','budget')
                            and row['charged_bytes']>=0,'Unknown tile disposition')
                if k in ('expand','upload'):
                    require(row['charged_bytes']>=0 and 'cpu_event_ms' in row,'Invalid mesh interval')
                if k=='upload' and row['ok'] is not True:
                    failures.append(row['tile'])
        except ERRORS as err:
            errors.append(str(err))
    settled=bool(samples) and not samples[-1]['pending']
    note(settled and not failures,'Unsettled, failed or missing stream')
    handoff_confirmed=False
    try:
        last_map=maps[-1]
        stale=any(r['event'] in STREAM|{'cut','skip'} and r['seq']>samples[-1]['seq'] for r in events)
        require(settled and not stale and last_map['streaming'] is False and
                samples[-1]['seq']<last_map['seq'] and samples[-1]['s']<=last_map['submit_s'],'Stale or non-static terminal capture')
        expected_state=dict(schema=2,map_frames=n,final_epoch=last_map['epoch'],
                            settle_epoch=last_map['settle_epoch'],settled=True,confirmed=True,
                            gpu_callbacks=len(callbacks),present_callbacks=len(callbacks),zero_present=0)
        require(canonical(one('end')['handoff'])==canonical(expected_state),'No terminal presentation proof')
        handoff_confirmed=not (zero or gaps or bad)
    except ERRORS as err:
        errors.append('Unconfirmed map handoff: '+str(err))
    notes=rows('notes')
    note([r.get('phase') for r in notes] in (['absent'],['read','decode'])
         and all(r.get('ok') is True and 'cpu_event_ms' in r for r in notes),'Missing or failed notes I/O')
    note(bool(rows('texture')) and all(r.get('bytes',0)>0 and 'cpu_event_ms' in r for r in rows('texture')),
         'Missing texture uploads')
    if gaps:
        errors.append('Missing callbacks')
    first=maps[0].get('present_s') if maps and maps[0].get('displayed') else None
    last=flights[-1].get('present_s') if flights and flights[-1].get('displayed') else None
    def elapsed(a,b):
        return (b-a)*1000 if finite(a) and finite(b) else None
    def cost(phase):
        return next((r.get('cpu_event_ms') for r in notes if r.get('phase')==phase),None)
    pose={k:maps[0].get(k) for k in ('x','y','z','camera','vp')} if maps else None
    result=dict(run=meta['run'],build=meta['build'],event_count=len(events),
        handoff_confirmed=handoff_confirmed and not errors,unit_digest=meta.get('unit_digest'),
        end_records=rows('end'),invalid_records=rows('invalid'),period=meta['period'],quality=meta['quality'],
        map_pose=pose,notes_io=[[r.get('phase'),r.get('bytes')] for r in notes],
        skip_drawable=sum(r.get('reason')=='drawable' for r in rows('skip')),
        skip_in_flight=sum(r.get('reason')=='in_flight' for r in rows('skip')),
        discarded_tiles=sum(r['event']=='discard' and r['scope']=='map' for r in streams),
        entry=meta['entry'],stop=meta['stop'],status='incomplete' if errors else 'complete' if n==60 else 'settled_short',
        errors=errors,flight_eligible=False,flight_frames=len(flights),frames=n,missing_frames=60-n,
        callback_gaps=gaps,bad_frames=bad,zero_present=zero,stream_settled=settled,upload_failures=failures,
        renderer_to_ready_ms=elapsed(start,ready),renderer_to_first_present_ms=elapsed(start,first),
        cut_to_first_present_ms=elapsed(cut,first),flight_to_map_present_ms=elapsed(last,first),
        stream_advances=len(samples),uploads=sum(r['uploads'] for r in samples),
        charged_bytes=sum(r['charged_bytes'] for r in samples),
        peak_missing=max((len(r['missing']) for r in samples),default=None),
        peak_resident_bytes=max((r['resident_bytes'] for r in samples),default=None),
        read_ms=cost('read'),decode_ms=cost('decode'),source='MapNotes.json only. Embedded assets have no separate file I/O.',
        log_sha256=hashlib.sha256(text.encode()).hexdigest())
    if events and 'launch' in events[0]:
        result['launch']=events[0]['launch']
    result['console']=meta.get('console')
    return result,{'first60.csv':maps,'flight.csv':flights,'stream.csv':streams,'load.csv':phases,
                   'startup.csv':startup},lab


def encode(result,tables,lab):
    files={}
    for name,rows in tables.items():
        fields=list(dict.fromkeys(k for row in rows for k in row))
        buf=io.StringIO(newline='')
        writer=csv.DictWriter(buf,fields,lineterminator='\n')
        writer.writeheader()
        for row in rows:
            writer.writerow({k:json.dumps(v,allow_nan=False) if isinstance(v,(list,dict)) else v for k,v in row.items()})
        files[name]=buf.getvalue().encode()
    for name,value in [('libraries.json',lab),('metrics.json',result)]:
        files[name]=json.dumps(value,indent=2,allow_nan=False).encode()
    return files


def save(dest,name,data):
    # No fixed .part name, and never remove a different writer's temporary.
    with tempfile.NamedTemporaryFile(dir=dest,prefix='.'+name+'.',suffix='.part',delete=False) as f:
        tmp=Path(f.name)
        try:
            f.write(data)
            f.close()
            tmp.replace(dest/name)
        finally:
            tmp.unlink(missing_ok=True)


PROTOCOL='map219-r5'
RAW='map219.jsonl'
COMMIT='map219.commit.json'
ROOT_FILES={'run.json','launch.log','events.jsonl','first60.csv','flight.csv','load.csv',
            'stream.csv','startup.csv','libraries.json','metrics.json'}


def plain(path):
    require(path.is_file() and path.resolve(strict=True)==path.absolute() and path.stat().st_nlink==1
            and path.stat().st_size<=16*1024*1024,'Missing, unsafe or oversized '+path.name)
    return path.read_bytes()


def unique(raw):
    def fields(items):
        result=dict(items)
        require(len(items)==len(result),'Duplicate receipt field')
        return result
    result=json.loads(raw.decode('utf8'),object_pairs_hook=fields)
    require(type(result) is dict,'Invalid object')
    return result


def canonical(value):
    return json.dumps(value,sort_keys=True,allow_nan=False,separators=(',',':'))


def pull_pair(device,meta,dest):
    # Only the existing diagnostic collector calls this, after its end record.
    run=meta['run']
    require(re.fullmatch('map-[A-Za-z0-9-]{1,44}',run) and meta['protocol']==PROTOCOL,
            'Invalid diagnostic label')
    target=dest/'device'
    require(not target.exists() and not target.is_symlink(),'Reused destination')
    subprocess.run(['xcrun','devicectl','device','copy','from','--device',device,
                    '--domain-type','appDataContainer','--domain-identifier',N['BUNDLE'],
                    '--source',f'Documents/SkyTrials/{run}','--destination',str(target),
                    '--timeout','90'],check=True)


def pair_folder(dest,meta):
    """Select exactly one unmodified transfer layout, before reading any child."""
    run=meta['run']
    root=dest/'device'
    require(meta.get('protocol')==PROTOCOL and re.fullmatch('[0-9a-f]{64}',meta['unit_digest'])
            and re.fullmatch('map-[A-Za-z0-9-]{1,44}',run) and root.is_dir()
            and root.resolve(strict=True)==root.absolute(),'Wrong protocol, label or linked transfer')
    names={p.name for p in root.iterdir()}
    if names=={run}:
        root=root/run
        require(root.is_dir() and not root.is_symlink(),'Missing or linked run subdirectory')
        names={p.name for p in root.iterdir()}
    require(names=={RAW,COMMIT},'Ambiguous or incomplete map file set')
    return root


def check_pair(dest,meta):
    folder=pair_folder(dest,meta)
    body=plain(folder/RAW)
    marker=unique(plain(folder/COMMIT))
    require(body.endswith(b'\n') and b'\r' not in body and 1<=body.count(b'\n')<=4097,'Broken file framing')
    lines=body[:-1].split(b'\n')
    events=[unique(row) for row in lines]
    end=events[-1]
    require(all(type(e) is dict for e in events) and end['event']=='end' and end['stop']==meta['stop'] and end['stop'] in STOPS
            and end['handoff']['schema']==2 and sum(x['event']=='end' for x in events)==1
            and all(e['run']==meta['run'] and type(e['seq']) is int and e['seq']==i
                    and e['event'] in KNOWN and finite(e['s']) and 0<e['s']<=end['s']
                    for i,e in enumerate(events))
            and type(end['reserved']) is int and end['reserved']==len(lines)-1,'Wrong run or record order')
    required=dict(schema=2,run=meta['run'],build=meta['build'],entry=meta['entry'],bytes=len(body),
                  lines=len(lines),crc32=f'{zlib.crc32(body):08x}',stop=end['stop'],reserved=end['reserved'])
    if any('launch' in e or any(k.startswith('cause_') for k in e) for e in events):
        launch=events[0].get('launch')
        require(isinstance(launch,str) and re.fullmatch('[0-9a-f]{32}',launch) and int(launch,16)>0
                and all(e.get('launch')==launch for e in events),'Mixed or missing launch')
        required.update(schema=3,launch=launch)
    require(canonical(marker)==canonical(required),'Invalid map file commitment')
    console=plain(dest/'launch.log')
    require(terminal(console.decode(errors='replace'),meta['run'])==end['stop']
            and meta['console']['end']==end['stop'],'Unbound device stop')
    wire=[s[len(PREFIX):].removesuffix(b'\r') for s in console.split(b'\n')[:-1] if s.startswith(PREFIX.encode())]
    require(lines==wire and not console.split(b'\n')[-1].startswith(PREFIX.encode()),'Map file and console differ')
    return marker


def closure(dest,meta,closed):
    require(dest.resolve(strict=True)==dest.absolute() and not dest.is_symlink(),'Linked archive')
    names=ROOT_FILES|{'device'}|({'complete.json'} if closed else set())
    require({p.name for p in dest.iterdir()}==names,'Unexpected or absent map file')
    check_pair(dest,meta)
    subset={str((pair_folder(dest,meta)/name).relative_to(dest)) for name in (RAW,COMMIT)}
    hashes={k:hashlib.sha256(plain(dest/k)).hexdigest() for k in sorted(ROOT_FILES|subset)}
    return dict(protocol=PROTOCOL,run=meta['run'],hashes=hashes)


def seal_result(dest,meta):
    receipt=closure(dest,meta,False)
    save(dest,'complete.json',json.dumps(receipt,indent=2).encode())


def write_results(dest,result,tables,lab):
    _,files=replay(dest,json.loads((dest/'run.json').read_text()))
    require(encode(result,tables,lab)=={k:v for k,v in files.items() if k!='events.jsonl'},
            'Map export changed since analysis')
    for name in sorted(files,key=lambda n:n=='metrics.json'):
        save(dest,name,files[name])
    seal_result(dest,json.loads((dest/'run.json').read_text()))


def launch_args(device,meta):
    entry='--fly' if meta['entry']=='flight' else '--map'
    return ['xcrun','devicectl','device','process','launch','--device',device,'--terminate-existing',
            '--console','--timeout','210',N['BUNDLE'],'--',entry,'--map-cut219','--diag219','load',
            '--period',str(meta['period']),'--quality',str(meta['quality']),'--run',meta['run']]


def terminal(text,run):
    """Return only an unambiguous device end, independently of host errors."""
    if '"end"' not in text:
        return None
    # Only LF commits a record. A second, partial protocol line may be
    # another end. Never let a prior poll's stop override the final bytes.
    lines=text.split('\n')
    if 'DuoMap219' in lines[-1]:
        return None
    found=None
    for line in lines[:-1]:
        if not line.startswith(PREFIX):
            if 'DuoMap219' in line:
                return None
            continue
        if found is not None or '\r' in line.removesuffix('\r'):
            return None
        try:
            row=unique(line[len(PREFIX):].encode())
            if row.get('event')!='end':
                continue
            stop=row['stop']
            if not (row['run']==run and type(row['seq']) is int and 0<=row['seq']<=4096
                    and type(row['reserved']) is int and row['reserved']==row['seq']
                    and finite(row['s']) and row['s']>0 and type(stop) is str and stop in STOPS):
                return None
            found=stop
        except ERRORS:
            return None
    return found


def console_ok(meta):
    info=meta.get('console')
    return (type(info) is dict and set(info)=={'end','exit_code','detached'}
            and info['end']==meta.get('stop') and info['end'] in STOPS
            and type(info['exit_code']) is int and info['exit_code']==0
            and type(info['detached']) is bool)


def record(device,meta,dest):
    log=dest/'launch.log'
    info=meta['console']=dict(end=None,exit_code=None,detached=False)
    def observe():
        text=log.read_bytes().decode(errors='replace')
        stop=terminal(text,meta['run'])
        info['end']=stop
        return text,stop
    with log.open('xb') as f:
        proc=subprocess.Popen(launch_args(device,meta),stdout=f,stderr=subprocess.STDOUT)
        try:
            overall=time.monotonic()+180
            tail=None
            while True:
                now=time.monotonic()
                text,stop=observe()
                if stop is not None:
                    break
                status=proc.poll()
                if status is not None:
                    # Bytes can land between the read and observing process exit.
                    info['exit_code']=status
                    _,stop=observe()
                    if stop is None:
                        raise RuntimeError('Map console exited without end')
                    break
                if '"end"' in text:
                    # Two complete terminal rows cannot become unique by waiting.
                    seen,_=parse(text,meta['run'],False)
                    require(sum(e['event']=='end' for e in seen)<2,'Duplicate map end')
                if tail is None and '"event":"invalid"' in text:
                    if any(e['event']=='invalid' for e in parse(text,meta['run'],False)[0]):
                        tail=now+5
                if tail is not None and now>=tail:
                    raise TimeoutError('Missing end after device error')
                if now>=overall:
                    raise TimeoutError('Map host timeout')
                time.sleep(.25)
        finally:
            if info['exit_code'] is None:
                info['exit_code']=proc.poll()
            if info['exit_code'] is None:
                info['detached']=True
                proc.terminate()
                info['exit_code']=proc.wait(timeout=15)
    # Never turn a nonzero or unknown exit into a positive verdict. Preserve
    # the original device stop for the independent file pair, even on failure.
    _,final_stop=observe()
    require(stop is not None and final_stop==stop,'Missing or conflicting final device end')
    return final_stop


def replay(dest,meta):
    require((dest/'launch.log').is_file() and not (dest/'launch.log').is_symlink(),'Missing or linked log')
    text=(dest/'launch.log').read_bytes().decode(errors='replace')
    try:
        result,tables,lab=analyze(meta,text)
        data=encode(result,tables,lab)
    except ERRORS as exc:
        result=dict(run=meta['run'],status='incomplete',flight_eligible=False,errors=[str(exc)],
                    stop=meta.get('stop'),console=meta.get('console'),handoff_confirmed=False,
                    log_sha256=hashlib.sha256(text.encode()).hexdigest())
        events,_=parse(text,meta['run'])
        tables={'first60.csv':[],'flight.csv':[],'stream.csv':[],'load.csv':[],'startup.csv':[]}
        for row in events:
            k=row['event']
            name=('first60.csv' if row.get('map') else 'flight.csv') if k=='frame' else (
                'stream.csv' if k in STREAM else 'startup.csv')
            tables[name].append(row)
        data=encode(result,tables,{})
    # Retain every parsed callback, including orphan, duplicate and late rows.
    # launch.log remains the byte authority even for a broken last record.
    events,_=parse(text,meta['run'])
    data['events.jsonl']=b''.join((json.dumps(e,ensure_ascii=True,allow_nan=False)+'\n').encode()
                                  for e in events)
    return result,data


def collect(helpers,device,udid,meta,dest):
    def manifest():
        save(dest,'run.json',json.dumps(meta,indent=2).encode())
    try:
        require(isinstance(udid,str) and udid,'Missing unit binding')
        meta.pop('console',None)
        meta['protocol']=PROTOCOL
        meta['unit_digest']=hashlib.sha256(('map219/'+udid).encode()).hexdigest()
        manifest()
        meta['stop']=record(device,meta,dest)
        received=terminal(plain(dest/'launch.log').decode(errors='replace'),meta['run'])
        meta['console']['end']=received
        require(received is not None and received==meta['stop'],'Missing or inconsistent terminal receipt')
        manifest()  # Publish the actual end and console state before any copy.
        pull_pair(device,meta,dest)
        check_pair(dest,meta)
        require(helpers['duo']()==(device,udid) and int(helpers['device_build'](device))==meta['build'],
                'Device or Build changed')
    except (*ERRORS,KeyboardInterrupt) as err:
        # A failed copy or a changed logger must never rewrite the device verdict.
        observed=None
        try:
            observed=terminal(plain(dest/'launch.log').decode(errors='replace'),meta['run'])
        except ERRORS:
            pass
        if 'console' in meta:
            meta['console']['end']=observed
        meta.update(stop=observed,error=str(err) or type(err).__name__)
    finally:
        try:
            manifest()
        except OSError as exc:
            if 'error' in meta:
                raise OSError(str(meta['error'])+'; final manifest: '+str(exc)) from exc
            raise
    if not (dest/'launch.log').exists():
        (dest/'launch.log').touch(exist_ok=False)
    result,files=replay(dest,meta)
    # Publish the summary last. If a table fails, continue retaining other
    # evidence, close the manifest as invalid, and never publish a green result.
    failures=[]
    for name,content in files.items():
        if name=='metrics.json':
            continue
        try:
            save(dest,name,content)
        except OSError as exc:
            failures.append(name+': '+str(exc))
    if failures:
        meta.update(error=' | '.join(([meta['error']] if 'error' in meta else [])+failures))
        manifest()
        result,files=replay(dest,meta)
    try:
        save(dest,'metrics.json',files['metrics.json'])
        if not failures and 'error' not in meta:
            seal_result(dest,meta)
    except ERRORS as exc:
        meta.update(error=str(meta.get('error',''))+' metrics.json: '+str(exc))
        manifest()
        raise
    return result


def offline(dest,**expected):
    require(not dest.is_symlink() and (dest/'run.json').is_file() and not (dest/'run.json').is_symlink(),
            'Missing or linked run.json')
    stamp=plain(dest/'complete.json')
    meta=unique(plain(dest/'run.json'))
    require(canonical(unique(stamp))==canonical(closure(dest,meta,True)),'Unsealed or altered map files')
    for k,v in expected.items():
        require(v in (None,meta[k]),'Wrong '+k)
    result,files=replay(dest,meta)
    for name,data in files.items():
        path=dest/name
        require(path.is_file() and not path.is_symlink() and path.read_bytes()==data,
                'Missing or altered map export '+name)
    require(plain(dest/'complete.json')==stamp,'Archive changed')
    return result


def pair(flight,cold,**expected):
    require(flight!=cold,'Two different runs required')
    first=offline(flight,entry='flight',**expected)
    other=offline(cold,entry='cold',**expected)
    require(first['status']!='incomplete' and other['status']!='incomplete'
            and first['run']!=other['run'],'Invalid or reused control')
    if 'launch' in first or 'launch' in other:
        require('launch' in first and 'launch' in other and first['launch']!=other['launch'],
                'Reused launch or mixed map protocols')
    require(re.fullmatch('[a-f0-9]{64}',first.get('unit_digest') or '') and
            first['unit_digest']==other.get('unit_digest'),'Different or unbound unit')
    require(all(first[k]==other[k] for k in ('build','period','quality','map_pose','notes_io')),
            'Different build, view, notes input size, period or quality')
    require((flight/'libraries.json').read_bytes()==(cold/'libraries.json').read_bytes(),
            'Different hardware, library or resource snapshot')
    return dict(status='paired',flight_eligible=False,full60=first['frames']==other['frames']==60,
                flight=first,cold=other)


def main():
    parser=argparse.ArgumentParser(description=__doc__,allow_abbrev=False)
    how=parser.add_mutually_exclusive_group(required=True)
    how.add_argument('--offline',type=Path)
    how.add_argument('--output',type=Path)
    parser.add_argument('--build',type=int)
    parser.add_argument('--control',type=Path,metavar='COLD_RUN')
    parser.add_argument('--entry',choices=ENTRIES)
    parser.add_argument('--period',type=int,choices=(0,1))
    parser.add_argument('--quality',type=int,choices=(1,2))
    opts=parser.parse_args()
    if opts.control:
        if not opts.offline or opts.entry=='cold':
            parser.error('--control requires --offline FLIGHT_RUN')
        result=pair(opts.offline,opts.control,build=opts.build,period=opts.period,quality=opts.quality)
    elif opts.offline:
        result=offline(opts.offline,entry=opts.entry,build=opts.build,period=opts.period,quality=opts.quality)
    else:
        helpers=N['device_helpers']()
        device,udid=helpers['duo']()
        build=int(helpers['device_build'](device) or 0)
        require(build>=220 and opts.build in (None,build),'Wrong installed diagnostic Build')
        entry=opts.entry or 'cold'
        meta=dict(run='map-'+secrets.token_hex(8),schema=2,entry=entry,mode=ENTRIES[entry],quality=opts.quality or 1,
                  period=1 if opts.period is None else opts.period,build=build,stop='pending')
        dest=opts.output.resolve()/meta['run']
        dest.mkdir(parents=True,exist_ok=False)
        print(dest,flush=True)
        result=collect(helpers,device,udid,meta,dest)
    print(json.dumps(result,indent=2,allow_nan=False))
    if result['status']=='incomplete':
        sys.exit('Map diagnostic incomplete, raw events retained.')


if __name__=='__main__':
    try:
        main()
    except ERRORS as err:
        sys.exit('Invalid map diagnostic: '+str(err))
