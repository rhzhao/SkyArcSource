#!/usr/bin/env python3
"""One authorized Nora flight on an already installed Duo. No installer.
Offline validation and metrics work on a run directory without a phone.
The markers partition a continuous trace; they never clip the sliding window.
"""
import argparse
from bisect import bisect_right
import csv
from datetime import datetime
from decimal import Decimal
import json
import hashlib
import re
import struct
import subprocess
import zlib
import math
from pathlib import Path
import runpy
import secrets
import statistics as stats
import sys
import time

ROOT = Path(__file__).resolve().parent
SHOTS = (150, 264, 429, 504, 549)
LABELS = ['01', '02', '03', '04', '05']
LEAD, N = 60, 630
MODES = ('nora', 'nora-photos', 'nora-stages')


def read(p):
    with p.open() as f:
        reader = csv.DictReader(f, strict=True)
        names = reader.fieldnames
        require(names and len(names) == len(set(names)), f'Invalid header {p}')
        records = list(reader)
        require(all(None not in row and None not in row.values() for row in records), f'Bad row in {p}')
        return records


def pct(xs, q):
    x = sorted(xs)
    pos = (len(x) - 1) * q
    j = int(pos)
    return round(x[j] + (pos - j) * (x[min(j + 1, len(x) - 1)] - x[j]), 5)


def summarize(rows):
    # Window (presentation i, presentation i + 1s], retaining cross-marker gaps.
    hz = 100_000_000  # flight.csv writes seconds to eight decimal places.
    if any(not all(math.isfinite(float(r[k])) for k in ('present_s','gpu_start_s','gpu_end_s'))
           or float(r['present_s']) <= 0
           or not (0 < float(r['gpu_start_s']) < float(r['gpu_end_s'])) for r in rows):
        raise ValueError('Missing GPU or display timestamps')
    times = [int(round(Decimal(str(r['present_s'])) * hz)) for r in rows]
    gaps = [1000 * (b - a) / hz for a, b in zip(times, times[1:])]
    if len(gaps) < 2 or min(gaps) <= 0:
        raise ValueError('Too few frames or non-monotone display timestamps')
    windows = [(bisect_right(times, t + hz) - i - 1, i)
               for i, t in enumerate(times) if t + hz <= times[-1]]
    worst = None
    if windows:
        frames, i = min(windows)
        following = i + frames + 1
        worst = dict(frames=frames, start_t=float(rows[i]['t']),
                     end_t=float(rows[i + frames]['t']), start_id=rows[i]['id'],
                     end_id=rows[i + frames]['id'],
                     start_serial=int(rows[i]['serial']), end_serial=int(rows[i+frames]['serial']),
                     serials=[int(r['serial']) for r in rows[i+1:i+frames+1]],
                     presentation_start=times[i]/hz, presentation_end=(times[i]+hz)/hz,
                     next_id=rows[following]['id'] if following < len(rows) else None,
                     next_t=float(rows[following]['t']) if following < len(rows) else None)
    return dict(frames=len(rows), fps=round(1000. / stats.mean(gaps), 3),
                p95_ms=pct(gaps, .95), p99_ms=pct(gaps, .99), worst_second=worst,
                longest_ms=round(max(gaps), 5),
                encoder95_ms=pct([float(r['encode_ms']) for r in rows], .95),
                heat=sorted(set(int(r['thermal']) for r in rows)),
                uploads=sum(int(r['uploads']) for r in rows),
                charged_bytes=sum(int(r['charged_bytes']) for r in rows),
                planar_frames=sum(int(r['planar']) for r in rows),
                streaming_frames=sum(int(r['streaming']) for r in rows),
                rejected=sum(int(r['skips']) for r in rows))


ARMS = ('A','VS','VO','V','G','GS','FS','F','F2','GP')
SIZES = {1:(1536,1081,2853,2007), 2:(2853,2007,2853,2007)}
BUNDLE = 'org.skyarc.flightlab'
# Official 218 A1 generated Metal sources. V arms use the same shaders.
LIBS = ('apple','hardware','daylight','clear_dusk','nocturnal','night')
BASE = {
    0:'37769e22b637b0afe00be6566babfbceb13417b427143fa99725c21021a989dd',
    4:'89ba634a6c14d253b61ef9b0f741c11b5828fc7e208fcf968ce16961d1956896',
    5:'231dfbd80d4627b0b204a730088411a581a7ce90c60ddecf2734d841c0dd6ce6',
    1:'20a0a8c643175b3644bca7d691c5c75bcd8a0a041e8ea80da849f91fe2e7f6d9',
    2:'390d1659a8f578c7ccb524aaf35a5ff3ec726028457f7ba1777967c6130d124d',
    3:'ddbc937ce4bf473ee8b5971ea0df4bdcb5b11adc4db4e1cc13719227d1892877',
}
WINDOWS = {'port':618, 'dome':860, 'lake':1430, 'east':1630, 'crest':1780, 'exit':1960}
# t, p, v, a, roll, pitch, pan. Independent check of the 218 Hermite route.
KNOTS = [
    (-2, (-825,534,-2490), (149,-18,-23), (3,-1,0), 0,14,0),
    (5, (304,371,-2703), (175,-27,-38), (6,-2,-4.3), -24,15.8,-3.2),
    (8.8, (1015,263,-2867), (199,-29,-45), (6,3,4.5), 31,13.6,2.15),
    (11.1, (1484,209,-2975), (210,-17,-48), (5,2,0), 10,12,1),
    (14.3, (2187,167.6,-3122), (227,-10,-47), (5,1,0), 1,10.65,1.5),
    (16.8, (2769,152.6,-3238), (241,15,-44), (2,33,1), 0,7.8,2.25),
    (18.3, (3123,207,-3300), (231,48,-40), (-3,0,2), 0,-1,0),
    (21, (3739,321,-3398), (226,34,-33), (-1,-4,2), 6,-1,0),
]


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def number(value):
    v = float(value)
    require(math.isfinite(v), 'Non-finite telemetry')
    return v


def pose(tick):
    t = tick / 120 - 2
    a,b = next((a,b) for a,b in zip(KNOTS,KNOTS[1:]) if a[0] <= t <= b[0])
    h = b[0]-a[0]
    u = (t-a[0])/h
    p,v = [],[]
    for j in range(3):
        c0,c1,c2 = a[1][j],h*a[2][j],.5*h*h*a[3][j]
        d,e,f = b[1][j]-c0-c1-c2,h*b[2][j]-c1-2*c2,h*h*b[3][j]-2*c2
        c3,c4,c5 = 10*d-4*e+.5*f,-15*d+7*e-f,6*d-3*e+.5*f
        p.append(c0+u*(c1+u*(c2+u*(c3+u*(c4+u*c5)))))
        v.append((c1+u*(2*c2+u*(3*c3+u*(4*c4+u*5*c5))))/h)
    s = u**3*(10+u*(-15+6*u))
    bank,pitch,pan = (x+s*(y-x) for x,y in zip(a[4:],b[4:]))
    yaw = math.atan2(v[0],-v[2])+math.radians(pan)
    r = 30.5*math.cos(math.radians(pitch))
    return dict(x=p[0],y=p[1],z=p[2],speed=math.hypot(*v),bank=bank,
                pitch=-pitch,yaw=math.degrees(yaw),cx=p[0]-r*math.sin(yaw),
                cy=p[1]+30.5*math.sin(math.radians(pitch)),cz=p[2]+r*math.cos(yaw))


def clock_pose(row,clock):
    # CSV stores 5 decimals, so a boundary can round to either 120 Hz tick.
    ticks = (clock+2)*120
    for tick in range(math.ceil(ticks-.501), math.floor(ticks+.501)+1):
        if all(abs(number(row[k])-v) <= (.006 if k in ('yaw','pitch','bank') else .002)
               for k,v in pose(tick).items()):
            return
    raise ValueError(f"Off route or camera at serial {row['serial']}")


def stage_trace(path, flight):
    by_frame = {}
    for counter in read(path/'stages.csv'):
        index = int(counter['repeat']) - 1
        require(0 <= index < len(flight) and counter['id']==flight[index]['id'], 'Bad stage frame')
        slot = by_frame.setdefault(index,{})
        name = counter['stage']
        require(name and name not in slot, 'Duplicate or empty counter')
        require(all(number(counter[k])>=0 for k in ('v_ms','f_ms','v_start_ms','f_start_ms')),
                'Invalid stage time')
        slot[name] = float(counter['f_ms'])
    for i,row in enumerate(flight):
        slot = by_frame.get(i,{})
        require({'Survey and flight','Composite'} <= slot.keys() and
                ('Planar reflection' in slot) == bool(int(row['planar'])), f'Pass mismatch at {i+1}')
    return {n:by_frame[i+LEAD] for n,i in zip(LABELS,SHOTS)}


def verify_photo(path, size):
    # Validate all chunks and scanline lengths, not just the 24 byte prefix.
    raw = path.read_bytes()
    require(raw.startswith(b'\x89PNG\r\n\x1a\n'), f'Invalid PNG {path}')
    offset = 8
    compressed = bytearray()
    while offset+12 <= len(raw):
        n,kind = struct.unpack_from('>I4s',raw,offset)
        end = offset+8+n
        require(end+4 <= len(raw) and zlib.crc32(raw[offset+4:end]) ==
                int.from_bytes(raw[end:end+4],'big'), f'PNG CRC {path}')
        data = raw[offset+8:end]
        if offset == 8:
            require(kind == b'IHDR' and data == struct.pack('>IIBBBBB',*size,8,6,0,0,0),
                    f'Bad photo format or dimensions {path}')
        elif kind == b'IDAT':
            compressed.extend(data)
        elif kind == b'IEND':
            require(not data and end+4 == len(raw), f'Trailing image data {path}')
            break
        offset = end+4
    else:
        raise ValueError(f'Incomplete photo {path}')
    decoder = zlib.decompressobj()
    stride = 1+4*size[0]
    pixels = decoder.decompress(compressed, stride*size[1]+1)
    require(decoder.eof and not decoder.unused_data and len(pixels)==stride*size[1] and
            max(pixels[::stride])<=4, f'Invalid photo payload {path}')
    return hashlib.sha256(raw).hexdigest()


def gpu_ms(row):
    return float((Decimal(row['gpu_end_s'])-Decimal(row['gpu_start_s']))*1000)


def window(rows, start):
    # Route membership uses 10 us units, CPU/GPU durations aren't summed.
    slots = [[] for _ in range(10)]
    for row in rows:
        idx = (int(Decimal(row['t'])*100000)-1000*start)//10000
        if 0 <= idx < 10:
            slots[idx].append(gpu_ms(row))
    med = [stats.median(x) if x else None for x in slots]
    return dict(start_s=start/100, counts=list(map(len,slots)), medians_ms=med,
                missing=[i for i,x in enumerate(slots) if not x],
                equal_weight_ms=None if None in med else stats.median(med))


def segment(rows):
    if not rows:
        return dict(frames=0)
    return dict(frames=len(rows), first=int(rows[0]['serial']), last=int(rows[-1]['serial']),
                gpu_median_ms=stats.median(map(gpu_ms,rows)),
                encoder95_ms=pct([float(r['encode_ms']) for r in rows],.95),
                metal_peak_bytes=max(int(r['allocated_bytes']) for r in rows),
                metal_median_bytes=stats.median(int(r['allocated_bytes']) for r in rows),
                footprint_median_bytes=stats.median(int(r['footprint_bytes']) for r in rows),
                in_flight_max=max(int(r['in_flight']) for r in rows),
                charged_bytes=sum(int(r['charged_bytes']) for r in rows),
                streaming_frames=sum(int(r['streaming']) for r in rows),
                planar_frames=sum(int(r['planar']) for r in rows))


def generation(lab):
    # C03 seal, exact field order including unloaded placeholders.
    fields=[lab['requested'],lab['actual']]
    for key in LIBS:
        fields.extend(lab['libs'][key][k] for k in ('origin','sha256','note'))
    fields.append(lab['resources'])
    if 'content' in lab or 'seal_version' in lab:
        require(lab.get('seal_version')==2 and re.fullmatch('[0-9a-f]{16}',lab.get('content','')),
                'Missing scene content or wrong seal version')
        fields.append(lab['content'])
    h=0xcbf29ce484222325
    for v in fields:
        for b in v.encode()+bytes([255]):
            h=((h^b)*0x100000001b3)&0xffffffffffffffff
    return f'{h:016x}'


def check_libraries(lab,arm,library,modern):
    origin='A' if arm in ('A','VS','VO','V') else arm
    require(set(lab['libs'])==set(LIBS),'Incomplete library record')
    missing=[]
    for i,key in enumerate(LIBS):
        item=lab['libs'][key]
        src,sha,note=(item[k] for k in ('origin','sha256','note'))
        require(item['id']==i and type(item['loaded']) is bool,'Bad library id or flag')
        require(item.get('error','')=='','Rejected library compilation: '+key)
        if not item['loaded']:
            require(i not in (0,library) and (src,sha,note)==('-','',''),'Bad unloaded library')
            continue
        require(re.fullmatch('[a-f0-9]{64}',sha),'Invalid SHA')
        if note:
            require(i not in (0,library) and note=='missing' and origin!='A' and
                    src=='A' and sha==BASE[i], 'Disallowed library fallback')
            missing.append(key)
        else:
            require(src==('A' if i==0 else origin),'Mixed library origin')
            if src=='A':
                require(sha==BASE[i],'A shader differs from frozen 218')
            elif i==library:
                require(sha!=BASE[i], 'Candidate is an unchanged A shader')
    require(lab['actual']==arm+('*' if missing else ''),'Arm summary inconsistent')
    if modern or missing:
        require(lab['partial']==('missing' if missing else '') and lab['seal']==generation(lab),
                'Unverified partial selection or stale library record')
    return origin,lab['libs'][LIBS[library]]['sha256']


def check_handoff(meta,app):
    h=app['meter_handoff']
    require(all(h.get(k,False) is False for k in ('pre_submit','retirement_unknown','lean_host'))
            and not h.get('receipt_grace_commands') and type(h['submitted']) is type(h['completed']) is int,
            'Diagnostic-only or unverified meter receipt')
    require(meta['arm']=='A' and meta['mode']=='nora' and h['run']+'-nora'==app['run']
            and h['build']==app['build'] and h['app_libraries']==app['lab']
            and h['seal_before']==h['seal_after']==app['lab']['seal']
            and h['retired'] is True and h['recovery_safe'] is True and h['live']==0
            and 0<h['submitted']==h['completed'],'Unsafe or stale meter handoff')
    if int(app['build'])>=221 or h.get('drift_version') is not None:
        require(h['drift_version']==3 and h['content_bound'] is True and h['recovery_requested'] is True
                and h['metadata_stable'] is True and h['dvfs_guard'] is False and h['backgrounded'] is False
                and h['missing_callback'] is None and h['metal_error'] is None,'Invalid recovery guard')
    require((h['mode'] in ('quick','full') and h['status']=='passed' and h['errors']==0)
            or (h['mode']=='cancel' and h['status']=='cancelled' and h['reason']=='auto-cancel')
            or (h['mode']=='fail' and h['status']=='failed' and h['injected'] is True and h['errors']==1),
            'Unexpected recovery outcome')


def check_identity(meta, app):
    mode,p,q,arm = (meta[k] for k in ('mode','period','quality','arm'))
    require(mode in MODES and type(p) is int and p in (0,1) and type(q) is int and q in SIZES and
            arm in ARMS and not (mode=='nora' and arm=='GP'), 'Invalid mode, period, quality or arm')
    require(type(meta['build']) is int and meta['build']>=219 and meta['weather']==0 and
            meta['ids']==LABELS and meta['model']=='Arc07' and
            re.fullmatch('[A-Za-z0-9-]{1,48}',meta['run']), 'Invalid run metadata')
    require(app['schema']==1 and app['selectors'] in (0,1) and (arm=='A' or app['selectors']==1)
            and app['recovery'] is meta.get('recovery',False)
            and app['model']=='iPhone19,4' and app['os'] and app['gpu']
            and app['build']==str(meta['build']) and number(app['startup_ms'])>=0
            and all(app[k]==meta[k] for k in ('run','mode','quality','period')), 'App/run mismatch')
    require(0 < app['end_footprint_bytes'] <= app['process_peak_bytes'], 'Invalid process footprint')
    lab = app['lab']
    require(lab['schema']==1 and arm==lab['requested'] and
            re.fullmatch('[0-9a-f]{16}',lab['resources']), 'Arm fallback or missing resource stamp')
    caps = lab['rt']
    require(all(k+'=true' in caps.split() for k in ('apple9','rt','rt_render','requested','active'))
            and 'name="'+app['gpu']+'"' in caps, 'Hardware render RT not confirmed')
    library = 1 if q==2 else 2+p
    modern=meta['build']>=220
    if meta['build']>=221:
        require(lab.get('seal_version')==2,'Missing v2 seal')
    origin,sha=check_libraries(lab,arm,library,modern)
    if modern:
        require(app['interrupted'] is False and app['end_battery_state'] in range(4)
                and app['end_thermal'] in range(4) and app['end_low_power']==0,
                'Interrupted run or missing end reading')
        if app['recovery']:
            check_handoff(meta,app)
    require(lab['post']=='799513c3f15bac4a84bc4945ab5ab2f2aa2b573e6ee055007841c4dfada2e1e9'
            and lab['libs']['apple']['sha256']=='37769e22b637b0afe00be6566babfbceb13417b427143fa99725c21021a989dd',
            'Base raster or post changed')
    for k,v in [('library_sha256',sha),('resources',lab['resources']),('content',lab.get('content'))]:
        require(meta.get(k) in (None,v), f'Unexpected {k}')
    return dict(arm=arm, requested=arm, actual=lab['actual'], library=str(library), library_origin=origin,
                library_sha256=sha, resources=lab['resources'])


def motion_indices(window):
    match=re.fullmatch(r'([0-9]+)-([0-9]+)',window)
    require(match,'Use LO-HI')
    lo,hi=map(int,match.groups())
    require(0<=lo<=hi<630 and hi-lo<32,'Window out of bounds')
    return range(lo,hi+1)


def check_motion(path,window,rows,photos,receipt):
    indices=motion_indices(window)
    folder=path/'Motion'
    require(folder.is_dir() and not folder.is_symlink(),'Missing or linked Motion directory')
    names=[f'frame-{i:04}.png' for i in indices]
    require(sorted(p.name for p in folder.iterdir())==names,'Motion file set mismatch')
    ordered=[]
    for i,name in zip(indices,names):
        p=folder/name
        require(p.is_file() and not p.is_symlink(),'Invalid motion file')
        sha=verify_photo(p,(2853,2007))
        if receipt is not None:
            require(receipt['hashes'].get('data/Motion/'+name)==sha,'Motion receipt mismatch')
        if i in SHOTS:
            number=SHOTS.index(i)+1
            require(rows[i]['id']==f'{number:02}' and photos[f'Nora-{number:02}.png']==sha,
                    'Overlap differs from numbered image')
        ordered.append(dict(index=i,serial=i+61,name=name,sha256=sha))
    return dict(window=window,full_nora_checked=True,receipt_checked=receipt is not None,frames=ordered)


def validate(run_dir, **expected):
    run_dir = Path(run_dir)
    manifest=run_dir/'run.json'
    require(manifest.is_file() and not manifest.is_symlink(),'Missing or linked run.json')
    meta = json.loads(manifest.read_text())
    motion_window=expected.pop('motion219',None)
    if 'motion219' in meta:
        require(motion_window in (None,meta['motion219']) and type(meta['motion219']) is str,'Wrong motion window')
        motion_window=meta['motion219']
    path = run_dir/'data'
    require(not path.is_symlink(),'Linked run data')
    if motion_window is not None:
        motion_indices(motion_window)
        require(meta['build']>=220 and meta['mode']=='nora-photos' and meta['arm']!='GP' and not meta.get('recovery'),
                'Motion restricted to non-GP Nora photos')
    else:
        require(not (path/'Motion').exists() and not (path/'Motion').is_symlink(),'Undeclared Motion window')
    app = json.loads((path/'nora219.json').read_text())
    frozen = check_identity(meta,app)
    content=expected.pop('content',None)
    if content is not None:
        require(app['lab'].get('content')==content,'Wrong expected scene content')
    for k,v in expected.items():
        if v is not None:
            require((frozen if k in frozen else meta)[k]==v, f'Wrong requested {k}')
    log = run_dir/'launch.log'
    if log.is_file():
        launch=log.read_text(errors='replace')
        require(not any(error in launch for error in ('Duo219 stale','Metal submission error',
                'Duo save error','Duo photo error')), 'Stale snapshot, failed capture or submission in log')
    mode,p,q = meta['mode'],meta['period'],meta['quality']
    flight,trace,route = [read(path/name) for name in ('flight.csv','nora.csv','route218.csv')]
    require(len(flight)==len(trace)==len(route)==app['rows'] and flight and
            list(dict.fromkeys(r['id'] for r in flight))==LABELS, 'Incomplete telemetry')
    require((mode=='nora-stages')==(path/'stages.csv').exists(), 'Stage/flight mode mismatch')
    photos = ['Nora-'+n+'.png' for n in LABELS] if mode=='nora-photos' else []
    require(sorted(f.name for f in path.glob('*.png'))==photos, 'Unexpected photo set')
    names = ['flight.csv','route218.csv','nora.csv']+photos
    if mode=='nora-stages':
        names.append('stages.csv')
    require(all((path/k).is_file() and not (path/k).is_symlink() for k in names+['nora219.json']),
            'Missing or linked telemetry')
    require(app['files_crc32']=={k:f'{zlib.crc32((path/k).read_bytes()):08x}' for k in names},
            'Mixed or damaged run files')
    receipt=None
    require(not (run_dir/'complete.json').is_symlink(),'Linked receipt')
    if (run_dir/'complete.json').is_file():
        receipt=json.loads((run_dir/'complete.json').read_text())
        covered={'run.json','data/nora219.json'}|{'data/'+k for k in names}
        require(receipt['run']==meta['run'] and covered<=set(receipt['hashes']) and
                all(hashlib.sha256((run_dir/k).read_bytes()).hexdigest()==receipt['hashes'][k]
                    for k in covered), 'Receipt mismatch')
    last = -math.inf
    submitted = presented = gpu = peak = 0
    for i,(r,t,x) in enumerate(zip(flight,trace,route)):
        serial = str(i+1)
        clock = number(r['t'])
        require(last < clock < 21 and (not i or clock-last<=1), f'Clock gap at {serial}')
        last = clock
        if mode!='nora':
            require(abs(clock-(i-LEAD)/30.)<=.00001, 'Wrong 30 Hz clock')
        # Markers are assigned by the closest capture, prior to all callbacks.
        mid = [(a+b)/60 for a,b in zip(SHOTS,SHOTS[1:])]
        allowed = {LABELS[bisect_right(mid,clock+d)] for d in (-.000007,.000007)}
        require(serial==t['serial']==x['serial'] and r['id']==t['id'] and r['id'] in allowed and
                r['t']==t['t'] and r['scene'].startswith('Nora-'+r['id']+' '), f'Bad marker {serial}')
        require(all(x[k]==v for k,v in frozen.items()), f'Stale library, arm or resource at {serial}')
        require((x['uploads'],x['charged'],x['planar'])==(t['uploads'],t['charged_bytes'],t['planar'])
                and x['hidden_sea']=='0' and x['planar'] in ('0','1')
                and all(int(x[k])>=0 for k in ('uploads','charged','batches','candidates','tris','candidate_tris')),
                f'Invalid route counters {serial}')
        require(int(x['candidates'])<=int(x['batches']) and int(x['candidate_tris'])<=int(x['tris'])
                and (meta['arm'] in ('VO','V') or (x['candidates']==x['candidate_tris']=='0'))
                and (meta['arm'] in ('VS','VO','V') or (x['batches']==x['tris']=='0')),
                f'Unexpected candidate activity at {serial}')
        require(all(r[k]=='0' for k in ('low_power','interrupted','weather','mist_test','full_mirror'))
                and r['status']=='4' and r['city']=='1' and r['streaming'] in ('0','1')
                and int(r['skips'])>=0, f'Failure, interruption or override at {serial}')
        require((r['quality'],r['fx'],r['rt'],r['period'])==(str(q),str(int(q==1)),'1',str(p))
                and tuple(int(r[k]) for k in ('w','h','out_w','out_h'))==SIZES[q],
                f'Wrong period, quality, RT, FX or dimensions at {serial}')
        require(t['shot']==str(int(mode=='nora-photos' and i-LEAD in SHOTS)), 'Capture index mismatch')
        require(t['aircraft']=='Arc07' and number(t['gear'])==0 and number(t['agl'])>105
                and 0<=number(t['throttle'])<=1 and (clock<0 or abs(float(t['throttle'])-.57)<.005),
                f'Wrong aircraft, AGL, gear or throttle at {serial}')
        require(all(number(r[k])>=0 for k in ('cpu_ms','hud_ms','encode_ms','drawable_ms','mach'))
                and int(r['thermal']) in range(4) and int(r['allocated_bytes'])>0
                and int(t['in_flight']) in (1,2,3) and int(t['battery_state']) in range(4)
                and 0 <= number(t['vm_age_ms']) <= 500, f'Invalid observation {serial}')
        now_peak = int(t['process_peak_bytes'])
        require(0 < int(t['footprint_bytes']) <= now_peak <= app['process_peak_bytes']
                and now_peak>=peak, f'Invalid footprint {serial}')
        peak = now_peak
        submit,start,end,show = map(number,(t['submit_s'],r['gpu_start_s'],r['gpu_end_s'],r['present_s']))
        require(submitted < submit <= start < end and start>gpu, f'Bad commit or GPU time {serial}')
        submitted,gpu = submit,start
        require(t['present_seen'] in ('0','1') and ((show==-1)==(t['present_seen']=='0')),
                f'Callback identity {serial}')
        if 'displayed' in t or meta['build']>=221:
            require(t.get('displayed')==str(int(show>0)),f'Unexpected displayed flag {serial}')
        if show>0:
            require(show>=end and show>presented, f'Out of order presentation {serial}')
            presented=show
        else:
            require(show in (0,-1) and (mode!='nora' or clock<0), f'Missing display time {serial}')
        r.update(t)
        clock_pose(r,clock)
    if meta['arm'] in ('VS','VO','V'):
        require(any(int(r['batches'])>0 for r in route),'Inactive segment arm')
    require(float(flight[0]['t'])==-2. and last>=20.8, 'Incomplete lead or finish')
    lead = [r for r in flight if float(r['t'])<0]
    rows = flight[len(lead):]
    require(rows and float(rows[0]['t'])<=.2, 'Missing entry')
    battery = sorted({int(r['battery_state']) for r in flight})
    heat = sorted({int(r['thermal']) for r in flight})
    if meta['build']>=220:
        battery=sorted(set(battery+[app['end_battery_state']]))
        heat=sorted(set(heat+[app['end_thermal']]))
    result = dict(build=meta['build'], run=meta['run'], mode=mode, period=p, quality=q,
                  size=SIZES[q], libs=[int(frozen['library'])], rows=len(flight),
                  device=app['model'], os=app['os'], gpu=app['gpu'], rt_caps=app['lab']['rt'],
                  recovery=bool(meta.get('recovery',False)), startup_ms=app['startup_ms'],
                  lead_frames=len(lead), lead_uploads=sum(int(r['uploads']) for r in lead),
                  lead_missing=sum(float(r['present_s'])<=0 for r in lead),
                  displayed=sum(float(r['present_s'])>0 for r in flight),
                  zero_present=sum(float(r['present_s'])==0 for r in flight),
                  vm_age_max_ms=max(float(r['vm_age_ms']) for r in flight),
                  missing_callbacks=sum(r['present_seen']=='0' for r in flight),
                  battery=battery, thermal=heat,
                  peak=max(int(r['allocated_bytes']) for r in flight),
                  process_peak_bytes=app['process_peak_bytes'],
                  first_frame={k:flight[0][k] for k in ('cpu_ms','encode_ms','submit_s','gpu_start_s',
                              'gpu_end_s','present_s','thermal','battery_state','allocated_bytes')},
                  content=app['lab'].get('content'),seal=app['lab'].get('seal'),**frozen)
    if mode=='nora':
        result['all'] = summarize(rows)
        result['sections'] = {n:summarize([r for r in rows if r['id']==n]) for n in LABELS}
        result['transition'] = summarize([r for r in rows if SHOTS[2]/30<=float(r['t'])<=SHOTS[3]/30])
        result['segments'] = {key:segment([r for r in rows if lo<=float(r['t'])<hi])
                              for key,lo,hi in [('entry',0,.2),('upto500ms',.2,.5),('steady',.5,21),
                                                ('old_town',7.37,9.6),('port_to_dome',6.18,9.6),
                                                ('exit',19.6,20.6),('full',0,21)]}
        result['segments']['first60'] = segment(rows[:60])
        result['windows'] = {k:window(rows,t) for k,t in WINDOWS.items()}
        for name,lo,hi in [('old_town',7.37,9.6),('port_to_dome',6.18,9.6),('exit',19.6,20.6)]:
            part=[r for r in rows if lo<=float(r['t'])<hi]
            result['segments'][name]['display']=summarize(part) if len(part)>=3 else None
        town=result['segments']['old_town']['display']
        worst=result['all']['worst_second']
        require(town and worst, 'Insufficient city or one-second coverage')
        city=[Decimal(r['present_s']) for r in rows if 7.37<=float(r['t'])<9.6]
        rate=Decimal(len(city)-1)/(city[-1]-city[0])
        result['targets']={k:dict(value=float(v),target=t,delta=float(v-t),missed_runs=int(v<t))
            for k,v,t in [('old_town_fps',rate,45),('worst_second_frames',worst['frames'],30)]}
        issues = []
        if len(heat)!=1: issues.append('thermal change')
        if len(battery)!=1 or 0 in battery: issues.append('unknown or changed power')
        if result['missing_callbacks']: issues.append('missing callback')
        if result['recovery']: issues.append('meter recovery')
        result['exclude'] = issues
        result['usable_windows'] = [k for k,v in result['windows'].items() if not issues and not v['missing']]
    else:
        require(len(flight)==LEAD+N and len(lead)==LEAD, 'Incomplete fixed flight')
        for k,i in enumerate(SHOTS):
            r = rows[i]
            require(r['id']==LABELS[k] and abs(float(r['agl'])-(371,241,148,133,185)[k])<=1,
                    'Wrong capture location')
        if mode=='nora-photos':
            result['photos'] = {name:verify_photo(path/name,SIZES[q][2:]) for name in photos}
            if motion_window is not None:
                require(app['interrupted'] is False,'Interrupted motion')
                result['motion219']=check_motion(path,motion_window,rows,result['photos'],receipt)
        else:
            result['markers'] = stage_trace(path,flight)
    return result


def device_helpers():
    helper = ROOT/'install-duo.py'
    if not helper.is_file():
        helper = Path('/Volumes/SkyArcStorage/Workspace/SkyArcEngine/platform/Apple/install-duo.py')
    return runpy.run_path(str(helper))


def collect_existing(device,label,output):
    require(re.fullmatch('[A-Za-z0-9-]{1,43}-nora',label), 'Invalid recovery label')
    subprocess.run(['xcrun','devicectl','device','copy','from','--device',device,
                    '--domain-type','appDataContainer','--domain-identifier',BUNDLE,
                    '--source',f'Documents/SkyTrials/{label}','--destination',str(output/'data'),
                    '--timeout','220'],check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__,allow_abbrev=False)
    parser.add_argument('mode',choices=MODES,nargs='?')
    parser.add_argument('--period',type=int,choices=(0,1))
    parser.add_argument('--quality',type=int,choices=(1,2))
    parser.add_argument('--experiment219',dest='arm',choices=ARMS)
    parser.add_argument('--build',type=int)
    parser.add_argument('--motion219','--motion',metavar='LO-HI')
    parser.add_argument('--library-sha256')
    parser.add_argument('--resources')
    parser.add_argument('--content',help='Expected 16-digit scene content stamp (seal v2)')
    parser.add_argument('--recover-run',metavar='METER_LABEL-nora',
                        help='Copy a completed in-process recovery only, without launching')
    how = parser.add_mutually_exclusive_group(required=True)
    how.add_argument('--output',type=Path)
    how.add_argument('--offline',type=Path)
    parser.add_argument('--v3-proof',action='store_true')
    parser.add_argument('--v3-hiz',action='store_true')
    opts=parser.parse_args()
    opts.v3_merge=False and opts.v3_proof
    if (opts.v3_proof or opts.v3_hiz) and (
            not opts.v3_proof or opts.mode!='nora-stages' or opts.arm!='VO' or
            opts.recover_run or opts.offline or (opts.v3_merge and opts.v3_hiz)):
        parser.error('V3 requires nora-stages VO --v3-proof and a fresh run')
    flags=[v.split('=',1)[0] for v in sys.argv[1:] if v.startswith('--')]
    flags=['--motion219' if v=='--motion' else v for v in flags]
    if len(set(flags))!=len(flags):
        parser.error('Duplicate argument')
    if opts.content is not None and not re.fullmatch('[0-9a-f]{16}',opts.content):
        parser.error('Invalid content stamp')
    if opts.offline:
        if opts.recover_run:
            parser.error('Recovery collection requires --output')
        result=validate(opts.offline,mode=opts.mode,period=opts.period,quality=opts.quality,
                        arm=opts.arm,build=opts.build,library_sha256=opts.library_sha256,
                        resources=opts.resources,motion219=opts.motion219,content=opts.content)
        print(json.dumps(result,indent=2,ensure_ascii=False,allow_nan=False))
        return
    opts.mode=opts.mode or 'nora'
    opts.period=1 if opts.period is None else opts.period
    opts.quality=opts.quality or 1
    opts.arm=opts.arm or 'A'
    if opts.motion219 is not None:
        motion_indices(opts.motion219)
        if opts.mode!='nora-photos' or opts.arm=='GP' or opts.recover_run:
            parser.error('Motion requires non-GP nora-photos')
    if opts.mode=='nora' and opts.arm=='GP':
        parser.error('GP is diagnostic only')
    if opts.recover_run is not None and (opts.mode!='nora' or opts.arm!='A' or
            not re.fullmatch('[A-Za-z0-9-]{1,43}-nora',opts.recover_run)):
        parser.error('Expected a completed A recovery ending in -nora')
    helpers=device_helpers()
    device,udid=helpers['duo']()
    build=int(helpers['device_build'](device) or 0)
    if build<(220 if opts.motion219 else 219) or opts.build not in (None,build):
        parser.error('Wrong installed Build')
    label=opts.recover_run or (f'{opts.mode}-{build}-'+datetime.now().strftime('%m%d%H%M%S-')
                               +secrets.token_hex(4))
    dest=opts.output.resolve()/f'p{opts.period}'/f'q{opts.quality}'/label
    dest.mkdir(parents=True,exist_ok=False)
    opts.shot=opts.mist_test=None
    opts.photo_weather=0
    opts.full_mirror=False
    meta=dict(build=build,mode=opts.mode,period=opts.period,ids=LABELS,weather=0,model='Arc07',
              run=label,start=time.time(),quality=opts.quality,arm=opts.arm,
              recovery=bool(opts.recover_run),library_sha256=opts.library_sha256,
              resources=opts.resources,content=opts.content)
    if opts.motion219 is not None:
        meta['motion219']=opts.motion219
    (dest/'run.json').write_text(json.dumps(meta,indent=2))
    print(dest,flush=True)
    if opts.recover_run:
        collect_existing(device,label,dest)
    else:
        runpy.run_path(str(ROOT/'duo-flight.py'))['record'](device,dest,label,opts)
    require(helpers['duo']()==(device,udid) and int(helpers['device_build'](device))==build,
            'Device or Build changed')
    result=validate(dest)
    (dest/'metrics.json').write_text(json.dumps(result,indent=2,ensure_ascii=False,allow_nan=False))
    receipt={str(f.relative_to(dest)):hashlib.sha256(f.read_bytes()).hexdigest()
             for f in sorted(dest.rglob('*')) if f.is_file()}
    (dest/'complete.json').write_text(json.dumps(dict(run=label,hashes=receipt),indent=2))
    print(result,flush=True)


if __name__=='__main__':
    try:
        main()
    except (OSError, KeyError, IndexError, ValueError, TypeError, RuntimeError, csv.Error,
            zlib.error, subprocess.SubprocessError) as exc:
        sys.exit('Invalid Nora run: '+str(exc))
