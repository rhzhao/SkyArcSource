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


ARMS = ('A','VS','VO','V','G','GS','FS','F','F2','GP','FW','FC','FN')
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
    for k,v in [('library_sha256',sha),('resources',lab['resources'])]:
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


# Frozen D1 CPU route, advisory draw correspondence only.
# parent.csv 487df615ffb8325f0319de6c548534b0c6e0a158b0641925ab12da3eba0d580b
# pages.csv 5fe20ae70513a7d65f61edda38daf13e2beadb222c71adef9246b66a577cb473
WIDTHS232 = [4, 4, 4, 2, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4]
LENGTHS232 = [12878334, 594294, 1492548, 59772, 372507, 1499892, 1493970, 1497126, 1497288, 1497768, 429333, 454611, 1496943, 1497147, 1497219, 1496796, 1497534, 1498164, 1428537, 1492560, 1489896, 412869, 401946]
PARENTS232 = {
    150: "09756e61c8b11077d02b00bf09e6a76f1c1a711d781b5fe447006efb39547c61",
    228: "604f3c1c082847b8d0f63763ea5ed441b250554d48bb63f2a80ae1e678ce3ae2",
    229: "a70a35675f4af44ac51525e7868fd13b6b18e1a9aba11e1618569bc50e7c4ddf",
    230: "a70a35675f4af44ac51525e7868fd13b6b18e1a9aba11e1618569bc50e7c4ddf",
    231: "a70a35675f4af44ac51525e7868fd13b6b18e1a9aba11e1618569bc50e7c4ddf",
    232: "a70a35675f4af44ac51525e7868fd13b6b18e1a9aba11e1618569bc50e7c4ddf",
    233: "a70a35675f4af44ac51525e7868fd13b6b18e1a9aba11e1618569bc50e7c4ddf",
    234: "05c879f478705926f21e187818b3bbbcb0c23d9c2fbce66558a8a9e31a3cdccd",
    235: "5e67e6373c2cfb69d5316542bb68dd81ba4b75ecf9788ce9b6d6b1e54b37b5e5",
    236: "70180b29e39729d2d54d8d1e950a357282a8ebe7ed6c8466d6de1720de7a215c",
    237: "d862061a029a1da1756bc4a634623fb5a02ea67bf85684646c1b865411df9ad6",
    238: "d862061a029a1da1756bc4a634623fb5a02ea67bf85684646c1b865411df9ad6",
    239: "36052445c6a5175c7a6d0105b35e6754e83a68e471dd2a0367c26ddfc0891f1d",
    240: "d4b25b80ef952c13e91e6e6d546f26d255a0b2ee0ef0543fda8145909d5dadcd",
    241: "d4b25b80ef952c13e91e6e6d546f26d255a0b2ee0ef0543fda8145909d5dadcd",
    242: "d4b25b80ef952c13e91e6e6d546f26d255a0b2ee0ef0543fda8145909d5dadcd",
    243: "d4b25b80ef952c13e91e6e6d546f26d255a0b2ee0ef0543fda8145909d5dadcd",
    244: "d4b25b80ef952c13e91e6e6d546f26d255a0b2ee0ef0543fda8145909d5dadcd",
    245: "d4b25b80ef952c13e91e6e6d546f26d255a0b2ee0ef0543fda8145909d5dadcd",
    246: "3cd8532225d5ad4ccf1a7c6165fdfd806ee71f9155773753e76f72f964f5b9c3",
    247: "3cd8532225d5ad4ccf1a7c6165fdfd806ee71f9155773753e76f72f964f5b9c3",
    248: "81a076eb8658cda46d1d68b482a85a9b2141371b16eae2aa450551d9090d636a",
    249: "c9a06207e9adace8658e26abab28115c0c957d1d0bd1fd84fe2e6d3fc0c9a579",
    250: "60278e800ee6c37528bcfa83b47d626bfa425299aae7b84c506abcc8bbcf8297",
    251: "f25810be365c356e8caf9591c56976f6a2ea9f5c10bb6de0925ae4f78a4981d7",
    252: "f25810be365c356e8caf9591c56976f6a2ea9f5c10bb6de0925ae4f78a4981d7",
    253: "2cdd4913a127aca415fa95e14055aa5d1d56868d3438bc623420c97470ea491e",
    254: "2cdd4913a127aca415fa95e14055aa5d1d56868d3438bc623420c97470ea491e",
    255: "2cdd4913a127aca415fa95e14055aa5d1d56868d3438bc623420c97470ea491e",
    256: "2cdd4913a127aca415fa95e14055aa5d1d56868d3438bc623420c97470ea491e",
    257: "2cdd4913a127aca415fa95e14055aa5d1d56868d3438bc623420c97470ea491e",
    258: "2cdd4913a127aca415fa95e14055aa5d1d56868d3438bc623420c97470ea491e",
    259: "83615f5fce1b34f39829f3afd91421013f8b08897a599974e1d6ee133eac4569",
    260: "6b35918031b823c406a0ae283a84e6fb73cab6e8181507bac0757aca85372c13",
    261: "8515997d69e5a3ff79e030ee27800f0229b9637f8dacddb0cb1a83699d52b8fc",
    262: "ea89a44d3c0715c402b973c3da4f6a1e50c5c6ba3e8c70476bcc828d36f0119a",
    263: "7fa3223b2b183d8a25a530e9e5a70c987ddb2c9c8fbfec72cbf271b8ee357014",
    264: "33ad21a1a158d05ed437db1907fb50f4c383b901836f1385e587387be02ce092",
    265: "33ad21a1a158d05ed437db1907fb50f4c383b901836f1385e587387be02ce092",
    266: "fa417a800f0e3b958c61e604b9668ac8c6775d30767a73aa65c2ce8911d07b4b",
    267: "fa417a800f0e3b958c61e604b9668ac8c6775d30767a73aa65c2ce8911d07b4b",
    268: "fa417a800f0e3b958c61e604b9668ac8c6775d30767a73aa65c2ce8911d07b4b",
    269: "c7025601b8e09e2e8bd0d9a0ed327e13b49587aad10dd22c979ff395e3bf3a49",
    270: "fc643aeb9764b458344d2e193e56f4a2ce059f8759ce295dfaedb1b4410166f7",
    271: "fc643aeb9764b458344d2e193e56f4a2ce059f8759ce295dfaedb1b4410166f7",
    272: "8fb31f2f78a024620d27aba408cedda25617363bb60d81806872615859e11cbf",
    273: "1b90de4dff2f9bb225bb516b187892a98d65fef4e45355ce6bd94469d2e826da",
    274: "6f353012f0935d569764b4ce45e3ae898995a87bf97097616bc12b5c02d6f469",
    275: "04aec5f5e6a28345b4aa058ff37ffefc5a69ea4822c066e22c7873366ee32dfd",
    276: "5fbbb0b46acef4dacadb4c3e82082258715df4891a0e85132ecda319595b483a",
    277: "39c04b6e4af8eb08d0be4f9343f8cac9e6483427964005fb553d6849463f4713",
    278: "39c04b6e4af8eb08d0be4f9343f8cac9e6483427964005fb553d6849463f4713",
    279: "b8d6fb4e4fac8c8ecdb68e13faf5b0ffea2a7fd381dc1a5183ed5869c77ef2b6",
    280: "c6f6e47fdd630e4d589757e514d38f34a54c826e80c4aeed63da4671f829863e",
    281: "9903191e33e367a19f870d057c1582666738aa3c9ebc95ed1854d149e8d18e81",
    282: "c0b3b73d3e8dc37072b3566c9701aa86bb327b841cd6f10dbf3d4a4cc40997b9",
    283: "c0b3b73d3e8dc37072b3566c9701aa86bb327b841cd6f10dbf3d4a4cc40997b9",
    284: "c0b3b73d3e8dc37072b3566c9701aa86bb327b841cd6f10dbf3d4a4cc40997b9",
    285: "c0b3b73d3e8dc37072b3566c9701aa86bb327b841cd6f10dbf3d4a4cc40997b9",
    286: "c0b3b73d3e8dc37072b3566c9701aa86bb327b841cd6f10dbf3d4a4cc40997b9",
    287: "c0b3b73d3e8dc37072b3566c9701aa86bb327b841cd6f10dbf3d4a4cc40997b9",
    429: "be31118084327a0e8c19edd94b0776a77eac39a82aec4b24dec02678008cd7d0",
    459: "2274fdf2435725be46ec7c59d2606dd4fb19725a9b9315a38f65ecf2716f7478",
    460: "2274fdf2435725be46ec7c59d2606dd4fb19725a9b9315a38f65ecf2716f7478",
    461: "2274fdf2435725be46ec7c59d2606dd4fb19725a9b9315a38f65ecf2716f7478",
    462: "2274fdf2435725be46ec7c59d2606dd4fb19725a9b9315a38f65ecf2716f7478",
    463: "2274fdf2435725be46ec7c59d2606dd4fb19725a9b9315a38f65ecf2716f7478",
    464: "2274fdf2435725be46ec7c59d2606dd4fb19725a9b9315a38f65ecf2716f7478",
    465: "2274fdf2435725be46ec7c59d2606dd4fb19725a9b9315a38f65ecf2716f7478",
    466: "2274fdf2435725be46ec7c59d2606dd4fb19725a9b9315a38f65ecf2716f7478",
    467: "2274fdf2435725be46ec7c59d2606dd4fb19725a9b9315a38f65ecf2716f7478",
    468: "2274fdf2435725be46ec7c59d2606dd4fb19725a9b9315a38f65ecf2716f7478",
    469: "2274fdf2435725be46ec7c59d2606dd4fb19725a9b9315a38f65ecf2716f7478",
    470: "2274fdf2435725be46ec7c59d2606dd4fb19725a9b9315a38f65ecf2716f7478",
    471: "2274fdf2435725be46ec7c59d2606dd4fb19725a9b9315a38f65ecf2716f7478",
    472: "2274fdf2435725be46ec7c59d2606dd4fb19725a9b9315a38f65ecf2716f7478",
    473: "2274fdf2435725be46ec7c59d2606dd4fb19725a9b9315a38f65ecf2716f7478",
    474: "c4c46b35846f7f79bbe9adc031be5dc454d5c37650d54287206c1cdb43f7eff0",
    475: "c4c46b35846f7f79bbe9adc031be5dc454d5c37650d54287206c1cdb43f7eff0",
    476: "c4c46b35846f7f79bbe9adc031be5dc454d5c37650d54287206c1cdb43f7eff0",
    477: "51200deaf45f9721e1d05badbc75d679c2d7e7e06c4d99a098b178518940b2e8",
    478: "51200deaf45f9721e1d05badbc75d679c2d7e7e06c4d99a098b178518940b2e8",
    479: "51200deaf45f9721e1d05badbc75d679c2d7e7e06c4d99a098b178518940b2e8",
    480: "51200deaf45f9721e1d05badbc75d679c2d7e7e06c4d99a098b178518940b2e8",
    481: "51200deaf45f9721e1d05badbc75d679c2d7e7e06c4d99a098b178518940b2e8",
    482: "51200deaf45f9721e1d05badbc75d679c2d7e7e06c4d99a098b178518940b2e8",
    483: "51200deaf45f9721e1d05badbc75d679c2d7e7e06c4d99a098b178518940b2e8",
    484: "51200deaf45f9721e1d05badbc75d679c2d7e7e06c4d99a098b178518940b2e8",
    485: "51200deaf45f9721e1d05badbc75d679c2d7e7e06c4d99a098b178518940b2e8",
    486: "22f868916f143ff8c8d72755fe151e3caa865f5a36655981287e08063bcc16ca",
    487: "22f868916f143ff8c8d72755fe151e3caa865f5a36655981287e08063bcc16ca",
    488: "c1ae3caacac4ca8f5fd6098e87582668e4e3f63d958650f9e37d1deb8cadeaa1",
    489: "c1ae3caacac4ca8f5fd6098e87582668e4e3f63d958650f9e37d1deb8cadeaa1",
    490: "c1ae3caacac4ca8f5fd6098e87582668e4e3f63d958650f9e37d1deb8cadeaa1",
    491: "8200896ac9c72023b13353f53b35232f7c51f34df661df4eecbe6462805d3008",
    492: "8200896ac9c72023b13353f53b35232f7c51f34df661df4eecbe6462805d3008",
    493: "fab0066c49abef7fecdeee430836062d6a86cb0a1d5a6e1cdc352d1bfbf243b4",
    494: "6473252aaac74564f45fdb5a1c867022762a79aad790234c9916b7176b4109dd",
    495: "6473252aaac74564f45fdb5a1c867022762a79aad790234c9916b7176b4109dd",
    496: "6473252aaac74564f45fdb5a1c867022762a79aad790234c9916b7176b4109dd",
    497: "36d20f9aceacede4b55b7df2c96341adab8e0647dcc99edaebf54769bf4990fb",
    498: "94db0e3a4cbe0ba7c860b0d4c911fec21d2602b25f22070e835eac8ecb6bb7ff",
    499: "48a1b70e830c764af4547f52a0079617bf617721b2a52c75f844e6281ea04e83",
    500: "fe3e46119abf0aaa1d6ff0835f4bd3d8e18d948d63536678347eeab528d1107c",
    501: "66e297737453cc65bf67eb1db880a1ced08f46c295e918440856f2551583f34b",
    502: "66e297737453cc65bf67eb1db880a1ced08f46c295e918440856f2551583f34b",
    503: "66e297737453cc65bf67eb1db880a1ced08f46c295e918440856f2551583f34b",
    504: "66e297737453cc65bf67eb1db880a1ced08f46c295e918440856f2551583f34b",
    505: "66e297737453cc65bf67eb1db880a1ced08f46c295e918440856f2551583f34b",
    506: "66e297737453cc65bf67eb1db880a1ced08f46c295e918440856f2551583f34b",
    507: "66e297737453cc65bf67eb1db880a1ced08f46c295e918440856f2551583f34b",
    508: "dfb05c33177cb4cb9a1d4c94b08cf459a10f485de2314579d3154548529ae72b",
    509: "994bfea682f7abb5130549fd8f9a2ad662eb9657983f218f801b5672bb35f90e",
    510: "cd76e820c24e608367641c98a6a03dc2ce269c70e62eb912949953796d338732",
    511: "fe12a164dde37692328b45b6984386722f4c38112e8d52de138db9cbe926130c",
    512: "fe12a164dde37692328b45b6984386722f4c38112e8d52de138db9cbe926130c",
    513: "fe12a164dde37692328b45b6984386722f4c38112e8d52de138db9cbe926130c",
    514: "2eb012fd3ba3e320c885efff06fec1466519ef4bda196c6ecc87c6004f3dfade",
    515: "6d7fa0780579a4870bc83d5c0b7d2138a4b863af31e195db3a4aee404bff3195",
    516: "741d7ee6ae7919858a04664589b62e461240a38513a9063cb607a0c0d01b16b4",
    517: "705e646331ebe030eb5c792b1a43a934707f43144051d121347b9dda4882b73e",
    518: "3729ee3672b9e6498d944cec25c59d88356919297e40a7f50fdd166600d2b2a1",
    549: "93dd3c7909dd494844a08e890d1c27fd1b43e2ac27c1a739a08b4b05652e15c0",
}

# Arc07 build 232 extension inserted before duo-nora.validate. It is offline
# only. A caller must also verify package/installation receipts and source pins.
CANDIDATE232 = "FN"
TWO232 = tuple(range(228, 288)) + tuple(range(459, 519))
BLOCKED232 = (
    "internal per-sample object, surface, material sub-branch, coverage and depth",
    "valid hardware ray intersections and reflected source identities",
    "independent BLAS, material, instance and dynamic-object generations",
    "bidirectional reprojection, disocclusions and signed temporal residuals",
    "proof of unchanged pipeline and scheduling, blind reviews",
)


def strict232(text):
    def unique(pairs):
        out = {}
        for key, value in pairs:
            require(key not in out, 'Duplicate JSON key ' + key)
            out[key] = value
        return out
    def reject(token):
        raise ValueError('Non-finite JSON ' + token)
    return json.loads(text, object_pairs_hook=unique, parse_constant=reject)


def int232(v, lower=0, upper=0xffffffff):
    return type(v) is int and lower <= v <= upper


def f32bits232(x):
    return struct.unpack('<I', struct.pack('<f', x))[0]


def floats232(bits, n):
    require(type(bits) is list and len(bits)==n and all(int232(b) for b in bits), 'Malformed f32 field')
    result=struct.unpack('<%df' % n, struct.pack('<%dI' % n, *bits))
    require(all(map(math.isfinite, result)), 'Non-finite f32 field')
    return result


def f32232(x):
    return struct.unpack('<f', struct.pack('<f', x))[0]


def digest232(value):
    data=json.dumps(value, sort_keys=True, separators=(',',':'), allow_nan=False).encode()
    return hashlib.sha256(data).hexdigest()


def expected232(period):
    for i in sorted(set(SHOTS) | (set(TWO232) if period == 0 else set())):
        marker = 1 + sum(2*i>=a+b for a,b in zip(SHOTS,SHOTS[1:]))
        files=[]
        if i in SHOTS:
            files.append(f'Nora-{SHOTS.index(i)+1:02}.png')
        if i not in SHOTS or (period==0 and i in TWO232):
            files.append(f'Motion/frame-{i:04}.png')
        yield i, i+61, marker, files


def spec232(run_dir):
    manifest=run_dir/'spec.json'
    require(manifest.is_file() and not manifest.is_symlink(), 'Missing 232 spec')
    spec=strict232(manifest.read_text())
    arm,kind,period,label=(spec[k] for k in ('arm','kind','period','label'))
    require(int232(spec['build'],232,232) and int232(period,0,1) and
            arm in ('F', CANDIDATE232) and kind in ('nora','nora-photos') and
            (kind=='nora-photos' or period==0) and
            len(label)<=48 and re.fullmatch(r'ArcF232-'+arm+r'-[a-zA-Z0-9-]+',label),'Bad 232 arm, period or run label')
    args=['--quality','1','--duo',kind,'--run',label,'--only-period',str(period),'--experiment219',arm]
    meta=dict(build=232,arm=arm,mode=kind,period=period,quality=1,ids=LABELS,
              model='Arc07',weather=0,run=label)
    if kind=='nora-photos':
        meta['capture232']=('two60','fixed')[period]
        args+=['--settle-photos225','--capture232',meta['capture232']]
    require(spec['args']==args and not ({'motion219','capture232','recovery','ablate','diag231'}&set(spec)),
            'Unapproved or conflicting 232 arguments')
    return meta


def regular232(path):
    return path.is_file() and not path.is_symlink() and path.stat().st_nlink==1


def layout232(run_dir,meta):
    # Inspect the path tree before opening the app metadata or computing hashes.
    path=run_dir/'data'
    require(path.is_dir() and not path.is_symlink(), 'Linked or missing data')
    capture=meta.get('capture232')
    names={'nora.csv','route218.csv','flight.csv'}
    if capture:
        names.add('capture232.jsonl')
        names.update(f for _,_,_,files in expected232(meta['period']) for f in files)
    top={n.split('/')[0] for n in names}|{'nora219.json'}
    require({p.name for p in path.iterdir()}==top,'Unexpected 232 file or directory')
    if 'Motion' in top:
        motion=path/'Motion'
        require(motion.is_dir() and not motion.is_symlink() and
                {'Motion/'+x.name for x in motion.iterdir()}=={f for f in names if '/' in f},
                'Missing, linked or unexpected Motion entries')
    items=[path/f for f in names|{'nora219.json'}]
    require(all(regular232(p) for p in items), 'Linked or missing 232 files')
    require(all(0<p.stat().st_size<=32*1024*1024 for p in items), 'Invalid 232 file size')
    app=strict232((path/'nora219.json').read_text())
    lab=app['lab']
    require(app.get('capture232')==capture and ('capture232' in app)==bool(capture)
            and ('files_sha256' in app)==bool(capture) and app.get('recovery') is False and 'diag231' not in app
            and app['gpu']=='Apple A20 Pro GPU' and app['quality']==1 and app['selectors']==1
            and app['interrupted'] is False and lab['content']=='9000037dfb342b05'
            and lab['resources']=='b7223c8befd5f07a' and lab['table']=='on'
            and lab['actual']==lab['requested']==meta['arm'] and not lab['partial']
            and lab['seal']==generation(lab), 'Unapproved 232 profile, stale generation or fallback')
    require(set(app['files_crc32'])==names, 'Incomplete 232 CRC list')
    if capture:
        require(set(app['files_sha256'])==names, 'Incomplete 232 SHA list')
        for name in sorted(names):
            require(hashlib.sha256((path/name).read_bytes()).hexdigest()==app['files_sha256'][name],
                    'Device SHA mismatch '+name)
    log=run_dir/'launch.log'
    require(regular232(log), 'Missing launch evidence')
    lines=log.read_text().splitlines()
    forbidden=('Duo save error','Duo photo error','Metal submission error','Duo219 stale',
               'panicked at','S07Library','S07GPU','Duo meter rejected','GP219 error',
               'Duo231','Duo capture allocation failed','Duo Nora mismatch','initialization failed',
               'SkyArc A1 RT OFF','Arc49')
    require(not any(word in line for word in forbidden for line in lines),'Runtime error in launch log')
    run=meta['run']
    mode=meta['mode']
    arm=meta['arm']
    for prefix,expected in [
        ('Duo start ',f'Duo start mode={mode} run={run} legs=1'),
        ('Duo219 arm=',f'Duo219 arm={arm} requested={arm} libraries={arm} table=on'),
        ('Duo done ',f"Duo done rows={app['rows']} interrupted=false"),
        ('SkyArc selected aircraft=','SkyArc selected aircraft=Arc07'),
        ('Duo aircraft=','Duo aircraft=Arc07'),
        ('SkyArc219 device ','SkyArc219 device '+lab['rt']),
    ]:
        require([x for x in lines if x.startswith(prefix)]==[expected], 'Bad 232 launch evidence '+prefix)
    summary=[x for x in lines if x.startswith('Duo219 requested=')]
    require(len(summary)==1 and summary[0].startswith(f'Duo219 requested={arm} actual={arm} ') and
            all(f" {k}={v['origin']}:{v['sha256'] or '-'} " in summary[0]
                for k,v in lab['libs'].items() if k!='apple') and
            f"apple={lab['libs']['apple']['sha256']} post={lab['post']} res={lab['resources']} table=on" in summary[0],
            'Wrong runtime library summary')
    tiles=[x for x in lines if x.startswith('S07Tiles')]
    require(len(tiles)==({'two60':123,'fixed':5,None:0}[capture]),'S07Tiles count')
    return app, tiles


def camera232(u,rev,i,row):
    # Columns as uploaded. Recover the view independently from the route.
    p=pose((i+LEAD)*4)
    pos=tuple(p[k] for k in ('x','y','z'))
    eye=tuple(p[c]-p[k] for c,k in zip(('cx','cy','cz'),('x','y','z')))
    require(all(abs(a-b)<.002 for a,b in zip(pos,u[84:87])) and
            all(abs(a-b)<.0001 for a,b in zip(eye,u[80:83])), f'Wrong bound pose {i}')
    require(all(abs(number(row[k])-(u[84+j]+u[80+j]))<.001 for j,k in enumerate(('cx','cy','cz'))),
            f'Camera and telemetry differ {i}')
    require(u[83]==f32232(((i+60)*4+2)/120), f'Wrong simulation tick {i}')
    z=tuple(x/30.5 for x in eye)
    l=math.hypot(z[0],z[2])
    right=(z[2]/l,0.,-z[0]/l)
    up=(z[1]*right[2], z[2]*right[0]-z[0]*right[2],-z[1]*right[0])
    fy=1/math.tan(math.radians(39)/2)
    fx=fy*2007/2853
    expected=[k for j in range(3) for k in (fx*right[j],fy*up[j],0.,-z[j])]+[0.,0.,.55,30.5]
    require(max(abs(a-b) for a,b in zip(expected,u[:16]))<.0001, f'Wrong bound VP {i}')
    reflected=list(u[:16])
    reflected[4:8]=[-x for x in u[4:8]]
    reflected[12:16]=[a-2*u[85]*b for a,b in zip(u[12:16],u[4:8])]
    require(max(abs(a-b) for a,b in zip(reflected,rev[:16]))<.0004 and
            abs(rev[81]+2*u[85]+u[81])<.0001 and rev[87]==1 and u[87]==0,
            f'Wrong planar transform {i}')
    require(all(u[j]==rev[j] for j in range(32,len(u)) if j not in (81,87)), f'Main/mirror globals {i}')
    for g in (u,rev):
        for r in range(4):
            for c in range(4):
                value=sum(g[k*4+r]*g[16+c*4+k] for k in range(4))
                # Float32 inverse of a translated mirror can involve cancellation.
                require(abs(value-int(r==c))<.003, f'Inconsistent inverse VP {i}')


def draws232(draws, mirror, i):
    require(isinstance(draws,list), f'Missing city submission list {i}')
    pages=[]
    for page,label,width,a,b,limit in draws:
        require(all(int232(x) for x in (page,width,a,b,limit)) and page<len(WIDTHS232)
                and width==WIDTHS232[page] and limit==LENGTHS232[page]
                and a<b<=limit and a%3==b%3==0, f'Invalid city draw {i}')
        valid=['facade_vs + facade_fs'] if page else ['settlement_vs + land_fs']
        if mirror:
            valid+=['facade_vs + facade_clip_fs' if page else 'settlement_vs + mirror_land_fs']
        require(label in valid, f'Wrong city pipeline {i}')
        if pages:
            p,_,end=pages[-1]
            require(page>p or (page==p and a>=end), f'Reordered city draws {i}')
        pages.append([page,a,b])
    if not mirror:
        require(digest232([d for d in pages if d[0]])==PARENTS232[i],f'Off L0 facade schedule {i}')
    return {'draws':len(pages),'triangles':sum((b-a)//3 for _,a,b in pages),'sha256':digest232(draws),
            'offset2mod4':sum((a*w)%4==2 for _,_,w,a,_,_ in draws)}


def binding232(binding,meta,app,i,serial,row,tiles,baseline):
    arm=meta['arm']
    period=meta['period']
    lib=period+2
    sha=app['lab']['libs'][LIBS[lib]]['sha256']
    require(set(binding)=={'serial','main','mirror','draws_main','draws_mirror','vehicles','fine','active'}
            and int232(binding['serial'],serial,serial),f'Wrong bound serial {i}')
    g=[]
    for name,size in [('main',[1536,1081]),('mirror',[768,541])]:
        v=binding[name]
        require(isinstance(v,dict) and v['origin']==arm and v['sha']==sha and v['lib']==lib
                and int232(v['epoch'],1,2**64-1) and v['hw'] is True and v['view']==name
                and v['camera']==0 and v['map'] is v['preview'] is v['arc49'] is False
                and v['period']==period and v['quality']==1 and v['size']==size, f'Wrong bound view {i} {name}')
        u=floats232(v['globals'],192)
        require(u[112:114]==(1536.,1081.) and u[115]==u[119]==u[103]==u[168]==u[176]==u[182]==0
                and u[146]>-5.0 and u[147]==0 and u[172]==1 and u[91]==f32232((1.,.24)[period]),
                f'Bound quality, model, time or weather {i}')
        sizes=v['sizes20']
        require(len(sizes)==3 and all(int232(k,16) and k%16==0 for k in sizes)
                and sizes[0]==16*u[180] and sizes[1]==16*(3486334+142482+91342), f'RT sizes {i}')
        stable=(v['epoch'],sizes)
        require(stable==baseline.setdefault('stable',stable),f'Scene or RT binding changed {i}')
        g.append(u)
    camera232(g[0],g[1],i,row)
    require(row['planar']=='1' and row['streaming']=='0' and row['present_seen']=='1',f'Invalid captured frame {i}')
    active=binding['active']
    fine=binding['fine']
    require(isinstance(active,list) and 0<len(active)<=168 and all(int232(k) for k in active)
            and sorted(set(active))==active and isinstance(fine,list) and all(int232(k) for k in fine)
            and len(set(fine))==len(fine) and set(fine)<=set(active), f'Wrong terrain tiles {i}')
    expected=(f"S07Tiles shot={row['id']} cold=false t={row['t']} settled=true pending=false "
              f"uploads={row['uploads']} charged={row['charged_bytes']} active={active}")
    require(expected==tiles, f'Wrong tile log or order {i}')
    vehicles=binding['vehicles']
    require(isinstance(vehicles,list),f'Unknown vehicle poses {i}')
    for bits in vehicles:
        values=floats232(bits,11)
        require(abs(sum(x*x for x in values[3:7])-1)<.002,f'Bad vehicle transform {i}')
    scope={k:v for k,v in binding.items() if k not in ('main','mirror')}
    for name in ('main','mirror'):
        # Process-local epochs and the arm change between launches.
        scope[name]={k:v for k,v in binding[name].items() if k not in ('epoch','origin','sha')}
    return dict(binding_sha256=digest232(scope), main=draws232(binding['draws_main'],False,i),
                mirror=draws232(binding['draws_mirror'],True,i), epoch=baseline['stable'][0],
                sizes20=baseline['stable'][1],vehicles=len(vehicles),active=len(active),fine=len(fine))


def image232(path, app, rec, names, raw_seen, i):
    from PIL import Image
    file=path/names[0]
    digest=verify_photo(file,(2853,2007))
    require(digest==app['files_sha256'][names[0]], f'Stale image SHA {i}')
    # The original 0.17 RGBA writer emits no palette, colour profile or animation.
    blob=file.read_bytes()
    offset=8
    kinds=[]
    while offset<len(blob):
        n,kind=struct.unpack_from('>I4s',blob,offset)
        kinds.append(kind)
        offset+=12+n
    require(kinds[:1]==[b'IHDR'] and kinds[-1:]==[b'IEND'] and set(kinds[1:-1])=={b'IDAT'},
            f'Unexpected PNG profile {i}')
    if len(names)==2:
        require(blob==(path/names[1]).read_bytes(),f'Overlapping image differs {i}')
    with Image.open(file) as image:
        require(image.mode=='RGBA' and image.size==(2853,2007) and image.format=='PNG',f'Wrong RGBA profile {i}')
        raw=image.tobytes()
    crc=f'{zlib.crc32(raw):08x}'
    require(rec['rgba_crc32']==crc and len(raw)==2853*2007*4,f'Wrong raw capture CRC {i}')
    sha=hashlib.sha256(raw).hexdigest()
    require(sha not in raw_seen, f'Repeated image at another index {i}')
    raw_seen.add(sha)
    return dict(encoded_sha256=digest,decoded_sha256=sha,rgba_crc32=crc,bytes=len(blob))


def capture_check232(path,meta,app,rows,tiles):
    require(len(rows)==690 and len(tiles)==(123 if meta['period']==0 else 5),'Bad 232 telemetry count')
    for k,row in enumerate(rows):
        i=k-60
        require(row['t']==f'{f32232(i/30):.5f}' and
                row['id']==f'{1+sum(2*i>=a+b for a,b in zip(SHOTS,SHOTS[1:])):02}',
                f'FP32 clock or marker mismatch {i}')
    raw=(path/'capture232.jsonl').read_text()
    records=[strict232(x) for x in raw.splitlines()]
    require(raw.endswith('\n') and len(records)==len(tiles),'Missing or incomplete capture232 records')
    expected=list(expected232(meta['period']))
    frames=[]
    baseline={}
    for rec,(i,serial,marker,files),line in zip(records,expected,tiles):
        row=rows[serial-1]
        require(rec['run']==meta['run'] and int232(rec['index'],i,i) and int232(rec['id'],marker,marker)
                and rec['clock_bits']==f32bits232(i/30) and rec['files']==files and rec['gpu']==4
                and row['serial']==str(serial) and row['id']==f'{marker:02}'
                and rec['arm']==meta['arm'] and all(rec[k]==app['lab'][k] for k in ('seal','resources','content')),
                f'Stale, foreign or unordered capture232 row {i}')
        evidence=binding232(rec['binding'],meta,app,i,serial,row,line,baseline)
        frames.append(dict(index=i,serial=serial,marker=marker,files=files,**evidence))
    raw_seen=set()
    for rec,frame in zip(records,frames):
        frame.update(image232(path,app,rec,frame['files'],raw_seen,frame['index']))
    return dict(profile=meta['capture232'],readbacks=len(frames),image_files=sum(len(f['files']) for f in frames),
                windows=[[228,287],[459,518]] if meta['period']==0 else [],
                files_sha256=app['files_sha256'],ordered_sha256=digest232(frames),frames=frames,
                source="MetalFX color before HUD, BGRA8Unorm_sRGB converted to RGBA8",
                identity_verified=False,grant_timing=False,blocked=list(BLOCKED232))


def validate(run_dir, **expected):
    run_dir = Path(run_dir)
    manifest=run_dir/'run.json'
    is232=(run_dir/'spec.json').exists() and not manifest.exists()
    if is232:
        require(not run_dir.is_symlink() and not manifest.is_symlink(), 'Linked run')
        meta=spec232(run_dir)
        app232,tiles232=layout232(run_dir,meta)
    else:
        require(manifest.is_file() and not manifest.is_symlink(),'Missing or linked run.json')
        meta = json.loads(manifest.read_text())
        require(meta.get('build')!=232 and meta.get('arm')!=CANDIDATE232
                and 'capture232' not in meta, 'Use the 232 frozen collector spec')
    profile232=meta.get('capture232')
    motion_window=expected.pop('motion219',None)
    if 'motion219' in meta:
        require(motion_window in (None,meta['motion219']) and type(meta['motion219']) is str,'Wrong motion window')
        motion_window=meta['motion219']
    path = run_dir/'data'
    require(not path.is_symlink(),'Linked run data')
    if is232:
        require(motion_window is None, 'No legacy motion on 232')
    elif motion_window is not None:
        motion_indices(motion_window)
        require(meta['build']>=220 and meta['mode']=='nora-photos' and meta['arm']!='GP' and not meta.get('recovery'),
                'Motion restricted to non-GP Nora photos')
    else:
        require(not (path/'Motion').exists() and not (path/'Motion').is_symlink(),'Undeclared Motion window')
    app = app232 if is232 else json.loads((path/'nora219.json').read_text())
    frozen = check_identity(meta,app)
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
    if profile232:
        names.append('capture232.jsonl')
        names.extend(name for _,_,_,files in expected232(p) for name in files if '/' in name)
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
            if profile232:
                result['capture232']=capture_check232(path,meta,app,flight,tiles232)
                result['photos']={name:app['files_sha256'][name] for name in photos}
            else:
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
    parser.add_argument('--recover-run',metavar='METER_LABEL-nora',
                        help='Copy a completed in-process recovery only, without launching')
    how = parser.add_mutually_exclusive_group(required=True)
    how.add_argument('--output',type=Path)
    how.add_argument('--offline',type=Path)
    opts=parser.parse_args()
    flags=[v.split('=',1)[0] for v in sys.argv[1:] if v.startswith('--')]
    flags=['--motion219' if v=='--motion' else v for v in flags]
    if len(set(flags))!=len(flags):
        parser.error('Duplicate argument')
    if opts.offline:
        if opts.recover_run:
            parser.error('Recovery collection requires --output')
        result=validate(opts.offline,mode=opts.mode,period=opts.period,quality=opts.quality,
                        arm=opts.arm,build=opts.build,library_sha256=opts.library_sha256,
                        resources=opts.resources,motion219=opts.motion219)
        print(json.dumps(result,indent=2,ensure_ascii=False,allow_nan=False))
        return
    parser.error('This diagnostic parser accepts --offline only')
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
              resources=opts.resources)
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
