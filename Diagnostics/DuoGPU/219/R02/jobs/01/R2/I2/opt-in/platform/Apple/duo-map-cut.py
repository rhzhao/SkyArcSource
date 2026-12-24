#!/usr/bin/env python3
"""Cold --map entry only, in a separate R2 diagnostic clone. No flight or meter.
The app is demand-driven. Missing callbacks and short frame sequences stay explicit.
"""
import argparse
import csv
import hashlib
import json
import math
from pathlib import Path
import re
import runpy
import secrets
import subprocess
import sys
import time

ROOT=Path(__file__).resolve().parent
N=runpy.run_path(str(ROOT/'duo-nora.py'))
require=N['require']
PREFIX='DuoMap219 '
STREAM=('stream','request','expand','upload')
KNOWN=set(STREAM)|{'frame','complete','present','renderer','ready','load','shell','texture','skip','invalid'}


def parse(text,run):
    require('Duo219 stale' not in text and 'Metal submission error' not in text,'Stale or failed submission')
    records=[]
    for line in text.splitlines():
        if not line.startswith(PREFIX):
            continue
        row=json.loads(line[len(PREFIX):])
        require(row['run']==run and row['event'] in KNOWN and math.isfinite(row['s'])
                and row['s']>0,'Different launch or invalid diagnostic event')
        require(row['event']!='invalid','Diagnostic aborted: '+str(row.get('reason')))
        records.append(row)
    return records


def analyze(meta,text):
    require(meta['schema']==1 and meta['mode']=='cold-map' and re.fullmatch('map-[A-Za-z0-9-]{1,44}',meta['run'])
            and meta['period'] in (0,1) and meta['quality'] in (1,2) and meta['build']>=220,
            'Wrong map identity')
    events=parse(text,meta['run'])
    def one(kind):
        rows=[r for r in events if r['event']==kind]
        require(len(rows)==1,'Missing or duplicate '+kind)
        return rows[0]
    start=one('renderer')['s']
    ready=one('ready')
    lab=ready['lab']
    require(lab['schema']==1 and lab['requested']=='A' and lab['actual']=='A' and not lab['partial']
            and re.fullmatch('[0-9a-f]{16}',lab['resources']) and ready['s']>=start,
            'Map must use unmodified A')
    N['check_libraries'](lab,'A',1,True)
    require(lab['post']=='799513c3f15bac4a84bc4945ab5ab2f2aa2b573e6ee055007841c4dfada2e1e9',
            'Map post shader changed')
    detail=one('load')['detail']
    require(detail['enabled'] is True and detail['schema']==1,'Missing C03 load trace')
    phases=detail['phases']
    required={'init','scene_build_start','scene_build_end','rt_gate','lib_hardware','lib_apple'}
    require(required<={r['phase'] for r in phases} and all(math.isfinite(r['ms']) and r['ms']>=0
            for r in phases),'Missing or invalid load phase')
    for phase in phases:
        match=re.search(r'(?:^| )compile_ms=(\d+(?:\.\d+)?)',phase['extra'])
        phase['compile_ms']=float(match.group(1)) if match else None
    by_kind={kind:{} for kind in ('frame','complete','present')}
    streaming=[]
    startup=[]
    for row in events:
        k=row['event']
        if 'start_s' in row:
            require(start<=row['start_s']<=row['s'],'Invalid map event interval')
            row['cpu_event_ms']=(row['s']-row['start_s'])*1000
        if k in by_kind:
            i=row['serial']
            require(type(i) is int and 1<=i<=60 and i not in by_kind[k],'Bad sequence or duplicate callback')
            by_kind[k][i]=row
        elif k in STREAM:
            streaming.append(row)
        elif k!='load' and k!='ready':
            startup.append(row)
    frames=by_kind['frame']
    require(frames and sorted(frames)==list(range(1,len(frames)+1))
            and set(by_kind['complete'])<=set(frames) and set(by_kind['present'])<=set(frames),
            'Missing map frame or unmatched callback')
    rows=[]
    gaps=[]
    prev=prev_submit=0
    for i in sorted(frames):
        row=dict(frames[i])
        require((row['quality'],row['period'])==(meta['quality'],meta['period'])
                and row['rt'] is True and row['preview'] is False and row['library']==1
                and (row['w'],row['h'],row['out_w'],row['out_h'])==N['SIZES'][row['quality']]
                and row['fx'] is (row['quality']==1),'Map RT, library, period, size or FX changed')
        require(ready['s']<=row['start_s']<=row['submit_s']<=row['s'] and row['submit_s']>prev_submit
                and row['allocated_bytes']>0 and min(row['encode_ms'],row['drawable_ms'])>=0,
                'Invalid map submission')
        prev_submit=row['submit_s']
        done=by_kind['complete'].get(i)
        shown=by_kind['present'].get(i)
        if done:
            require(done['status']==4 and row['submit_s']<=done['gpu_start_s']<done['gpu_end_s'],
                    'Failed or invalid map GPU completion')
            row.update({k:done[k] for k in ('gpu_start_s','gpu_end_s','status')})
        if shown:
            t=shown['present_s']
            require(t>prev and t>row['submit_s'] and (not done or t>=done['gpu_end_s']),
                    'Invalid map display time')
            row['present_s']=prev=t
        if not done or not shown:
            gaps.append(i)
        rows.append(row)
    samples=[r for r in streaming if r['event']=='stream']
    require(samples and all(not r['stopped'] and not r['settle'] and r['jobs']>=0 and
                r['wanted']>=len(r['missing']) and r['resident_bytes']>=0 for r in samples),
            'Stopped stream, forced settling, or missing observations')
    for event in samples:
        event['missing_count']=len(event['missing'])
        event['during_draw']=next((r['serial'] for r in rows
                     if r['start_s']<=event['start_s']<=r['submit_s']),None)
    failed=[r['tile'] for r in streaming if r['event']=='upload' and not r['ok']]
    last=samples[-1]
    settled=not last['pending'] and not last['missing'] and last['jobs']==0
    status='complete' if len(rows)==60 else 'settled_short'
    if failed or gaps or not settled or meta['stop'] not in ('idle','observed'):
        status='incomplete'
    first=rows[0].get('present_s')
    result=dict(run=meta['run'],build=meta['build'],period=meta['period'],quality=meta['quality'],
                status=status,flight_eligible=False,frames=len(rows),missing_frames=60-len(rows),
                callback_gaps=gaps,stream_settled=settled,upload_failures=failed,
                renderer_to_ready_ms=(ready['s']-start)*1000,
                renderer_to_first_present_ms=(first-start)*1000 if first else None,
                stream_advances=len(samples),uploads=sum(s['uploads'] for s in samples),
                charged_bytes=sum(s['charged_bytes'] for s in samples),
                peak_missing=max(len(s['missing']) for s in samples),
                peak_resident_bytes=max(s['resident_bytes'] for s in samples),read_ms=None,decode_ms=None,
                source='embedded inputs and procedural mesh expansion, no separate file read/decode hooks',
                log_sha256=hashlib.sha256(text.encode()).hexdigest())
    return result,{'first60.csv':rows,'stream.csv':streaming,'load.csv':phases,'startup.csv':startup},lab


def write_results(dest,result,tables,lab):
    for name,rows in tables.items():
        fields=list(dict.fromkeys(k for row in rows for k in row))
        with (dest/name).open('x',newline='') as f:
            w=csv.DictWriter(f,fields)
            w.writeheader()
            for row in rows:
                w.writerow({k:json.dumps(v) if isinstance(v,(list,dict)) else v for k,v in row.items()})
    (dest/'libraries.json').write_text(json.dumps(lab,indent=2))
    (dest/'metrics.json').write_text(json.dumps(result,indent=2,allow_nan=False))


def launch_args(device,meta):
    return ['xcrun','devicectl','device','process','launch','--device',device,'--terminate-existing',
            '--console','--timeout','210',N['BUNDLE'],'--','--map','--map-cut219','--diag219','load',
            '--period',str(meta['period']),'--quality',str(meta['quality']),'--run',meta['run']]


def record(device,meta,dest):
    # The only clock here guards the connection, never a reported duration.
    log=dest/'launch.log'
    with log.open('xb') as f:
        proc=subprocess.Popen(launch_args(device,meta),stdout=f,stderr=subprocess.STDOUT)
        try:
            limit=time.monotonic()+180
            previous=-1
            quiet=0
            while time.monotonic()<limit:
                text=log.read_text(errors='replace')
                size=text.count(PREFIX)
                quiet=quiet+1 if previous==size else 0
                previous=size
                if proc.poll() is not None:
                    return 'console-exit'
                if quiet>=5 and size:
                    events=parse(text,meta['run'])
                    streams=[r for r in events if r['event']=='stream']
                    frames=[r for r in events if r['event']=='frame']
                    if frames and streams and not streams[-1]['pending']:
                        return 'observed' if len(frames)==60 else 'idle'
                time.sleep(.5)
            return 'timeout'
        finally:
            if proc.poll() is None:
                proc.terminate()
                proc.wait(timeout=15)


def main():
    parser=argparse.ArgumentParser(description=__doc__,allow_abbrev=False)
    how=parser.add_mutually_exclusive_group(required=True)
    how.add_argument('--offline',type=Path)
    how.add_argument('--output',type=Path)
    parser.add_argument('--build',type=int)
    parser.add_argument('--period',type=int,choices=(0,1))
    parser.add_argument('--quality',type=int,choices=(1,2))
    opts=parser.parse_args()
    if opts.offline:
        dest=opts.offline
        meta=json.loads((dest/'run.json').read_text())
        for k in ('period','quality','build'):
            require(getattr(opts,k) in (None,meta[k]),'Wrong '+k)
    else:
        helpers=N['device_helpers']()
        device,udid=helpers['duo']()
        build=int(helpers['device_build'](device) or 0)
        require(build>=220 and opts.build in (None,build),'Wrong installed diagnostic Build')
        meta=dict(run='map-'+secrets.token_hex(8),schema=1,mode='cold-map',quality=opts.quality or 1,
                  period=1 if opts.period is None else opts.period,build=build,stop='pending')
        dest=opts.output.resolve()/meta['run']
        dest.mkdir(parents=True,exist_ok=False)
        print(dest,flush=True)
        (dest/'run.json').write_text(json.dumps(meta,indent=2))
        meta['stop']=record(device,meta,dest)
        require(helpers['duo']()==(device,udid) and int(helpers['device_build'](device))==build,
                'Device or Build changed')
        (dest/'run.json').write_text(json.dumps(meta,indent=2))
    result,tables,lab=analyze(meta,(dest/'launch.log').read_text(errors='replace'))
    if opts.offline:
        if (dest/'metrics.json').is_file():
            require(result==json.loads((dest/'metrics.json').read_text()),'Map summary mismatch')
    else:
        write_results(dest,result,tables,lab)
    print(json.dumps(result,indent=2,allow_nan=False))
    if result['status']=='incomplete':
        sys.exit('Map diagnostic incomplete, raw events retained.')


if __name__=='__main__':
    try:
        main()
    except (OSError,KeyError,TypeError,ValueError,RuntimeError,subprocess.SubprocessError) as err:
        sys.exit('Invalid map diagnostic: '+str(err))
