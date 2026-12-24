#!/usr/bin/env python3
"""Offline Nora validation only. Does not launch or copy anything."""
import argparse
from bisect import bisect_right
import csv
from decimal import Decimal
import json
import hashlib
import re
import struct
import zlib
import math
from pathlib import Path
import statistics as stats
import sys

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
CITY_V_BYTES232 = [None, 9571728, 24000000, 1242288, 6257160, 24000048, 24000048, 24000048, 24000048, 24000048, 7792920, 7533048, 24000072, 24000072, 24000072, 24000048, 24000000, 24000048, 23810040, 24000048, 24000048, 6679080, 6916176]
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

# CPU f230 traffic, light and mirror facade schedule. 221 GP fixed tile references.
TRAFFIC232 = {
    150: [1, '098af9e3e2153e6cd848ae1ae4988e78de38fc51c1135c61c74711043dda68a8'],
    228: [5, '2570feb990de9dd4da111ef2726c4474f3518e20ec61b62e5018c1af7b5c5ff0'],
    229: [5, '505b9374053a5dde64e316c65dabbd2fd66890da81e89630d9804d789c4494b6'],
    230: [5, '03fdd65279d7d025b3da86230b64c0d4021f60f730b94b846b5eccf8b2576cbc'],
    231: [5, 'b52ce1e3a49b6cb595e77fff183b8543c294727bd9c704f549eda901fc16fb70'],
    232: [5, '0076360872d4e85993e359a00bfc10ec91c32a22d412339834e7fa4d63241f7a'],
    233: [5, 'ce60d8933055b014d72a0de7c1b9c74dfebfe8050e8b5ec45b6f8a604b24adf4'],
    234: [5, '9fbce267c3ed1a311e19b0844ec028e76d23b10c81ba4a760b473c7926579719'],
    235: [5, '65cf98254d3c51aa65c6563c933cb6b43bcc0946b0a815bdfad18bf0d9e412dc'],
    236: [5, '92b8139dc2eed2ec4db0ac6029737a73569ce5c6bd6b8f4c6e952cfae7ac6ad7'],
    237: [5, '951a4d6c90e9964e9e753ee216b580bf14bd759819ca6f69826927d9df36120b'],
    238: [5, '1f07be155bb375835e1bcb8839a7add4f9460a88e3ed8e1a7f4bfabaa71ef670'],
    239: [5, '7ea4dc6ad0133e98e3f5e2dcc276c7c85a19ec747dec44c2897aa86701853abc'],
    240: [5, '108c788eeb6be31c506c5387f4358019250004a8d2344b18a9dc646f74bf069f'],
    241: [5, '43a3e1280b6f402571899904a9a3668df569ac069b7ea44433b8add50bd23bd1'],
    242: [5, 'e0c8ada7db2923ff3943f1fbc6bfa3a3ac12b22282b404ded92d443c4494b9c5'],
    243: [5, '3171e3c3fb8671ed8b18f4d560a14f7bd3c10c6da335042703930c285b6d95c7'],
    244: [5, '81e03a1503c8ced55d8d943af8479410d88a5f97ffee5c8a969ece29743fb0d4'],
    245: [5, '049e6492d4640db14e81ee4b9319dac9aab9cf920dbd18cf930f477c6c612873'],
    246: [5, '64cbd4a92a305d27beb107e0afb0f234c5587e67589785d786a43ebab804cb5b'],
    247: [5, 'c43740d66ace1ac1131baf99f1c840244fbc031f1d32c2f58908b44cd3d8c491'],
    248: [5, '7682eacf1a19fcfecfdf0aeb96368aeb9be36bf4cd3860be45dfd792a60161de'],
    249: [5, '3e62b64a7b3578d22f9db88af3770f5345e5af73b6345be534f4efce84291af8'],
    250: [5, '000eee5011617c9c5ebeba8e546bea190d4349e3a2f7f9bd522621a4c7cc7acb'],
    251: [5, 'a6bc160c6c01cae096ba09441632208a83ecabb74efe08a140249de7ad93c386'],
    252: [5, 'c8bfc77a9084a15d7046b10c0d3d4841afc821b3671fb39cd9192ef10447445d'],
    253: [5, '198b5b91809d28563963a61c68978d7d568d5ace009f4bc59064eed892667a07'],
    254: [4, 'b08bb85e7ebe53ab1186d443f6140969efed4425e740e696ca3fd8a0cfa694be'],
    255: [4, '248b3685fc41d8d8bc92c2f949bf5423ea11d04b8d1cfdc868b4638702ed9b6f'],
    256: [4, 'fc6d90c615601cd2ba09996ad06b0791ea9b941040b2a3cb90d466574cf14e9f'],
    257: [4, 'ae9eb84e4b656df65f1f1c092a72c1ee639d8ab543b2a87a3f1e5960080bab51'],
    258: [3, '3baaf9c736551912c8468748d00404349f50ac33d2cf8a1223ec8bebb3d75afe'],
    259: [3, '3f811a54f2bda33b20a6988851bbb9498daec6351e35954e00f3a8cbc9ccb54a'],
    260: [3, '433886bc55c395411354155b4f2a5c48e7b56e3d1d90d330f12e177e16f8aeed'],
    261: [3, '90027ec366ba9be260534b1ed6c1d6ddcd220aa11ca49268219a0ef944431104'],
    262: [3, '4c48e9eb8a3ef220d5aca7c3042d3dadf35ce3ace9454cfa1a46512a580ae146'],
    263: [3, '64a73c21b04b6c8317ceabf68b765e20d42d7f9487b2e90d2ec02ec0ff40398a'],
    264: [3, '4dfb75598301fe4204f90ef21162668ef29628b05f6dcd28c7bcb78a46a2248c'],
    265: [2, '9a4c3b675f4d92613a9fd818d62f23eebf704660381c0917ecd58502be3ea277'],
    266: [2, 'e6ea253fe80d1a27080576977c38a6a6bc903fe0004cc731b1de76b9d040c669'],
    267: [2, 'b3654140ec146a65e6e78b699af9201d469f9934d89845e0bee9c07e72a93cd7'],
    268: [1, '9fce4b09da517a1abca2b101bf5ab39f59ffe9a8da2aa62eeb6e666c65299233'],
    269: [1, '237fcb18994cf2ff8b78cab9639806c2462c5b8b18712c38b897b6a4e11e10b1'],
    270: [1, '03343722e361267faeb10ba7fcee5a96d899b606dbc35be8ab30d0dd7cede10b'],
    271: [1, '69c14694ed6cace3f0439fa87f0d4a027b546ca94a156fd21f43ded528c3666a'],
    272: [0, '4f53cda18c2baa0c0354bb5f9a3ecbe5ed12ab4d8e11ba873c2f11161202b945'],
    273: [0, '4f53cda18c2baa0c0354bb5f9a3ecbe5ed12ab4d8e11ba873c2f11161202b945'],
    274: [0, '4f53cda18c2baa0c0354bb5f9a3ecbe5ed12ab4d8e11ba873c2f11161202b945'],
    275: [0, '4f53cda18c2baa0c0354bb5f9a3ecbe5ed12ab4d8e11ba873c2f11161202b945'],
    276: [0, '4f53cda18c2baa0c0354bb5f9a3ecbe5ed12ab4d8e11ba873c2f11161202b945'],
    277: [0, '4f53cda18c2baa0c0354bb5f9a3ecbe5ed12ab4d8e11ba873c2f11161202b945'],
    278: [0, '4f53cda18c2baa0c0354bb5f9a3ecbe5ed12ab4d8e11ba873c2f11161202b945'],
    279: [0, '4f53cda18c2baa0c0354bb5f9a3ecbe5ed12ab4d8e11ba873c2f11161202b945'],
    280: [0, '4f53cda18c2baa0c0354bb5f9a3ecbe5ed12ab4d8e11ba873c2f11161202b945'],
    281: [0, '4f53cda18c2baa0c0354bb5f9a3ecbe5ed12ab4d8e11ba873c2f11161202b945'],
    282: [0, '4f53cda18c2baa0c0354bb5f9a3ecbe5ed12ab4d8e11ba873c2f11161202b945'],
    283: [0, '4f53cda18c2baa0c0354bb5f9a3ecbe5ed12ab4d8e11ba873c2f11161202b945'],
    284: [0, '4f53cda18c2baa0c0354bb5f9a3ecbe5ed12ab4d8e11ba873c2f11161202b945'],
    285: [0, '4f53cda18c2baa0c0354bb5f9a3ecbe5ed12ab4d8e11ba873c2f11161202b945'],
    286: [0, '4f53cda18c2baa0c0354bb5f9a3ecbe5ed12ab4d8e11ba873c2f11161202b945'],
    287: [0, '4f53cda18c2baa0c0354bb5f9a3ecbe5ed12ab4d8e11ba873c2f11161202b945'],
    429: [41, '8731223f4bc713b2841df09c58cab7a5cc1fd8f3be31fa621f33e8876e154045'],
    459: [65, 'bf28c2db7fa2c9ffb5d66beca3dd950c1bbad1c5739bb4cd93b185f24693853b'],
    460: [66, 'f249bf0d32cd0712ae1e6bdc072fbf505436e5391cc16d0b7957f9cc03532cf8'],
    461: [66, 'ae1bd6ab0f805e52fcca444d045fc35ff155e17d090953cb90374e8684fcc39d'],
    462: [66, '56e9090567869f91b0c18f385580c15a814daf20b2f8d8d7527ed1dc5b51ed32'],
    463: [65, '9f0d7a9dc2b6a1251dd6c85600fd42d9bf427b2ff7560922b18336c8d2af82c7'],
    464: [67, '74dc94b37d438f3442d759f63eadbcc4d61b661c88cc44f2d13d2ebcc5f62bc9'],
    465: [70, '12d06f0ba49cdd6737126e1f7a2a94317cf7ae41c97602ad154f9258f12af5f5'],
    466: [73, '3f2ea4fc326092ed8b2b9a51b526da5d350f3d29d34cfff5fa5c9b449fcf90d9'],
    467: [73, 'fa557e77e6b89e4e72d928b28bff60cafeeab6c021ad480137b7789451c0dca9'],
    468: [74, '78ff91d0e327ef97a8d95be992254ff38e413052d56cad094e9f973e2901c67b'],
    469: [75, '508704e074bd4b3c9b497a3d582500104bb312765d811296d2ca38b2aa44e26b'],
    470: [75, '2efef92c8d4db6a383d3977ae115ad640c6d7b43c929e09a2520569160112932'],
    471: [76, 'cc365fcf0aa946df57deef687e1c041dcde166b240db3c3a0e8d9c1335237cdd'],
    472: [76, 'f3774a7952a4384395ddd00d5dedfea28d6deb230725d05cafac30a0e641c8c1'],
    473: [77, 'eb1e12072ad075bec1299061922a12546d226ca683db1c72eecaf65d8750653f'],
    474: [77, '2d30784b08ab84b6084b37928ab64ecbf9fa46910415020f01286d8e609803ae'],
    475: [77, '72e2c25874c67e8329363462b7e0f3835aa87ce24e6ab43c91f67d5162eae629'],
    476: [77, 'f6b3b932753449445cd7d9adb4edb42aa62d38f213cf4f27124cad81776ac3f0'],
    477: [76, 'eb79bc2ecaca15785e9bc04f3072b9892ab59e7c91978d63e64c860c271e88cb'],
    478: [76, '3d65e9476c2be77c36e3b89a336de2b6d211a59c667c90860387b70c832b5b50'],
    479: [76, '95881d86e8d72541ed5852e4285b941473328a89bca1e0c24dffc108e185298a'],
    480: [76, '05f9ace92acd8a00b6377e87f8a80c11749faf9bd882395a8b177cb096ced3de'],
    481: [76, '071372be722440349fa55812d2eae3b938184ac332539ec80782941c8e9dd8e0'],
    482: [76, '93b42a19fd8dfd6a621312a74439d5d6c1728a43b334fbef898b2b9796c3b712'],
    483: [75, 'c7a4dad3db872f35f4cb8dab0820904e3b939bfe4921785492a2c32768656538'],
    484: [73, '6f9e10877cc07eaf1f777446287f4214e23cc0dcb8a1f3c303a52c65d3eca881'],
    485: [73, '0c84c169f55b86060339230d4489635772922e90068c6d9c473ab287b350922e'],
    486: [73, 'a541fec8f5a703994cb30385402548752fa374f2c534854679ed0252ff48773c'],
    487: [73, 'e03e4ad7b33dcbb4c37244dcb09859f503bd9d1134b8bd88e993b5d42498fb76'],
    488: [73, '90c3b55e43b8974a22edfbe192c59762794ee895a98beb719df4d8d5a1fd0834'],
    489: [73, 'aba22e8fa9ef256e0f2540e762fb2e0dfd605f72af85eed88b1f58e7304674d7'],
    490: [73, '8a723662389fa3a4facbaca518625d9bcfcb916a747029192f4644b0bd6d5a1b'],
    491: [73, 'cde14c5884d59b100a9234ca05a6cee8229f995081e2edc87ea83ed5bfbc6f3c'],
    492: [73, '2fd36dac37184d0ddfe5b10a6e58c88c8a938d4300a99fba58fefed891f6198b'],
    493: [73, '68cf2d1df9ac6e171b2db85054b6c32ea596ea98c98714810deb7ac3f60ae865'],
    494: [73, '952573e2892326e96cb709054f0b6a261968f0eeb5ce2338559c6f2d656ef2fb'],
    495: [72, 'b459620c2386a5ad11d7cfaca5174bb9930728fdde6f95bcf2240873a9e1c006'],
    496: [72, 'dd4348b6c31520ec2cb945ec12816e0ea3817841d54eb982553333782d824529'],
    497: [72, '8311a1800c62036fc1bc85f0e2857277475099bc1acb9d27887c723eb3f74f7b'],
    498: [72, 'eb3015d3768ef1cb6d29e4454dd8ec50ae931852f49fa85a90ee1f228aa1d230'],
    499: [72, '244774e611d23e77718f350fafe9937a6ee6a7e75689f78fb838663f85e6a87a'],
    500: [72, '48c682e39ea3f14e75a1e89bab220b37047b7a55c930c9d786d935c5076be333'],
    501: [72, '582508ff8bb8a17ee95297bf00c14cdefd6161070869870fa1b6075e7176424b'],
    502: [72, '791f7bf6615e0a3473ed30392a499720db1b270fc3467562c6b6f4c587af03a6'],
    503: [72, '5cd6d4dcc1b11619e5e228b0ac65f487fe87b25dd67c084906a50df0dce4e1a2'],
    504: [72, '7d2acc1454d65d9a9e935c9deb4af3b79e488edec71ceace5f97faa86d7e33fd'],
    505: [72, '43e4558a34ec0e8a29c65817e037688b8da6639f38f2880143bd1f001f901334'],
    506: [72, '2ae31d0ab16654a9d1d381a5d699a2fa87c32583bf8f58bd7c4ea0217b513de3'],
    507: [71, '0fdef13f9c4728173f583514c096d5980fe87414eb19d38998a06a1c8c743a9f'],
    508: [70, '8753aa27453ea06ae90ef851d0f37151efb0d330eb954188e7f4285f3a391e23'],
    509: [69, '31ab78de4693e0fcaeea404f06ca240925997fca19fe870240414427d5bd0663'],
    510: [69, '143231385fb4f3a2a8acd94acde4d377ee23b49a01c60ff3374c089288b730ff'],
    511: [69, '8a1c10efe00b931c7a8feb290182653202d8690688fdf1ce23e0e932cae6bbd4'],
    512: [69, '20de40af353e6f4f6048da5bdbdf18ab52ef83748c1ca992d6acddbf992282da'],
    513: [68, '02e155a3ad26895c203c40f48037177b48b87cbaadff7648f2ae2ccb3882275e'],
    514: [68, '17e10e2403bf6e71ce58770799057b25ebf0da725df05a7223d366c8df860af3'],
    515: [68, '8f7a40e65bdd7d07c684cf1140757c1e071bdb334ae75ad03ce06fee9bdf26ad'],
    516: [67, '68ba8cd6f28dd58794aa3cdf4ed881f1edbf6942c880af2d8541696784a76f18'],
    517: [66, '3a338aef308ada9b9c1b29a677f4b46ee724e172f19d068f815d5e2b6cccf471'],
    518: [66, '17d070df4754d4db1d793e639390fb3bbabfda020a14aed76fb33feb9c2955bf'],
    549: [10, 'ca3bab54706943d0c0517bd7231c65c56d761f597276205b4aec89164068cb53'],
}
LIGHT232 = {
    (150, 0): '66cc95a1d6befb02215942c76cbf040d6212a898ac3fc16fcfe61560c98468d1',
    (228, 0): '7ff8b9de9c124821d5e703840970abd1e54ecbd16d82006261e3d5acba6b06ce',
    (229, 0): '9857f2126b83adc51f394b0c1192c2d8752d066f1a4aef2da5c9379fd1a1400a',
    (230, 0): '5e98763a23d31418056bd623341a21c3cd85c66a14938a3d9d5d1121ebed34d0',
    (231, 0): '419cb997e8781405e81368c73d6d27ad507cf724f00377a176feb7f5c5ec66c4',
    (232, 0): 'ffeeab54a2ea4bf294dcdff3525e766c0addedff1673c1adb7e8ecc861f93c8e',
    (233, 0): 'fd5bd67cb3c5b63fb1c901aad55fa4cf1c38aeae7b2b31b69c6fba90dc2cd181',
    (234, 0): 'c8536a63cf669a0c7be68548025c2e0aefa7745e84866987be66bfc305576581',
    (235, 0): '9fe4fda215d88fcf870deb2d57291589afbd1c730942933b9a35b6d70a543db9',
    (236, 0): '61769f2592c96599b6d15f57decddbc80db59956dd17fe2843c9fedf086f2a41',
    (237, 0): '013c62c3202ab1abda58163c23eb77b357e55c94eef2d50a79d76c5c5028c1b9',
    (238, 0): '34eaa19f9ab4d382a3cefa6127a5af9f39db92322b4372bc8ef42e09304cddfa',
    (239, 0): '2943fcde2ac2b103678cea0ed8f8599f9ad788d4a0860b9df3946de99f5cc677',
    (240, 0): '4eaf2f20ce39b6c26733107031587a441114ee8010c6cf99311d4c986d9ea89e',
    (241, 0): '6cdfd861f620786dd4263feea0cc67faeab958e9d860c40b45e23221e88a2996',
    (242, 0): '0da8c7dd0d7476108d5b6ae0ad43cc510804f16ba34f578d9c1bb813b11c95e4',
    (243, 0): 'ada1c1f98e030982479b23048eefff2671ab0bd08fec8c5ea83d8c2581df1eff',
    (244, 0): '3fd5d8fcdaa3007e769e29fe09803f5aec4d62051b829ef1260e848fedfcb5e3',
    (245, 0): '13804dd2211b5c376c38808622fcc08a998d8001b2cc5bf325e90f202bdb5b7d',
    (246, 0): 'caba2743a62e77e79b6ad970b8c8984c63bbf58c6bfa85a88cfc4b8dbdd05e26',
    (247, 0): '1f3702916c1f4d13085f44cec37d79a548d7ef8a9bad480e57d6aa41ccfd1dc0',
    (248, 0): '49469e8c001536abbce8973dfaebe56218ca79a2c55c88b9cb750b8e4370511a',
    (249, 0): '0f257f969b212f0c77649c9d907cbbe2d490ce00cf14e04292f8a6cda704c621',
    (250, 0): '8a8ded188f9d09919c929bcd15782a843f52869d86f117be455b77465837c912',
    (251, 0): '5b89f46de519e2344bc6a70c6cbbd78739c514dc0f46c97c90585ee3c688394c',
    (252, 0): 'b245dee25b7694a84f732752be3a6579c5d5aa4df0dd50eeb8a7292a83c204b7',
    (253, 0): '88c2940acc98679f7f9e9cb53a99e573520d6733c4509af5461dcef9676308a7',
    (254, 0): '23a2f4e857b4b40a51459beb9418ba9e2a5a93a2fe1e24bb39fbe723ab97c86d',
    (255, 0): '565497590249e93e38ff9d277078483dc125587e2f7e91ed934af9b88afc7233',
    (256, 0): '8f67747449a6170e888c984720312e3123ec4e74121d119bc72999e97aa96076',
    (257, 0): '09ed89522a7e5db4d5c66af25f918e86144c902d0143c15b9caed74eb48d89ae',
    (258, 0): 'a80b03922bda8ea7a638601ba36ed00e5ddc9e1b036531049549ad9d8cfc9f4c',
    (259, 0): 'c0a0de81eb63db7834a7b0288a1f4cffa345d90adda240a5e81ec29248323073',
    (260, 0): 'a3f02c68f597c2b7c7cbe7e5deb0b0afff52a71d065939038c8146739d220334',
    (261, 0): 'df13c2a04bfd734245493f4194d067fee8468b6f47d70a1d0890dad40df946c6',
    (262, 0): 'cbfba3ebb91c652c03a9d0ba418136dc21fd513b641f179f5c1c23c0fc934f01',
    (263, 0): 'e28583ff9101c65dab3f74eb5048c60ee03e0e7b9d1b335137d39d39f26dc0e5',
    (264, 0): '2bb50776f868554584505dd0421468cb92305980a905d1d600cd3fc5373f0916',
    (265, 0): '2df83c5448ffbb81cc24e108f5282e64648ea9ea19e4672d9bcc51646b2f0ceb',
    (266, 0): '407882a383c3ea66408dcd833042c207d426dc72f2d562d22942ca19d68579dd',
    (267, 0): 'd7fe357659c6617f3050e964ff22925773754296889af4849f3db4874789f3da',
    (268, 0): 'a0d5107da64cf6e51e066a12e4bc42da0bbe3b134237100256cf793654eb21b5',
    (269, 0): '66bcaf1791e5cacba61558afb9bf7553878d66d9e7dd10736b863b6084e06dde',
    (270, 0): 'f94cb4838d66770459b87d9c213b06fb1f13b9872a1d69473713e0c3c8d7eac8',
    (271, 0): 'b7102997f7936df5a43dc69c84180979d60f7c30c56ee5a86f1d406dcfd98d92',
    (272, 0): '6f29d02ebd54cb85e4c1a8f6429e44aa767fcdae48b49acf5fe68d98302fa8a6',
    (273, 0): '54962e94a5bcc8980d57a20e1ae82974580bc23510bc2ed5e85016c647ba97b5',
    (274, 0): '1dcd3181f7eda4267336df519fe639f437d994b80c60618541bb5241c2d45483',
    (275, 0): '66fa9a589022ce4e783b298ecee3d41cfa58d0132fcde68b432a49bf22691f9c',
    (276, 0): 'cbf1789ba10fb51a2f8e44f2d6ff4b9a3e1516b3b98d71abaa1ad3d862b25cf0',
    (277, 0): 'f8ea243d563b3c27ee9bc7b41ba60884ff2606109410d9f75ec47de8d7a17440',
    (278, 0): 'bde75c851ee627e673fad2f4b5f995d6b393940169cbd0c40ba481e252e2ee4d',
    (279, 0): 'f66c4b9bf29640bfc337ca8b1bbd8e7d161a6093428b1e11129d2f89c4e0b2a1',
    (280, 0): 'cec15b8573a8976edfd1caf8142b11faa7ffcc73529ca45fbaa95877494d3e3f',
    (281, 0): 'c15cfa93bbec8fdb13d213e1aa6962f0dd49b3d5fbd81028a47576bad171ce49',
    (282, 0): '09f715df28da30507155376c7743f66d131af15e095586f16711df9b19830ca1',
    (283, 0): '3f2031e662c427348b886532524082181a6f4e506baae1992d6717a44b0c856d',
    (284, 0): '4b4684c1914d5edaccee44f794f83639e3736c13b31c4b7427ae66cdf94980ed',
    (285, 0): 'bcf5f4b81a8fe8f88245a08fcdab5201d3b609a55f94cac67c78fee61fd37250',
    (286, 0): '4c7d68bd28c309f9836b591f53f94984612bfaded7da551fd71d5094aaa213a0',
    (287, 0): '81581bf5b361db28fc32111b31d84b72a6703056d6e99f6ab9336e304949a665',
    (429, 0): '504943bbc90df2da8e2364afb9a74766aee92d4b946f7d238d13f0976496d0b7',
    (459, 0): '26c2f38036c4946e39b6b02d35663448fac5474e7a3fadca39afaac66c2d0d56',
    (460, 0): '10d651bbe5cd8d9cbcb2504f21c91be00c598ec7b7be65f3646f3d2e456ba203',
    (461, 0): '1e104a8f2504d840b8dee257488de0f07236fed551a0be51803cbce79cbdc30d',
    (462, 0): 'dedd634a4097e2c9165956f8406a759df712e64dc0ff85735ec935e4d4cc5e3b',
    (463, 0): 'a3c47e50e54a93a33c409025d7855290484717217a91960f6e7c17f336b3dcbc',
    (464, 0): 'ec9cae6874ffdb3fee54eb6fca7b4c4fe198a6c2241fe5fdfded421344c79e2d',
    (465, 0): '576ed855485903190da359ca9894a77119a8e89d1969cc70320f9930229dab10',
    (466, 0): '3d2f18c5cf3317e3835f335662aeed263c8c769773a2de5557699b81730ceced',
    (467, 0): '16d1080d0618a38680d1fd98f315ee885c358a228cb8ed1f5da7789f6b65583a',
    (468, 0): 'aae92bfb5f07ff8e40f9b2fab262a05774a08051876c7265b485aea770e37f09',
    (469, 0): 'd1d73827f9e93fd5cee1fa4a2c667d82072505506919d578da9d540724c3b9da',
    (470, 0): 'e91087efe95c2777be1d2f60d6232ca730cd91f24d387b5ecd83bd230f41214e',
    (471, 0): 'a6fdec758d65456a41b33dceb8d1d5eca90ef1f46a9c2c48c55bfbce9e2b9cce',
    (472, 0): '1a508cfd8482a6d1423a196ce3f7c7aa2e9c6b0f7986e3eaa4332aa8e324f46c',
    (473, 0): '0ce3af22943f12944951ea19f272780b15de73d2d56f6564c1e4a8606cc87bca',
    (474, 0): 'aa32c427242f1c19536fadd042005c7503a05117af74c3ff5235e0075ac67d0b',
    (475, 0): 'ec287b2dd1e791193bbcb16fd74b258cf4ddb529b4127a209536c35c88c668b4',
    (476, 0): 'eeadb819f714e861680be10765c7f6ec5fddd436758f8cb72aa71fed21409854',
    (477, 0): '3b0ab3c037a76acfa7d71fa494058e7cf98fa2591ea41b820bc5cd685bd5af9a',
    (478, 0): 'addb0aa9dd5d2d7902e89ff6b1c86684461ed5e7ddee53e5eb4e9f3cce48dcbc',
    (479, 0): '5db13d860b12036442049f478d926136bb4d15a05cd65a8b21999b0c21844065',
    (480, 0): '48c2ba3412d0700e4d9c1f8b8bdb500ffe106972c4a541d1e50abe3b098d62b4',
    (481, 0): 'aefb29c858d2c6006f37667790582ab3590b597d83668145ecf041d4ab04b7f8',
    (482, 0): '786b73de8de29a22aeefe1fd451a786de9c34ee84161c854415a79d804ad9214',
    (483, 0): '8f4d0e8cc9a0f43409ee9b799ce1337f7145af7a19c87a4d0a303e1743bfb6c3',
    (484, 0): '289472baa7ef93689fbc132dcd17010d3b1dfa238444de1e093c91ed4cb725f7',
    (485, 0): '1840d771a50aef8dbe2e6f0c3a144f65d976438a7248683f512acbf5e454a01c',
    (486, 0): 'd0394a2033f6097695c7503565e01d2465239e62bcdeb3492bfb646381befc53',
    (487, 0): '39fb2eb1d9559d54652ae84ec1d87ef0aae50f6c14279d6eea88d00df510d754',
    (488, 0): 'f145e7eeb1a83172c728a09521d48d2f189353445da168bb1104f4326a5b2e72',
    (489, 0): '3ca7df9c0ae0013ce8a90b1f905f7760926455d6d4a9bc4d9d0126e7f6aad961',
    (490, 0): '984680412f7444799df52db060fe685e980e2b2f3353e8c659aa3bdd5df89299',
    (491, 0): '5ac46864244532a984338606da460c6e58649e266010b1e00d32e1b5a1ff7dcf',
    (492, 0): '8a2b0f22741a021288315029bc6afa613fa8e7f6d829cff1948069e7baf962e0',
    (493, 0): 'a4a7e28ed96a6ea38ad65a20108a1de5e2c3613943e3f76ffa490e8bcade0ef8',
    (494, 0): 'f0f0a008155d2467ba5c03d8633fbb466396278e3586d0fcf8744f9e93aaf846',
    (495, 0): '1a5b983d4fdcc8c99919902a4130a58c18228b81b27355a87758f149bf62b399',
    (496, 0): '33ec761587b9b581ebf3052fc3adb8d6d0143e3c374843e334d0b615a7f0d9d1',
    (497, 0): 'fc5a21a24b858db502b0381d9f5163978d24d216544a0e145b795f60c01e3dc0',
    (498, 0): 'a789bea90e18e716af58e5e5b4dde0934543781af7841ab404f6088bbc887aa0',
    (499, 0): '7170cc3049cc6df6a0292d19f118b88b3fcc2cefefb5a3d761ccd441491a9c05',
    (500, 0): '9cb8268e89e775bca5a5115b4ea2352daeb66f3a22bcacaa33485dbf0b3a42d0',
    (501, 0): '8c56558c562d3b6d7ca5ff57a29760cc7c6393660fa946af67f06c4ea1ffb814',
    (502, 0): 'c09c0337ef45566e1c93b03b60a2229b7773ff544fec3a4978f813a6b58f278f',
    (503, 0): '808f0d743e586ada9f21e201cf457b384bd8433b6fe2c571fc3537a3d5a9b7c1',
    (504, 0): 'e40822ae559cce213dd339c37d6a84e16a41a18f1aaa967dbfc72e74b447f9e7',
    (505, 0): '9d10183d8484b845724d6fd87333d16389b2e09e5025f797fd791e6a4ce54b00',
    (506, 0): '517204e088b2c0ffdcc55d86321aa081e010a310ad9603e9dafe8c79b5fb55eb',
    (507, 0): '0394b3f15eb93cd73fec926b765ad19074335949e8f757febc73f6a902daa706',
    (508, 0): 'f9c36c4e0ea54b87bab89792a898f64b04473fc6c62ebf74606be823d8523138',
    (509, 0): 'cb87a64fa7db9660b2e939be4a0d31f538726f6c28a8f994a112142826fdfd9f',
    (510, 0): '4210ec05f49f7b95c890c3cb3a4c428f016e766d5ba3deba57a643690469d93a',
    (511, 0): 'bef114f750fe8679baa544bd7eeeca289376422a74d4c75fa95273640e24d505',
    (512, 0): 'e2bbb8396ec819efd9467a300eda743a8cdc5450fdcaa5960a9cb8f158ef723f',
    (513, 0): 'a2a595ccb04718acc8e03acaf23078b43e363460d4d24c01f578f4d42a92f811',
    (514, 0): '1c82dc84ef5456f1bf96f98fc0770e27ba70b59b02c0979ed6663533a982370d',
    (515, 0): '592c30093985d60503e637586a3a410d5b30ddc973ae89fcb7de60476ed0d472',
    (516, 0): 'c78f3e4fbda45deab44b9117a9e7b751f53019fd7e9459107171c8ea26585e7c',
    (517, 0): 'eec7fe121cd4c749e40830d8611170edcba8fb0d8f5482cb1304b70d232ac919',
    (518, 0): 'f68d3815e10e52da08b6cfef29c1f5a8298d69727729ea31b33cd5e9a28ba585',
    (549, 0): '45c874d38047b6b3f818f78b8a5a7ee97ac0d25673d641014fd51c033697ca5e',
    (150, 1): '9f6b323f7e2fe72cf757e884741002206138f2bbb3a7b97fc3b42f0c38517bd4',
    (264, 1): 'df9a05996eb1f19285a5eaad5592071942816dd1d895fadcad651385b07951d9',
    (429, 1): '4d9d44c864ccc7517e089309e16d4e3c1377c8db10a1cd414c3a0f197a5cb88d',
    (504, 1): '50fb6b711d2b06ad968018ed47c70c50135f771cc9a19c581f11475fc5836d51',
    (549, 1): '4675016a9accd22b789452a886e1a81a342a2ecd0ac776b7e93bcafab7e724b9',
}
FIXED_TILES232 = {
    150: ['7bdae0ebbe8ce66c5c616330bdfab5006443fcb98defdf1a9b02a05760eb6bbf'],
    264: ['6775b698ac57ac4d32a3656c2c164ba158a214057dce995516db3deb48ac226d'],
    429: ['44678c68e5d657ea9ab3fb463b99c64f0cc9c35dd7625c470edcc2ba4b3810f6'],
    504: ['3ae2db010b63194dc0acebde20e7f1802aec666e23dba77e8e1f433ae745164d'],
    549: ['a8347f48ac41864789599e0402479c1d55c29419d2004b0113f12279153ff023', 'd1955fe7d888c4df82dff4b64e2ebadbfb7fc9879aaf268283359d5565a38ea9'],
}
MIRROR232 = {
    150: '908d76d9b084127fc162eaa9360ae2388cfba35fca344731d545fc8991ff7141',
    228: 'bacca88a6a36d4ebddbbb3fddf3b1652f39e30a9d000ae77f9560f4fba3b0996',
    229: 'bacca88a6a36d4ebddbbb3fddf3b1652f39e30a9d000ae77f9560f4fba3b0996',
    230: 'c637307160c332960f4f983ad4315fe4105edc809c1c3173a72d201ff9fe29c6',
    231: 'c637307160c332960f4f983ad4315fe4105edc809c1c3173a72d201ff9fe29c6',
    232: 'c637307160c332960f4f983ad4315fe4105edc809c1c3173a72d201ff9fe29c6',
    233: 'c637307160c332960f4f983ad4315fe4105edc809c1c3173a72d201ff9fe29c6',
    234: '24fba923c1758b70399f4cdffb6324321042b4c028601ef8c570ade6ece87017',
    235: '24fba923c1758b70399f4cdffb6324321042b4c028601ef8c570ade6ece87017',
    236: '24fba923c1758b70399f4cdffb6324321042b4c028601ef8c570ade6ece87017',
    237: '24fba923c1758b70399f4cdffb6324321042b4c028601ef8c570ade6ece87017',
    238: '24fba923c1758b70399f4cdffb6324321042b4c028601ef8c570ade6ece87017',
    239: 'b17a95046456dc1368f01f779e719336f0e6e759e80b29ac8c78360a1dbdd572',
    240: 'e9b434af035c66a2676d66f743248228c1a0b5f74bfeba1083e5a9d2465e26ee',
    241: 'e9b434af035c66a2676d66f743248228c1a0b5f74bfeba1083e5a9d2465e26ee',
    242: 'b031c896b9878c0ada0a8f4ac0c6e0841f2fe3e967ed4a4e882bf28ea8b72d2c',
    243: 'b031c896b9878c0ada0a8f4ac0c6e0841f2fe3e967ed4a4e882bf28ea8b72d2c',
    244: '0c1f8e6c9073286ce185fe6edf5d79c2f8c640eff63846e90abec364e8200359',
    245: '0c1f8e6c9073286ce185fe6edf5d79c2f8c640eff63846e90abec364e8200359',
    246: '72a7dd84ff1005cfb9f68936d5004008b46b77f33af207a2617e1ef0c3ce735b',
    247: 'a18177dc2959b83ffca34a8d140dbae6c2d8359a8a5515a95a475776c38ccaa0',
    248: '53ea6011b1d10e86a7414e8b602a210471f8db0388f2d1a5f475942f702e6f99',
    249: '90e59df5a7c3ae5d4725f9dceae02d3505c7330d6795ff8c8f95fc4d47010391',
    250: '6dd31d9dae03e85800370ee7b90fd1d510af393fdbf7b44ae0ec8914ec44e45f',
    251: '24a00cf08af75b2ac809d6eb990c72ed17d4e18b93069e56b5f6185cfaab82f1',
    252: '171d7b2d4bb03a5b3efcd14dc3652d443d47fcb7daeb9accbe7473b3ea04cbf8',
    253: '171d7b2d4bb03a5b3efcd14dc3652d443d47fcb7daeb9accbe7473b3ea04cbf8',
    254: '171d7b2d4bb03a5b3efcd14dc3652d443d47fcb7daeb9accbe7473b3ea04cbf8',
    255: '607927b50f0008144f737f32f8cec0a71e888ea73973bd970d313a25ea505244',
    256: '607927b50f0008144f737f32f8cec0a71e888ea73973bd970d313a25ea505244',
    257: 'b6854f40fe62898ef019b55414cfb1ead4e9aa95752c6aa4088111d7932efe42',
    258: 'df0f1bb261cf757951c0c4749826a15796b543a352342caa5c5182ed1081fc55',
    259: 'df0f1bb261cf757951c0c4749826a15796b543a352342caa5c5182ed1081fc55',
    260: '82e918f34c6d6d5d8317c4178f2f4ce418327ecd3e7ab534d97a929e844a703c',
    261: 'd963be364bfcc1b8f128367fa2b77f2690c9d460ba6f0f31ae7a098cc11f1b31',
    262: '172b9b363a1bfa00f6c57d45228834e952ad3df6377c8bf2a924d4285aed38d6',
    263: '8a0248f3affc639d0ddae46918aa6cc17cce2b4e9116a78f8392f13e1f7fb9fd',
    264: '64dcfa2744b7dbd04add26239728e0ae58b504f57e1cced2f8d53b9de56f4f92',
    265: '7f82725671ab4bb5c9ec9e818efc066c1cf88129e48b4532d3b7acdf529e3dcb',
    266: 'fb85a3106c86ca2b3da68307a9393d73adae830d6a0c527b89025f277fe9c6d7',
    267: '42c5ae077823cd73db4d9441f1583e2a2c6e69c4afc5344b7e4eaec185aefccf',
    268: 'c3487e988f386c98a8986a5f3d30bf4823c1523500cc40114251bc3712bd76aa',
    269: '2ce6b662f48450c52814bd5fc149250e5ba2ff103e6c6540d557477add0de996',
    270: 'f402f973dbcfe388f2fde5d550bc3cf20bf7d58704913cd47e39d436185e8aa7',
    271: '22177b0f3aa04a28112e6bda0d48c60cfdcd67e7baac09679bedc8a2504a6899',
    272: '22177b0f3aa04a28112e6bda0d48c60cfdcd67e7baac09679bedc8a2504a6899',
    273: '25dabdd92c68c1886c322801c7a2a3e2ed55d4c76270d81a2854165b5ff84b25',
    274: '25dabdd92c68c1886c322801c7a2a3e2ed55d4c76270d81a2854165b5ff84b25',
    275: 'ae3191a79cefe1103fda53eaaf6fa980afd4477f4a1268d64cb1783c7105327a',
    276: 'ee27f21df7862590b457725bf1f75f83a01a66f0bb3ebea5db541c09a30c3e82',
    277: '6d4ca662d3279fd04b712299f77f2c58706b7bf8ce051eca9df38ab9affc232c',
    278: '1646bce0497f66f5312bca289dc7e79b828a852ef6cb0b2293a5ef47df9d4543',
    279: '5cfacf7c062cea3d5ac14952d15e1e5245b73588a753006a8d3e2a48d7690ca2',
    280: '7a614f9a8d844276ce978acbd0734f35a83c8e1fb16d9031d29d26bae764b1d7',
    281: '731acc104edd95ae536d9ce67d4bd27e0f2db966c5c7dafebcaea6499ffde3cc',
    282: '78edb8ef0cbeb54284941880fb639f090fe615762f14f59fa9540bcd763ac0e3',
    283: 'a676b5e7ee595715f8e82c7b5d9132d1b7eeca441faeea4120140dab651e6dab',
    284: 'a676b5e7ee595715f8e82c7b5d9132d1b7eeca441faeea4120140dab651e6dab',
    285: '84587c89108a1c7d305bdd68925ba41436dbf473a2b7f220714fdca3b72bfa0b',
    286: 'ab70cd09b81fc8d580b2c86d91c9f91d20f2dd040afcfbff3f0e1e4e70872ed7',
    287: 'f77beca7441076d55898be67c6e74e8600847db7296ee62233233e62badc9408',
    429: 'c0fb85db6c8c0c9a4dd55a85a695b10871ff27075c48b9d07cd6546fe09c64bf',
    459: 'e57696a1ed26d6d6aaefccd09549e30bb7b4df539168e4fbdadabfa8ed435665',
    460: '6d3a050d355b2d3c5a425d1a555e158a470e3589a093804c357bb41d5dec65ae',
    461: '22a666d7b6d51f47f8c2b70ddf204fe2a8af07ed27a1be1b32e2b3fbc0134d4a',
    462: '22a666d7b6d51f47f8c2b70ddf204fe2a8af07ed27a1be1b32e2b3fbc0134d4a',
    463: '22a666d7b6d51f47f8c2b70ddf204fe2a8af07ed27a1be1b32e2b3fbc0134d4a',
    464: '22a666d7b6d51f47f8c2b70ddf204fe2a8af07ed27a1be1b32e2b3fbc0134d4a',
    465: '22a666d7b6d51f47f8c2b70ddf204fe2a8af07ed27a1be1b32e2b3fbc0134d4a',
    466: '4326c0c4826f3bd4acfc06dbaec954f4df1229744044aab8a7a9d42f5379d165',
    467: '4326c0c4826f3bd4acfc06dbaec954f4df1229744044aab8a7a9d42f5379d165',
    468: '4326c0c4826f3bd4acfc06dbaec954f4df1229744044aab8a7a9d42f5379d165',
    469: '4326c0c4826f3bd4acfc06dbaec954f4df1229744044aab8a7a9d42f5379d165',
    470: '03fa861b80ea014862960f5216150945a5547b4435a998d97fa59e902cae8ef4',
    471: '03fa861b80ea014862960f5216150945a5547b4435a998d97fa59e902cae8ef4',
    472: '4527d5a5988ee9ab0c462a48781d219be8487a6a23f5fba9e63f6e096fa0ff09',
    473: '4527d5a5988ee9ab0c462a48781d219be8487a6a23f5fba9e63f6e096fa0ff09',
    474: '50edd58823b51810aa67fcf488f18986921b685be4442027818f244ad70fee01',
    475: '795555fb8843cd0bc3fa1e81fbe1060eae40873769fbdb50e5b683a8c24fbfbd',
    476: '795555fb8843cd0bc3fa1e81fbe1060eae40873769fbdb50e5b683a8c24fbfbd',
    477: '66f479cb8f7e901661ae965b5a4ff4199a0e2170eefecc37274b3e59c664ea98',
    478: '9c87e05563ccd5ef8af5148121a597b8d7681f10c37e50fd6029aba7469ced51',
    479: 'a787c47f86341585e01d901d83bb8e69c8d6d8b7d0be6e173a1893879b269a14',
    480: 'caebeb67f20af61bdb96bba43279b40f64f77161ca1a4e9ab3c337c304de95e8',
    481: 'caebeb67f20af61bdb96bba43279b40f64f77161ca1a4e9ab3c337c304de95e8',
    482: '23df75a38d2e033ff14333642399b3d644c440e7056c5ebd2c9af7d388e62672',
    483: '23df75a38d2e033ff14333642399b3d644c440e7056c5ebd2c9af7d388e62672',
    484: '23df75a38d2e033ff14333642399b3d644c440e7056c5ebd2c9af7d388e62672',
    485: '23df75a38d2e033ff14333642399b3d644c440e7056c5ebd2c9af7d388e62672',
    486: 'e4b6df14bc02a82f69272f5dd157ebc0cb4b65e6ea80d830280fd70dc2abe678',
    487: '6d19ff25f8f563a5865e729873637e7b6e004c834bb29a012036404ea64bb50b',
    488: '208e34e4aedc525e4be3beaa86069a786a7959c5f241d5cef66cbc96ae06a430',
    489: '208e34e4aedc525e4be3beaa86069a786a7959c5f241d5cef66cbc96ae06a430',
    490: '25c2821e8a03a06f6833145c361f835b788a634208a96e4336c46ac3d12a3f0a',
    491: 'f83cacfde15dc3506f37b38e6451491856def84a04f2c0750cb064632a14956f',
    492: 'd8c10a74f68f346a85c50dda1e4d731146f11bb2b8d12ec752a2116752ed9450',
    493: '12f0c183cc29bb8b61ed789a077f4fda5488ef459d12c41f147fe751db7d306e',
    494: 'fbc5e18bd99a41552bcf761b667b59f3c4844128298192d69c05f7ad42f014ac',
    495: 'fbc5e18bd99a41552bcf761b667b59f3c4844128298192d69c05f7ad42f014ac',
    496: '8b9da0632e0ecf7d80ad9b6e2be2b62ee164a748da249e310c19a6462f54c07c',
    497: '8b9da0632e0ecf7d80ad9b6e2be2b62ee164a748da249e310c19a6462f54c07c',
    498: 'eaeac01b0292cceeb651c96aa911720a55e8fb82f451f56177ed3b783b8a233b',
    499: '0b2a333b6d86424b94d6d277318496f3de2cd2f2c1a6196d6ae1aab46b880983',
    500: '871166cdbfcd593cc5fa394d4f75e5c9866226c944da408a56b798f8447a0e46',
    501: '871166cdbfcd593cc5fa394d4f75e5c9866226c944da408a56b798f8447a0e46',
    502: '871166cdbfcd593cc5fa394d4f75e5c9866226c944da408a56b798f8447a0e46',
    503: '3dd27fa57c4d1162718c0eeeed904036b84c28735de72cadffeb5b96aba669d7',
    504: '3dd27fa57c4d1162718c0eeeed904036b84c28735de72cadffeb5b96aba669d7',
    505: '3dd27fa57c4d1162718c0eeeed904036b84c28735de72cadffeb5b96aba669d7',
    506: '3dd27fa57c4d1162718c0eeeed904036b84c28735de72cadffeb5b96aba669d7',
    507: '3dd27fa57c4d1162718c0eeeed904036b84c28735de72cadffeb5b96aba669d7',
    508: '3dd27fa57c4d1162718c0eeeed904036b84c28735de72cadffeb5b96aba669d7',
    509: 'e20a20dd00d67d77d8cdc9b0c19fde5e7b1f9aa4b2e53d57750567ced73ca6e7',
    510: 'f8da16a442ef57cdffd31a5aa8edfb23ba6d73832f1aa87410657047e9e3f38b',
    511: '92b97850ead60079413bf1f787562183c5ed2ba1a067bfdddeddd97e2a837b1d',
    512: 'f037e4b0424cb4df697489efc84d555de449327cd65dade6e7d1059026ba8ac3',
    513: 'f037e4b0424cb4df697489efc84d555de449327cd65dade6e7d1059026ba8ac3',
    514: '7d250bfe85c34da753ff1c90f1354a183c148e7cfbf4a0dac99f9bae11769866',
    515: 'd4ce1e040002cbb60f03bf088390e7aa6274a5949672b355ce0febe4c3fd5e29',
    516: '07d6372da36a7640a06bcac02b38b5a950aa5ceb9dafba8ca0a63fc7aa59fa07',
    517: '32fcdde533846f4e70fc4ccf7e72d1e90475487419d8b14520b8d90bf1a2dee8',
    518: 'de0c870dde3767af7a63f49ab7c82a57a2e558df7dd553c5a1604e371c4db579',
    549: 'c8030bde481217d765bcd9d14a07118172b966ef36d722cff2530434cea41bce',
}

# CPU f230 base page and settled terrain. See basecheck232.py.
UPLOADS232 = 'cbe0310461ae6e43e895f05a04ea1bf62d158058ba8febbbc1a09312e37e610f'
MAIN_BASE232 = {
    150: 'ecb6ac952dc9c430218a5a7a7f13d04d640a089dd39eceda3b63933e3d52a5bc',
    228: '1b5823d067877e94f6e489106b89e470253ea56337edec8d2ad4572948a17746',
    229: '1b5823d067877e94f6e489106b89e470253ea56337edec8d2ad4572948a17746',
    230: '1b5823d067877e94f6e489106b89e470253ea56337edec8d2ad4572948a17746',
    231: '48d546b7ef429321cd8d12e0b2d05aaf2e1d4a2bbd2ccce35e3412a161d91169',
    232: '1371363334452fb1000937607185289acd60e62ebcc72217c3a0ef19835f6bb7',
    233: 'ea19952a78591210b6b78162fbb731dd565c9826e7fb20b2ce6ae093a571619a',
    234: 'c96e8fff45307518282e810372c567f615563eec4c5cf68ee153b8638986ab5d',
    235: 'c96e8fff45307518282e810372c567f615563eec4c5cf68ee153b8638986ab5d',
    236: 'c96e8fff45307518282e810372c567f615563eec4c5cf68ee153b8638986ab5d',
    237: 'c96e8fff45307518282e810372c567f615563eec4c5cf68ee153b8638986ab5d',
    238: '5f87b5c1d4663e4b0b91ea52999bb38707f85d87308580ef3c2978509980bf39',
    239: '9192229efbadfa3400678a577b05431b394f0ab0e07e7d39cec1e60fcd3e7439',
    240: '9192229efbadfa3400678a577b05431b394f0ab0e07e7d39cec1e60fcd3e7439',
    241: 'be2f0b5367bcc53e07d5882ca5d30e62e976d1abc17283d96220a11f1c558004',
    242: 'be2f0b5367bcc53e07d5882ca5d30e62e976d1abc17283d96220a11f1c558004',
    243: '73c7fce3b549383e06f3c10fc70050d21d48dfcaeb2bb62fdcfc33b5c2d9a096',
    244: '73c7fce3b549383e06f3c10fc70050d21d48dfcaeb2bb62fdcfc33b5c2d9a096',
    245: '73c7fce3b549383e06f3c10fc70050d21d48dfcaeb2bb62fdcfc33b5c2d9a096',
    246: 'e822ce996fc3654fb64d8e7cad5c6295e6be19dc3e21bf9a1b4e066f282f9e52',
    247: 'dbc96b707fbf7528a3578765f06e08f9f09f9cb21c51eb2e3d8f6630978524e1',
    248: 'dbc96b707fbf7528a3578765f06e08f9f09f9cb21c51eb2e3d8f6630978524e1',
    249: 'dbc96b707fbf7528a3578765f06e08f9f09f9cb21c51eb2e3d8f6630978524e1',
    250: 'dbc96b707fbf7528a3578765f06e08f9f09f9cb21c51eb2e3d8f6630978524e1',
    251: '0f0ff8a0f624543bfc392f9b6deaaf2310efb0ae25dc9746a455215b80d73ec4',
    252: '0246b244c88128062ba7d7052a9ed6edc62159392dce14b3f315c14b04d36bb5',
    253: 'f876eec4ec5965e52b689c53b4882ed764bf7a7fc73484589a036685275c9e8f',
    254: 'f876eec4ec5965e52b689c53b4882ed764bf7a7fc73484589a036685275c9e8f',
    255: 'f876eec4ec5965e52b689c53b4882ed764bf7a7fc73484589a036685275c9e8f',
    256: 'f876eec4ec5965e52b689c53b4882ed764bf7a7fc73484589a036685275c9e8f',
    257: 'f876eec4ec5965e52b689c53b4882ed764bf7a7fc73484589a036685275c9e8f',
    258: 'e47381fe102cff966c44af981a4b69c252eda344c5adca8d307cd3750906fe45',
    259: 'f0e48c7b785765daf6e19f196a1ee23542e1b5bff05febf849a570c2c73e2f3f',
    260: 'f0e48c7b785765daf6e19f196a1ee23542e1b5bff05febf849a570c2c73e2f3f',
    261: 'f0e48c7b785765daf6e19f196a1ee23542e1b5bff05febf849a570c2c73e2f3f',
    262: '3effaf09053c64a541f40f51c0d3eb7d08e4da9b476b4835be87e40023978ab4',
    263: '3effaf09053c64a541f40f51c0d3eb7d08e4da9b476b4835be87e40023978ab4',
    264: '3effaf09053c64a541f40f51c0d3eb7d08e4da9b476b4835be87e40023978ab4',
    265: '1fdda4a4b1802e2409be0a0564073283e490f35f880afe7c61cffe17714975bb',
    266: '85a61a2670bc134b06e56c9ce021597ac486efc294dff552bba1a125a535ae09',
    267: '85a61a2670bc134b06e56c9ce021597ac486efc294dff552bba1a125a535ae09',
    268: '85a61a2670bc134b06e56c9ce021597ac486efc294dff552bba1a125a535ae09',
    269: '1f8af47ef8af98af1b047243784f54d172fe6749fbdc08e940e294f55ce4df03',
    270: '1f8af47ef8af98af1b047243784f54d172fe6749fbdc08e940e294f55ce4df03',
    271: '1f8af47ef8af98af1b047243784f54d172fe6749fbdc08e940e294f55ce4df03',
    272: '1f8af47ef8af98af1b047243784f54d172fe6749fbdc08e940e294f55ce4df03',
    273: '1f8af47ef8af98af1b047243784f54d172fe6749fbdc08e940e294f55ce4df03',
    274: '3cd98f4cd46625e2d2e5f3a767679a2e9ab06349a771833507b9e009083587a3',
    275: '8890dd5adea759c6cf49c80f650797a145890641440a6949b3e0e5b380e1e4cf',
    276: '8890dd5adea759c6cf49c80f650797a145890641440a6949b3e0e5b380e1e4cf',
    277: '8890dd5adea759c6cf49c80f650797a145890641440a6949b3e0e5b380e1e4cf',
    278: 'bfbacedc9270fb47ec73e26afd1f4ac1c16c48f71bea3e8053e703a73f59ccbc',
    279: '878f94e4595587e122f7b36216396111e8a79f92041a6520af6b39616f2d6ab6',
    280: '8ab0448c67e8638633d813d0345e47e04e31fa1a1c2e5e667a128ed47aff1900',
    281: '8ab0448c67e8638633d813d0345e47e04e31fa1a1c2e5e667a128ed47aff1900',
    282: '0601eeab3147617562777e3a878053a70d22e821c1b61c1c5487659d0ad5330e',
    283: '0601eeab3147617562777e3a878053a70d22e821c1b61c1c5487659d0ad5330e',
    284: '1e12603010344b74947aba25da963f747c8e84abe7256777ba700ba732d17e4c',
    285: '456f2949176e6ea142a716c8fffdce290a9a00ad569ce203911f8449d9357b4a',
    286: 'eea3abcffccb733a27e77172a52d8126f82603bf0e61ed1677c74746530b6589',
    287: 'eea3abcffccb733a27e77172a52d8126f82603bf0e61ed1677c74746530b6589',
    429: '422bbc756d838393c5a101613bbda6bcf6f7a6bb9707424e9fdf8ed5da136159',
    459: '51bdc16b2fcf2d258b40c6141a545bde96a30827c2ac06e79441aaeea526e0d8',
    460: '51bdc16b2fcf2d258b40c6141a545bde96a30827c2ac06e79441aaeea526e0d8',
    461: '51bdc16b2fcf2d258b40c6141a545bde96a30827c2ac06e79441aaeea526e0d8',
    462: '0bdcccd5e38c56180b2ed0944835b4d8246fd46017345fadfe9010f6e8b057e9',
    463: '0bdcccd5e38c56180b2ed0944835b4d8246fd46017345fadfe9010f6e8b057e9',
    464: '9a76b883b25d1f931c912a4f73cba42163b224e8a72fb0e878f5dc5be3964565',
    465: '9a76b883b25d1f931c912a4f73cba42163b224e8a72fb0e878f5dc5be3964565',
    466: '243beebff6242cfb2ae7370b2df4be249b8c806347dce4bf08cf7893829d69b1',
    467: 'e9f007cabf17cd844a152845f67f23ace98b4b4b5562954896698d159754dbcd',
    468: 'd7ad997559d55e723770d1543867e54055ae01104a63cf4aecce6980f819d260',
    469: '19cf059b5451f557b5a96987d79550a045f0ee88328f7e48bb68df169a4e0d76',
    470: '95d6ad9dbbd31d6a0ce4e3ca5e4c7008bcae3f26dd808acda7945ed87e0baf52',
    471: '95d6ad9dbbd31d6a0ce4e3ca5e4c7008bcae3f26dd808acda7945ed87e0baf52',
    472: 'a47d0d70797ad1cc42dc6f174390f612c851b0207968ef9a9c20b68e5f6f4c78',
    473: '75da98e3648ace87d0c4ab91c2e90483307ecb585756af01cfb3bf70900d4632',
    474: '75da98e3648ace87d0c4ab91c2e90483307ecb585756af01cfb3bf70900d4632',
    475: '75da98e3648ace87d0c4ab91c2e90483307ecb585756af01cfb3bf70900d4632',
    476: '75da98e3648ace87d0c4ab91c2e90483307ecb585756af01cfb3bf70900d4632',
    477: '75da98e3648ace87d0c4ab91c2e90483307ecb585756af01cfb3bf70900d4632',
    478: '75da98e3648ace87d0c4ab91c2e90483307ecb585756af01cfb3bf70900d4632',
    479: '7541a16dc402735fa3bfce99e4dd30488db7ce15afe7b2c74eed491e1b383a91',
    480: '7541a16dc402735fa3bfce99e4dd30488db7ce15afe7b2c74eed491e1b383a91',
    481: 'f01ddb542f529663d282d11d03d87ae3acdca738300c1dd4fe659f2833d102c8',
    482: 'e714a9b9c85dcb3e88f336ee8e13d097880659bdaa3ff56ed5dd7809df496993',
    483: 'e714a9b9c85dcb3e88f336ee8e13d097880659bdaa3ff56ed5dd7809df496993',
    484: 'e714a9b9c85dcb3e88f336ee8e13d097880659bdaa3ff56ed5dd7809df496993',
    485: 'e714a9b9c85dcb3e88f336ee8e13d097880659bdaa3ff56ed5dd7809df496993',
    486: 'e714a9b9c85dcb3e88f336ee8e13d097880659bdaa3ff56ed5dd7809df496993',
    487: 'e714a9b9c85dcb3e88f336ee8e13d097880659bdaa3ff56ed5dd7809df496993',
    488: 'e714a9b9c85dcb3e88f336ee8e13d097880659bdaa3ff56ed5dd7809df496993',
    489: 'b4d005da3431a02f7f69f7727004a912eefa52fd363772221761bc04fee2ef47',
    490: 'b4d005da3431a02f7f69f7727004a912eefa52fd363772221761bc04fee2ef47',
    491: '1575f310f084823f1342e94972c65be6eb41e02b6889a4282fa7b1c3e8b7040c',
    492: '1575f310f084823f1342e94972c65be6eb41e02b6889a4282fa7b1c3e8b7040c',
    493: '1575f310f084823f1342e94972c65be6eb41e02b6889a4282fa7b1c3e8b7040c',
    494: '1575f310f084823f1342e94972c65be6eb41e02b6889a4282fa7b1c3e8b7040c',
    495: '1575f310f084823f1342e94972c65be6eb41e02b6889a4282fa7b1c3e8b7040c',
    496: '1575f310f084823f1342e94972c65be6eb41e02b6889a4282fa7b1c3e8b7040c',
    497: '1575f310f084823f1342e94972c65be6eb41e02b6889a4282fa7b1c3e8b7040c',
    498: '1575f310f084823f1342e94972c65be6eb41e02b6889a4282fa7b1c3e8b7040c',
    499: '1575f310f084823f1342e94972c65be6eb41e02b6889a4282fa7b1c3e8b7040c',
    500: '1575f310f084823f1342e94972c65be6eb41e02b6889a4282fa7b1c3e8b7040c',
    501: '1575f310f084823f1342e94972c65be6eb41e02b6889a4282fa7b1c3e8b7040c',
    502: '1575f310f084823f1342e94972c65be6eb41e02b6889a4282fa7b1c3e8b7040c',
    503: 'c6c3d83549042122d4b26cfed756f6a4ef62c3b74183b0792ea3e2b297ff031a',
    504: 'c6c3d83549042122d4b26cfed756f6a4ef62c3b74183b0792ea3e2b297ff031a',
    505: 'c6c3d83549042122d4b26cfed756f6a4ef62c3b74183b0792ea3e2b297ff031a',
    506: 'c6c3d83549042122d4b26cfed756f6a4ef62c3b74183b0792ea3e2b297ff031a',
    507: 'c6c3d83549042122d4b26cfed756f6a4ef62c3b74183b0792ea3e2b297ff031a',
    508: 'c6c3d83549042122d4b26cfed756f6a4ef62c3b74183b0792ea3e2b297ff031a',
    509: 'c6c3d83549042122d4b26cfed756f6a4ef62c3b74183b0792ea3e2b297ff031a',
    510: 'c6c3d83549042122d4b26cfed756f6a4ef62c3b74183b0792ea3e2b297ff031a',
    511: 'c6c3d83549042122d4b26cfed756f6a4ef62c3b74183b0792ea3e2b297ff031a',
    512: 'c6c3d83549042122d4b26cfed756f6a4ef62c3b74183b0792ea3e2b297ff031a',
    513: 'c6c3d83549042122d4b26cfed756f6a4ef62c3b74183b0792ea3e2b297ff031a',
    514: 'c6c3d83549042122d4b26cfed756f6a4ef62c3b74183b0792ea3e2b297ff031a',
    515: 'c6c3d83549042122d4b26cfed756f6a4ef62c3b74183b0792ea3e2b297ff031a',
    516: 'c6c3d83549042122d4b26cfed756f6a4ef62c3b74183b0792ea3e2b297ff031a',
    517: 'c6c3d83549042122d4b26cfed756f6a4ef62c3b74183b0792ea3e2b297ff031a',
    518: '6d2a524e1d045aa1a3b66a6cdc2d108467f186e054e78985fd2750dc2d4040b7',
    549: 'c8572878188f4f7b2f6668cd426c66ae9db6b91466ca7bafb031b66e479d70a2',
}
MIRROR_BASE232 = {
    150: 'af7502b61e1475f9adb4e3f813b66871c80f9ea2e58e92fd90b614179f4eb3f7',
    228: '29ddaccf800271579363afcd50aa0d1327ba8720ffe7bf3a3815042c8a14c0fa',
    229: '252a07bef5add0ac95f3877184136cf7c6df76e582e95bfc55b3829878badc9c',
    230: '50c911696c3e1a8c15e7a83bbad0f04be4b57f745f6a31f1928c8894b6999911',
    231: '50c911696c3e1a8c15e7a83bbad0f04be4b57f745f6a31f1928c8894b6999911',
    232: 'ccfd59fe334e35c325f3c0cb53d3e9a129bf5cc3eca26d5bf8cc1332d9712c0a',
    233: 'ccfd59fe334e35c325f3c0cb53d3e9a129bf5cc3eca26d5bf8cc1332d9712c0a',
    234: 'ccfd59fe334e35c325f3c0cb53d3e9a129bf5cc3eca26d5bf8cc1332d9712c0a',
    235: 'ccfd59fe334e35c325f3c0cb53d3e9a129bf5cc3eca26d5bf8cc1332d9712c0a',
    236: 'ccfd59fe334e35c325f3c0cb53d3e9a129bf5cc3eca26d5bf8cc1332d9712c0a',
    237: 'ccfd59fe334e35c325f3c0cb53d3e9a129bf5cc3eca26d5bf8cc1332d9712c0a',
    238: 'ccfd59fe334e35c325f3c0cb53d3e9a129bf5cc3eca26d5bf8cc1332d9712c0a',
    239: 'ccfd59fe334e35c325f3c0cb53d3e9a129bf5cc3eca26d5bf8cc1332d9712c0a',
    240: '7fb1a85752bb64116f142be290c12c08b40f5cccba9268e5db133f3ee6883094',
    241: '7fb1a85752bb64116f142be290c12c08b40f5cccba9268e5db133f3ee6883094',
    242: '7fb1a85752bb64116f142be290c12c08b40f5cccba9268e5db133f3ee6883094',
    243: '7fb1a85752bb64116f142be290c12c08b40f5cccba9268e5db133f3ee6883094',
    244: '2148f05ee36068a021d7c805d77080d40442472c6aea171b4a53ea79f850696e',
    245: '2148f05ee36068a021d7c805d77080d40442472c6aea171b4a53ea79f850696e',
    246: '2148f05ee36068a021d7c805d77080d40442472c6aea171b4a53ea79f850696e',
    247: '85f691245d4cb8cac742d06b0f3aac2750efeb03426d20467957afa68c1bb9bf',
    248: '4537dc8e57398b0731b9f9a35e49f5419971a23bc563d626a84b34515c2e30b9',
    249: '4537dc8e57398b0731b9f9a35e49f5419971a23bc563d626a84b34515c2e30b9',
    250: 'b85600583ee4f33487de7b24b7381b5da337524de515c22e4de074f5ab41d981',
    251: 'b85600583ee4f33487de7b24b7381b5da337524de515c22e4de074f5ab41d981',
    252: '563977e62b9db59c5d60bd1e768add961133e685ded6d649251d4dd824c53d77',
    253: '563977e62b9db59c5d60bd1e768add961133e685ded6d649251d4dd824c53d77',
    254: 'da6e9165b6b7114a6d8dba3f22a4923c0b440b8a51148ec84bed19808157e897',
    255: 'da6e9165b6b7114a6d8dba3f22a4923c0b440b8a51148ec84bed19808157e897',
    256: 'e6c743240170fa7a095d0bff9b4c5fdc85a05e2e5230bc32ba95f9ce5ceed8a1',
    257: 'e6c743240170fa7a095d0bff9b4c5fdc85a05e2e5230bc32ba95f9ce5ceed8a1',
    258: '38ac0cdf72a235130efaf4cc21df4ebabde986e54300f09df0ad4a8234fba7a6',
    259: '38ac0cdf72a235130efaf4cc21df4ebabde986e54300f09df0ad4a8234fba7a6',
    260: '38ac0cdf72a235130efaf4cc21df4ebabde986e54300f09df0ad4a8234fba7a6',
    261: '38ac0cdf72a235130efaf4cc21df4ebabde986e54300f09df0ad4a8234fba7a6',
    262: '38ac0cdf72a235130efaf4cc21df4ebabde986e54300f09df0ad4a8234fba7a6',
    263: '96b7eef381b0289ac1ea9f7a0065d005375e76e8f0912fef2881d65dc3c42791',
    264: 'e10ca682d5a76edece57bab6e876cdf96df3e6feb569ffc42985b32701f73e0f',
    265: 'e10ca682d5a76edece57bab6e876cdf96df3e6feb569ffc42985b32701f73e0f',
    266: 'e10ca682d5a76edece57bab6e876cdf96df3e6feb569ffc42985b32701f73e0f',
    267: 'e10ca682d5a76edece57bab6e876cdf96df3e6feb569ffc42985b32701f73e0f',
    268: 'e10ca682d5a76edece57bab6e876cdf96df3e6feb569ffc42985b32701f73e0f',
    269: '1166a8a7933a4475b7b9f1e70f3d41bb1c03bafaea3fe6548d87b3af4149b0d8',
    270: '1166a8a7933a4475b7b9f1e70f3d41bb1c03bafaea3fe6548d87b3af4149b0d8',
    271: '1166a8a7933a4475b7b9f1e70f3d41bb1c03bafaea3fe6548d87b3af4149b0d8',
    272: '8504509f121b8cf2a857b7536180049255d3e220f26da665a4966dbd39010446',
    273: '8504509f121b8cf2a857b7536180049255d3e220f26da665a4966dbd39010446',
    274: '8504509f121b8cf2a857b7536180049255d3e220f26da665a4966dbd39010446',
    275: '8504509f121b8cf2a857b7536180049255d3e220f26da665a4966dbd39010446',
    276: '30b3420633e4594742cdaa85d26815e813c74c89f5044a19a73d2ce96e4952d3',
    277: '1223dde75ffddfb29fc0a86c72a25b9ff2600fce8edf8be9707b7e8261f6c3f0',
    278: 'aff43aa8fdcc5204c71226561819ef033eb8e6087cf51129d94c46c46cc21d51',
    279: 'aff43aa8fdcc5204c71226561819ef033eb8e6087cf51129d94c46c46cc21d51',
    280: 'aff43aa8fdcc5204c71226561819ef033eb8e6087cf51129d94c46c46cc21d51',
    281: '396d2ebc47b0f0fe2c69f88fdd46ed107d6b9bead7990bedc10ef6818eb33232',
    282: '396d2ebc47b0f0fe2c69f88fdd46ed107d6b9bead7990bedc10ef6818eb33232',
    283: '1531bb6f7aabdfba86681a24d93b4690fbe2d2acbb7c5090cada75459fe9ca35',
    284: '1531bb6f7aabdfba86681a24d93b4690fbe2d2acbb7c5090cada75459fe9ca35',
    285: '1531bb6f7aabdfba86681a24d93b4690fbe2d2acbb7c5090cada75459fe9ca35',
    286: '1531bb6f7aabdfba86681a24d93b4690fbe2d2acbb7c5090cada75459fe9ca35',
    287: 'ee2c42238b9758c8eca7bbbc295512a0e0c46471c4c9001ef84ad0277724b285',
    429: '2b0377620c111dae657171c6e9cd42669e7f90ebe60ae00ee9a536dae24dcb78',
    459: '288e02d60c2b08b06bddc7fd0e1804d29deaac4bf6ae8d5d2b7df66ba8ed3cc6',
    460: '288e02d60c2b08b06bddc7fd0e1804d29deaac4bf6ae8d5d2b7df66ba8ed3cc6',
    461: '288e02d60c2b08b06bddc7fd0e1804d29deaac4bf6ae8d5d2b7df66ba8ed3cc6',
    462: '288e02d60c2b08b06bddc7fd0e1804d29deaac4bf6ae8d5d2b7df66ba8ed3cc6',
    463: '27ae3c0144c48bc9d5e5249e6f0819097b96b6d6e33bcd0e724c2e4b53b6f8ba',
    464: '27ae3c0144c48bc9d5e5249e6f0819097b96b6d6e33bcd0e724c2e4b53b6f8ba',
    465: '2d607408a0c6073f01d9ba56fc0a61283b94c0c508e1e200c4b4b3df45458f47',
    466: '2d607408a0c6073f01d9ba56fc0a61283b94c0c508e1e200c4b4b3df45458f47',
    467: '2d607408a0c6073f01d9ba56fc0a61283b94c0c508e1e200c4b4b3df45458f47',
    468: '378797435c352ca65334bf2b2c8265325bc9b67b38daec0d23d84afecb26a18c',
    469: 'b7fc4b095624168516246572051d24a2fdd157b79f20376b5006c012cd25080e',
    470: 'b7fc4b095624168516246572051d24a2fdd157b79f20376b5006c012cd25080e',
    471: '8c3e58c0e00e0ff0886e95139c987e138084a1e5181b5c603f8f93e28043c27b',
    472: '36f7e49b50dc9ac67c15e0f45b549148ef369f52b723e1d447027590470fa541',
    473: '36f7e49b50dc9ac67c15e0f45b549148ef369f52b723e1d447027590470fa541',
    474: 'c1b0f6be493898c3e55cd482dfc8c7e7671d157191cb6f9dec41c1a53d5e0983',
    475: 'c1b0f6be493898c3e55cd482dfc8c7e7671d157191cb6f9dec41c1a53d5e0983',
    476: 'c1b0f6be493898c3e55cd482dfc8c7e7671d157191cb6f9dec41c1a53d5e0983',
    477: 'c1b0f6be493898c3e55cd482dfc8c7e7671d157191cb6f9dec41c1a53d5e0983',
    478: 'c1b0f6be493898c3e55cd482dfc8c7e7671d157191cb6f9dec41c1a53d5e0983',
    479: '85c503ad1921972df6e68cb4df7f3a6bfed00450fce03ef774304c0a8192de97',
    480: '5d844ab37915e34a525c4099f4e41e498885b841f7e91e6dc8e587cbd475d94e',
    481: '5d844ab37915e34a525c4099f4e41e498885b841f7e91e6dc8e587cbd475d94e',
    482: '7ec1c1648fead3fdc3a1923bd992e8ed6cdb4cf56adc04e725cac8d9eecd6188',
    483: '77e33fe7048aa323db2aed86146ce6adea6d5d6d85f040719914f95d039d021d',
    484: '77e33fe7048aa323db2aed86146ce6adea6d5d6d85f040719914f95d039d021d',
    485: 'b69357588fb38bd684c1eec0e630a7e86f985b8c1e88dba947c8d24ccac11c3f',
    486: 'b69357588fb38bd684c1eec0e630a7e86f985b8c1e88dba947c8d24ccac11c3f',
    487: 'b69357588fb38bd684c1eec0e630a7e86f985b8c1e88dba947c8d24ccac11c3f',
    488: 'b69357588fb38bd684c1eec0e630a7e86f985b8c1e88dba947c8d24ccac11c3f',
    489: 'b69357588fb38bd684c1eec0e630a7e86f985b8c1e88dba947c8d24ccac11c3f',
    490: 'b69357588fb38bd684c1eec0e630a7e86f985b8c1e88dba947c8d24ccac11c3f',
    491: 'b69357588fb38bd684c1eec0e630a7e86f985b8c1e88dba947c8d24ccac11c3f',
    492: 'b0dddf321d3d3850c5d52a7bc02e8047a8c83fc1c7d3055946c4373c951e0392',
    493: 'b0dddf321d3d3850c5d52a7bc02e8047a8c83fc1c7d3055946c4373c951e0392',
    494: 'b0dddf321d3d3850c5d52a7bc02e8047a8c83fc1c7d3055946c4373c951e0392',
    495: 'f6d43123a624600b7d7abdec78836c470462ddfc197eb0085ce593e2ad4ab234',
    496: 'f6d43123a624600b7d7abdec78836c470462ddfc197eb0085ce593e2ad4ab234',
    497: 'da0eb92a76e91902c7ac57d25ba763b6b8107dd81a04aaf8117bc6e598559f2c',
    498: 'da0eb92a76e91902c7ac57d25ba763b6b8107dd81a04aaf8117bc6e598559f2c',
    499: 'da0eb92a76e91902c7ac57d25ba763b6b8107dd81a04aaf8117bc6e598559f2c',
    500: 'da0eb92a76e91902c7ac57d25ba763b6b8107dd81a04aaf8117bc6e598559f2c',
    501: 'da0eb92a76e91902c7ac57d25ba763b6b8107dd81a04aaf8117bc6e598559f2c',
    502: 'da0eb92a76e91902c7ac57d25ba763b6b8107dd81a04aaf8117bc6e598559f2c',
    503: '39b392b65fc2f86ee8bcc0d257fd270b2bb942451c02a0a4c8bc2bdc2517b6cf',
    504: '39b392b65fc2f86ee8bcc0d257fd270b2bb942451c02a0a4c8bc2bdc2517b6cf',
    505: '39b392b65fc2f86ee8bcc0d257fd270b2bb942451c02a0a4c8bc2bdc2517b6cf',
    506: '39b392b65fc2f86ee8bcc0d257fd270b2bb942451c02a0a4c8bc2bdc2517b6cf',
    507: '39b392b65fc2f86ee8bcc0d257fd270b2bb942451c02a0a4c8bc2bdc2517b6cf',
    508: '39b392b65fc2f86ee8bcc0d257fd270b2bb942451c02a0a4c8bc2bdc2517b6cf',
    509: '39b392b65fc2f86ee8bcc0d257fd270b2bb942451c02a0a4c8bc2bdc2517b6cf',
    510: 'b8ac6c155c97ae664b6de771b64b98eab6b72dab7346d7c11f1c9a4f8e1a3064',
    511: 'b8ac6c155c97ae664b6de771b64b98eab6b72dab7346d7c11f1c9a4f8e1a3064',
    512: 'b8ac6c155c97ae664b6de771b64b98eab6b72dab7346d7c11f1c9a4f8e1a3064',
    513: 'e4ac493c9b3d99eb80633e6dba78ceb60ab4ca325b1a378dae128252b3413e88',
    514: 'e4ac493c9b3d99eb80633e6dba78ceb60ab4ca325b1a378dae128252b3413e88',
    515: 'e4ac493c9b3d99eb80633e6dba78ceb60ab4ca325b1a378dae128252b3413e88',
    516: 'e4ac493c9b3d99eb80633e6dba78ceb60ab4ca325b1a378dae128252b3413e88',
    517: 'bea49d136cd4e60f5174c81b00172cac94f5a9a6255c6573c2e8bf5f038518f7',
    518: 'bea49d136cd4e60f5174c81b00172cac94f5a9a6255c6573c2e8bf5f038518f7',
    549: 'cdb92ce7cf33e0fd0da40e0326c30f76c47d6c294441be92e9786a56cf9d4756',
}
TERRAIN232 = {
    150: '7bdae0ebbe8ce66c5c616330bdfab5006443fcb98defdf1a9b02a05760eb6bbf',
    228: 'c70583e88d32b8756b716a759b53a72a878346563bae9cf2c4ab90cc88c6cbb8',
    229: 'c70583e88d32b8756b716a759b53a72a878346563bae9cf2c4ab90cc88c6cbb8',
    230: 'c70583e88d32b8756b716a759b53a72a878346563bae9cf2c4ab90cc88c6cbb8',
    231: 'c70583e88d32b8756b716a759b53a72a878346563bae9cf2c4ab90cc88c6cbb8',
    232: 'c70583e88d32b8756b716a759b53a72a878346563bae9cf2c4ab90cc88c6cbb8',
    233: 'c70583e88d32b8756b716a759b53a72a878346563bae9cf2c4ab90cc88c6cbb8',
    234: 'c70583e88d32b8756b716a759b53a72a878346563bae9cf2c4ab90cc88c6cbb8',
    235: 'c70583e88d32b8756b716a759b53a72a878346563bae9cf2c4ab90cc88c6cbb8',
    236: 'c70583e88d32b8756b716a759b53a72a878346563bae9cf2c4ab90cc88c6cbb8',
    237: 'c70583e88d32b8756b716a759b53a72a878346563bae9cf2c4ab90cc88c6cbb8',
    238: 'c70583e88d32b8756b716a759b53a72a878346563bae9cf2c4ab90cc88c6cbb8',
    239: 'c70583e88d32b8756b716a759b53a72a878346563bae9cf2c4ab90cc88c6cbb8',
    240: 'c70583e88d32b8756b716a759b53a72a878346563bae9cf2c4ab90cc88c6cbb8',
    241: '6775b698ac57ac4d32a3656c2c164ba158a214057dce995516db3deb48ac226d',
    242: '6775b698ac57ac4d32a3656c2c164ba158a214057dce995516db3deb48ac226d',
    243: '6775b698ac57ac4d32a3656c2c164ba158a214057dce995516db3deb48ac226d',
    244: '6775b698ac57ac4d32a3656c2c164ba158a214057dce995516db3deb48ac226d',
    245: '6775b698ac57ac4d32a3656c2c164ba158a214057dce995516db3deb48ac226d',
    246: '6775b698ac57ac4d32a3656c2c164ba158a214057dce995516db3deb48ac226d',
    247: '6775b698ac57ac4d32a3656c2c164ba158a214057dce995516db3deb48ac226d',
    248: '6775b698ac57ac4d32a3656c2c164ba158a214057dce995516db3deb48ac226d',
    249: '6775b698ac57ac4d32a3656c2c164ba158a214057dce995516db3deb48ac226d',
    250: '6775b698ac57ac4d32a3656c2c164ba158a214057dce995516db3deb48ac226d',
    251: '6775b698ac57ac4d32a3656c2c164ba158a214057dce995516db3deb48ac226d',
    252: '6775b698ac57ac4d32a3656c2c164ba158a214057dce995516db3deb48ac226d',
    253: '6775b698ac57ac4d32a3656c2c164ba158a214057dce995516db3deb48ac226d',
    254: '6775b698ac57ac4d32a3656c2c164ba158a214057dce995516db3deb48ac226d',
    255: '6775b698ac57ac4d32a3656c2c164ba158a214057dce995516db3deb48ac226d',
    256: '6775b698ac57ac4d32a3656c2c164ba158a214057dce995516db3deb48ac226d',
    257: '6775b698ac57ac4d32a3656c2c164ba158a214057dce995516db3deb48ac226d',
    258: '6775b698ac57ac4d32a3656c2c164ba158a214057dce995516db3deb48ac226d',
    259: '6775b698ac57ac4d32a3656c2c164ba158a214057dce995516db3deb48ac226d',
    260: '6775b698ac57ac4d32a3656c2c164ba158a214057dce995516db3deb48ac226d',
    261: '6775b698ac57ac4d32a3656c2c164ba158a214057dce995516db3deb48ac226d',
    262: '6775b698ac57ac4d32a3656c2c164ba158a214057dce995516db3deb48ac226d',
    263: '6775b698ac57ac4d32a3656c2c164ba158a214057dce995516db3deb48ac226d',
    264: '6775b698ac57ac4d32a3656c2c164ba158a214057dce995516db3deb48ac226d',
    265: '6775b698ac57ac4d32a3656c2c164ba158a214057dce995516db3deb48ac226d',
    266: '6775b698ac57ac4d32a3656c2c164ba158a214057dce995516db3deb48ac226d',
    267: '450ee9281c4f9f340545c53d860544f9b401af1fd20cdc6faa7caf3302ba2bfb',
    268: '450ee9281c4f9f340545c53d860544f9b401af1fd20cdc6faa7caf3302ba2bfb',
    269: '450ee9281c4f9f340545c53d860544f9b401af1fd20cdc6faa7caf3302ba2bfb',
    270: '450ee9281c4f9f340545c53d860544f9b401af1fd20cdc6faa7caf3302ba2bfb',
    271: '450ee9281c4f9f340545c53d860544f9b401af1fd20cdc6faa7caf3302ba2bfb',
    272: '450ee9281c4f9f340545c53d860544f9b401af1fd20cdc6faa7caf3302ba2bfb',
    273: '450ee9281c4f9f340545c53d860544f9b401af1fd20cdc6faa7caf3302ba2bfb',
    274: '450ee9281c4f9f340545c53d860544f9b401af1fd20cdc6faa7caf3302ba2bfb',
    275: '450ee9281c4f9f340545c53d860544f9b401af1fd20cdc6faa7caf3302ba2bfb',
    276: '450ee9281c4f9f340545c53d860544f9b401af1fd20cdc6faa7caf3302ba2bfb',
    277: '450ee9281c4f9f340545c53d860544f9b401af1fd20cdc6faa7caf3302ba2bfb',
    278: '450ee9281c4f9f340545c53d860544f9b401af1fd20cdc6faa7caf3302ba2bfb',
    279: 'b3a5e1e8c6a1671e555bd4840b9c02d0d281a34c69e05911aeeb4d918771401b',
    280: 'b3a5e1e8c6a1671e555bd4840b9c02d0d281a34c69e05911aeeb4d918771401b',
    281: 'b3a5e1e8c6a1671e555bd4840b9c02d0d281a34c69e05911aeeb4d918771401b',
    282: 'b3a5e1e8c6a1671e555bd4840b9c02d0d281a34c69e05911aeeb4d918771401b',
    283: 'b3a5e1e8c6a1671e555bd4840b9c02d0d281a34c69e05911aeeb4d918771401b',
    284: 'b3a5e1e8c6a1671e555bd4840b9c02d0d281a34c69e05911aeeb4d918771401b',
    285: 'b3a5e1e8c6a1671e555bd4840b9c02d0d281a34c69e05911aeeb4d918771401b',
    286: 'b3a5e1e8c6a1671e555bd4840b9c02d0d281a34c69e05911aeeb4d918771401b',
    287: 'b3a5e1e8c6a1671e555bd4840b9c02d0d281a34c69e05911aeeb4d918771401b',
    429: '44678c68e5d657ea9ab3fb463b99c64f0cc9c35dd7625c470edcc2ba4b3810f6',
    459: '1956a767db37a64d2f79c8ebb0568bd919149ae186eff3704c44e1b76358363d',
    460: '1956a767db37a64d2f79c8ebb0568bd919149ae186eff3704c44e1b76358363d',
    461: '1956a767db37a64d2f79c8ebb0568bd919149ae186eff3704c44e1b76358363d',
    462: '1956a767db37a64d2f79c8ebb0568bd919149ae186eff3704c44e1b76358363d',
    463: '1956a767db37a64d2f79c8ebb0568bd919149ae186eff3704c44e1b76358363d',
    464: '1956a767db37a64d2f79c8ebb0568bd919149ae186eff3704c44e1b76358363d',
    465: '1956a767db37a64d2f79c8ebb0568bd919149ae186eff3704c44e1b76358363d',
    466: '1956a767db37a64d2f79c8ebb0568bd919149ae186eff3704c44e1b76358363d',
    467: '1956a767db37a64d2f79c8ebb0568bd919149ae186eff3704c44e1b76358363d',
    468: 'c8024d3d3c69b3762a1d7f60f7589db6ecda1848ebb83bd968ba6b1d5de0544d',
    469: '9298697232b673de872467801f0d90d770254a776b8f4782613134487176c810',
    470: '9298697232b673de872467801f0d90d770254a776b8f4782613134487176c810',
    471: '9298697232b673de872467801f0d90d770254a776b8f4782613134487176c810',
    472: '9298697232b673de872467801f0d90d770254a776b8f4782613134487176c810',
    473: '9298697232b673de872467801f0d90d770254a776b8f4782613134487176c810',
    474: '9298697232b673de872467801f0d90d770254a776b8f4782613134487176c810',
    475: '9298697232b673de872467801f0d90d770254a776b8f4782613134487176c810',
    476: '9298697232b673de872467801f0d90d770254a776b8f4782613134487176c810',
    477: '9298697232b673de872467801f0d90d770254a776b8f4782613134487176c810',
    478: '9298697232b673de872467801f0d90d770254a776b8f4782613134487176c810',
    479: '9298697232b673de872467801f0d90d770254a776b8f4782613134487176c810',
    480: '9298697232b673de872467801f0d90d770254a776b8f4782613134487176c810',
    481: '9298697232b673de872467801f0d90d770254a776b8f4782613134487176c810',
    482: '9298697232b673de872467801f0d90d770254a776b8f4782613134487176c810',
    483: '9298697232b673de872467801f0d90d770254a776b8f4782613134487176c810',
    484: 'db108a2c33405dd030060cb8006e887fcaacfe0d99874575781244e5eb2a9c67',
    485: 'db108a2c33405dd030060cb8006e887fcaacfe0d99874575781244e5eb2a9c67',
    486: 'db108a2c33405dd030060cb8006e887fcaacfe0d99874575781244e5eb2a9c67',
    487: 'db108a2c33405dd030060cb8006e887fcaacfe0d99874575781244e5eb2a9c67',
    488: 'db108a2c33405dd030060cb8006e887fcaacfe0d99874575781244e5eb2a9c67',
    489: 'db108a2c33405dd030060cb8006e887fcaacfe0d99874575781244e5eb2a9c67',
    490: 'db108a2c33405dd030060cb8006e887fcaacfe0d99874575781244e5eb2a9c67',
    491: 'db108a2c33405dd030060cb8006e887fcaacfe0d99874575781244e5eb2a9c67',
    492: 'db108a2c33405dd030060cb8006e887fcaacfe0d99874575781244e5eb2a9c67',
    493: 'db108a2c33405dd030060cb8006e887fcaacfe0d99874575781244e5eb2a9c67',
    494: 'db108a2c33405dd030060cb8006e887fcaacfe0d99874575781244e5eb2a9c67',
    495: 'db108a2c33405dd030060cb8006e887fcaacfe0d99874575781244e5eb2a9c67',
    496: 'db108a2c33405dd030060cb8006e887fcaacfe0d99874575781244e5eb2a9c67',
    497: 'db108a2c33405dd030060cb8006e887fcaacfe0d99874575781244e5eb2a9c67',
    498: 'db108a2c33405dd030060cb8006e887fcaacfe0d99874575781244e5eb2a9c67',
    499: '4fb815a2a87f26ebf35a804590d51af9cc38276c66e35316d748f970c2b965a0',
    500: '4fb815a2a87f26ebf35a804590d51af9cc38276c66e35316d748f970c2b965a0',
    501: '4fb815a2a87f26ebf35a804590d51af9cc38276c66e35316d748f970c2b965a0',
    502: '4fb815a2a87f26ebf35a804590d51af9cc38276c66e35316d748f970c2b965a0',
    503: '3ae2db010b63194dc0acebde20e7f1802aec666e23dba77e8e1f433ae745164d',
    504: '3ae2db010b63194dc0acebde20e7f1802aec666e23dba77e8e1f433ae745164d',
    505: '3ae2db010b63194dc0acebde20e7f1802aec666e23dba77e8e1f433ae745164d',
    506: '3ae2db010b63194dc0acebde20e7f1802aec666e23dba77e8e1f433ae745164d',
    507: '3ae2db010b63194dc0acebde20e7f1802aec666e23dba77e8e1f433ae745164d',
    508: '3ae2db010b63194dc0acebde20e7f1802aec666e23dba77e8e1f433ae745164d',
    509: '3ae2db010b63194dc0acebde20e7f1802aec666e23dba77e8e1f433ae745164d',
    510: '3ae2db010b63194dc0acebde20e7f1802aec666e23dba77e8e1f433ae745164d',
    511: '3ae2db010b63194dc0acebde20e7f1802aec666e23dba77e8e1f433ae745164d',
    512: '86667b82b9dc26b3eb80648712c5c1d104a1a73bec74f24b4d89fcb7a3f94394',
    513: '86667b82b9dc26b3eb80648712c5c1d104a1a73bec74f24b4d89fcb7a3f94394',
    514: '86667b82b9dc26b3eb80648712c5c1d104a1a73bec74f24b4d89fcb7a3f94394',
    515: '86667b82b9dc26b3eb80648712c5c1d104a1a73bec74f24b4d89fcb7a3f94394',
    516: '86667b82b9dc26b3eb80648712c5c1d104a1a73bec74f24b4d89fcb7a3f94394',
    517: '86667b82b9dc26b3eb80648712c5c1d104a1a73bec74f24b4d89fcb7a3f94394',
    518: '86667b82b9dc26b3eb80648712c5c1d104a1a73bec74f24b4d89fcb7a3f94394',
    549: 'a8347f48ac41864789599e0402479c1d55c29419d2004b0113f12279153ff023',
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
    "full aircraft, water, terrain, foliage and transparent draw identities",
    "shadow cache outcomes, mirror mask and terrain, textures, postprocess, AS and material generations",
)


HEADERS232 = {
    'flight.csv': 'id,period,scene,city,t,x,y,z,speed,mach,bank,yaw,pitch,cpu_ms,hud_ms,encode_ms,drawable_ms,thermal,low_power,allocated_bytes,streaming,skips,quality,rt,fx,w,h,out_w,out_h,present_s,gpu_start_s,gpu_end_s,status,interrupted,mist_test,full_mirror,weather',
    'nora.csv': 'serial,id,t,uploads,charged_bytes,planar,cx,cy,cz,agl,gear,shot,aircraft,throttle,submit_s,in_flight,battery_state,footprint_bytes,process_peak_bytes,vm_age_ms,present_seen,displayed',
    'route218.csv': 'serial,arm,library,uploads,charged,planar,hidden_sea,batches,candidates,tris,candidate_tris,requested,actual,library_sha256,resources,library_origin',
}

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
    require(all(0<p.stat().st_size<=(128 if p.name=='capture232.jsonl' else 32)*1024*1024 for p in items),
            'Invalid 232 file size')
    for name,header in HEADERS232.items():
        with (path/name).open() as stream:
            require(stream.readline()==header+'\n','Unexpected 232 CSV header '+name)
    app=strict232((path/'nora219.json').read_text())
    lab=app['lab']
    allowed=set('build end_battery_state end_footprint_bytes end_low_power end_thermal files_crc32 gpu '
                'interrupted lab mode model os period process_peak_bytes quality recovery rows run schema '
                'selectors startup_ms'.split())
    if 'synthetic' in app:
        allowed.add('synthetic')
    if capture:
        allowed.update(('capture232','files_sha256'))
    require(app.get('capture232')==capture and set(app)==allowed and ('capture232' in app)==bool(capture)
            and ('files_sha256' in app)==bool(capture) and app.get('recovery') is False and 'diag231' not in app
            and app['gpu']=='Apple A20 Pro GPU' and int232(app['quality'],1,1) and int232(app['selectors'],1,1)
            and int232(app['period'],0,1) and int232(app['rows'],101,28000)
            and int232(app['end_low_power'],0,0) and int232(app['end_thermal'],0,3)
            and int232(app['end_battery_state'],0,3)
            and app['interrupted'] is False and lab['content']=='9000037dfb342b05'
            and lab['resources']=='b7223c8befd5f07a' and lab['table']=='on'
            and lab['actual']==lab['requested']==meta['arm'] and not lab['partial']
            and lab['seal']==generation(lab), 'Unapproved 232 profile, stale generation or fallback')
    for required in ('apple','hardware',('daylight','clear_dusk')[meta['period']]):
        require(lab['libs'][required]['loaded'] is True, 'Required library inactive '+required)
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
        ('Metal [','Metal [1536, 1081] → [2853, 2007] MetalFX available=true'),
        ('SkyArc A1 Metal hardware RT','SkyArc A1 Metal hardware RT • 5038538 triangles'),
        ('A1 RT detail levels ','A1 RT detail levels [3486334, 142482, 91342, 0, 0] · relief 1318380 · target 5800000'),
        ('Duo219 arm=',f'Duo219 arm={arm} requested={arm} libraries={arm} table=on'),
        ('Duo done ',f"Duo done rows={app['rows']} interrupted=false"),
        ('SkyArc selected aircraft=','SkyArc selected aircraft=Arc07'),
        ('Duo aircraft=','Duo aircraft=Arc07'),
        ('SkyArc219 device ','SkyArc219 device '+lab['rt']),
    ]:
        require([x for x in lines if x.startswith(prefix)]==[expected], 'Bad 232 launch evidence '+prefix)
    builds=[x for x in lines if x.startswith('SkyArc A1 •')]
    require(len(builds)==1 and builds[0].startswith('SkyArc A1 • 23 city pages, 12659018 city triangles, '
                                                    '4315648 land triangles, '),'Wrong scene page or mesh count')
    require(len([x for x in lines if x.startswith('Scene initialization Completed ')])==1,'Scene not initialized')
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


def lighting232(u,period,i):
    # Recover velocity independently from the old immutable Hermite path.
    # Selected indices are all interior to the route. Differentiate in tick space.
    tick=(i+LEAD)*4
    lo,hi=pose(tick-.01),pose(tick+.01)
    v=[hi[k]-lo[k] for k in ('x','y','z')]
    direction=[x/math.hypot(*v) for x in v]
    yaw=-math.atan2(v[0],-v[2])
    pitch=math.asin(direction[1])
    roll=-math.radians(pose(tick)['bank'])
    cy,sy=math.cos(yaw),math.sin(yaw)
    cp,sp=math.cos(pitch),math.sin(pitch)
    cr,sr=math.cos(roll),math.sin(roll)
    # Ry(yaw) Rx(pitch) Rz(roll), column-major.
    body=[cy*cr+sy*sp*sr,cp*sr,-sy*cr+cy*sp*sr,0.,
          -cy*sr+sy*sp*cr,cp*cr,sy*sr+cy*sp*cr,0.,
          sy*cp,-sp,cy*cp,0.,0.,0.,0.,1.]
    require(max(abs(a-b) for a,b in zip(body,u[32:48]))<2e-6 and
            max(abs(a-b) for a,b in zip(direction+[0.],u[116:120]))<2e-6,
            f'Wrong body or velocity {i}')
    require(u[112:116]==(1536.,1081.,1.,0.) and u[103]==0.
            and u[144:148]==(0.,f32232(1.26),f32232(-3.51),0.)
            and u[168:184]==(0.,0.,0.,0.,1.,1.,0.,0.,0.,0.,0.,1.,663106.,0.,0.,0.),
            f'Wrong model, weather, mirror mix or look bits {i}')
    # Frozen CPU references generated from the exact f230 functions. All 272
    # historical GP bindings match these fields bit for bit at their own indices.
    sun=([1057446787,1061530166,1052015108,1065353216],
         [3201544180,1041570300,3211139148,1047904911])[period]
    require([f32bits232(x) for x in u[88:92]]==sun, f'Wrong sun {i}')
    if (i,period) in LIGHT232:
        require(digest232([f32bits232(x) for x in u[48:80]+u[88:92]+u[188:192]])==LIGHT232[i,period],
                f'Wrong light, district or leaf center {i}')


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
    require(pages and pages[0][0]==0, f'Missing base city draws {i} mirror={mirror}')
    base=digest232([d for d in draws if not d[0]])
    require(base==(MIRROR_BASE232 if mirror else MAIN_BASE232)[i],
            f'Off base schedule {i} mirror={mirror}')
    if mirror:
        require(digest232([d for d in draws if d[0]])==MIRROR232[i],f'Off mirror facade schedule {i}')
    else:
        require(digest232([d for d in pages if d[0]])==PARENTS232[i],f'Off L0 facade schedule {i}')
    return {'base_draws':sum(p==0 for p,a,b in pages),
            'base_sha256':base,'draws':len(pages),'triangles':sum((b-a)//3 for _,a,b in pages),'sha256':digest232(draws),
            'offset2mod4':sum((a*w)%4==2 for _,_,w,a,_,_ in draws)}


def catalog232(pages,i):
    require(type(pages) is list and len(pages)==len(WIDTHS232),f'Missing 232 city pages {i}')
    for k,(p,nv,ni,w,facade) in enumerate(pages):
        require(int232(p,k,k) and int232(nv,1) and int232(ni,1) and int232(w,2,4) and
                w==WIDTHS232[k] and ni==w*LENGTHS232[k] and facade is bool(k)
                and (nv==CITY_V_BYTES232[k] if k else nv==140194460),
                f'Wrong 232 city buffer at page {k} frame {i}')
    return digest232(pages)


class CapturedDrop232(ValueError):
    pass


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
        require(isinstance(v,dict) and set(v)==set('epoch lib origin sha sizes20 hw view size camera map preview '
                                                'period quality arc49 globals pages'.split())
                and v['origin']==arm and v['sha']==sha and int232(v['lib'],lib,lib)
                and int232(v['epoch'],1,2**64-1) and v['hw'] is True and v['view']==name
                and int232(v['camera'],0,0) and v['map'] is v['preview'] is v['arc49'] is False
                and int232(v['period'],period,period) and int232(v['quality'],1,1) and v['size']==size, f'Wrong bound view {i} {name}')
        u=floats232(v['globals'],192)
        require(u[112:114]==(1536.,1081.) and u[115]==u[119]==u[103]==u[168]==u[176]==u[182]==0
                and u[146]>-5.0 and u[147]==0 and u[172]==1 and u[91]==f32232((1.,.24)[period]),
                f'Bound quality, model, time or weather {i}')
        sizes=v['sizes20']
        require(sizes==[10609696,59522528,331376] and all(int232(k,16) and k%16==0 for k in sizes)
                and sizes[0]==16*u[180] and sizes[1]==16*(3486334+142482+91342), f'RT sizes {i}')
        stable=(v['epoch'],sizes,catalog232(v['pages'],i))
        require(stable==baseline.setdefault('stable',stable),f'Scene or RT binding changed {i}')
        g.append(u)
    camera232(g[0],g[1],i,row)
    lighting232(g[0],period,i)
    if row['displayed']!='1' or number(row['present_s'])<=0 or int(row['skips'])!=0:
        raise CapturedDrop232(f'Undisplayed or retried captured frame {i}')
    require(row['planar']=='1' and row['streaming']=='0' and row['present_seen']=='1',f'Invalid captured frame {i}')
    active=binding['active']
    fine=binding['fine']
    require(isinstance(active,list) and 1<len(active)<=168 and all(int232(k,0,2303) for k in active)
            and sorted(set(active))==active and isinstance(fine,list) and fine and all(int232(k,0,2303) for k in fine)
            and len(set(fine))==len(fine) and set(fine)<=set(active), f'Wrong terrain tiles {i}')
    require(digest232([active,fine])==TERRAIN232[i],f'Off settled terrain schedule {i}')
    expected=(f"S07Tiles shot={row['id']} cold=false t={row['t']} settled=true pending=false "
              f"uploads={row['uploads']} charged={row['charged_bytes']} active={active}")
    require(expected==tiles, f'Wrong tile log or order {i}')
    vehicles=binding['vehicles']
    require(isinstance(vehicles,list),f'Unknown vehicle poses {i}')
    for bits in vehicles:
        values=floats232(bits,11)
        require(abs(sum(x*x for x in values[3:7])-1)<.002,f'Bad vehicle transform {i}')
    require([len(vehicles),digest232(vehicles)]==TRAFFIC232[i],f'Off CPU vehicle schedule {i}')
    scope={k:v for k,v in binding.items() if k not in ('main','mirror')}
    for name in ('main','mirror'):
        # Process-local epochs and the arm change between launches.
        scope[name]={k:v for k,v in binding[name].items() if k not in ('epoch','origin','sha')}
    return dict(binding_sha256=digest232(scope), main=draws232(binding['draws_main'],False,i),
                mirror=draws232(binding['draws_mirror'],True,i), epoch=baseline['stable'][0],
                sizes20=baseline['stable'][1],city_catalog_sha256=baseline['stable'][2],vehicles=len(vehicles),active=len(active),fine=len(fine))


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
    require(all(r['streaming']=='0' for r in rows) and
            digest232([[int(r['uploads']),int(r['charged_bytes'])] for r in rows])==UPLOADS232,
            'Off settled upload schedule')
    raw=(path/'capture232.jsonl').read_text()
    records=[strict232(x) for x in raw.splitlines()]
    require(raw.endswith('\n') and len(records)==len(tiles),'Missing or incomplete capture232 records')
    expected=list(expected232(meta['period']))
    frames=[]
    baseline={}
    for rec,(i,serial,marker,files),line in zip(records,expected,tiles):
        row=rows[serial-1]
        require(set(rec)==set('run index id clock_bits files rgba_crc32 gpu content resources seal arm binding '
                              'same_city_buffers'.split())
                and rec['same_city_buffers'] is True and rec['run']==meta['run']
                and int232(rec['index'],i,i) and int232(rec['id'],marker,marker)
                and int232(rec['clock_bits']) and rec['clock_bits']==f32bits232(i/30) and rec['files']==files
                and int232(rec['gpu'],4,4)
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
    parser.add_argument('--offline',type=Path,required=True)
    opts=parser.parse_args()
    flags=[v.split('=',1)[0] for v in sys.argv[1:] if v.startswith('--')]
    flags=['--motion219' if v=='--motion' else v for v in flags]
    if len(set(flags))!=len(flags):
        parser.error('Duplicate argument')
    if opts.offline:
        result=validate(opts.offline,mode=opts.mode,period=opts.period,quality=opts.quality,
                        arm=opts.arm,build=opts.build,library_sha256=opts.library_sha256,
                        resources=opts.resources,motion219=opts.motion219)
        print(json.dumps(result,indent=2,ensure_ascii=False,allow_nan=False))
        return
if __name__=='__main__':
    try:
        main()
    except (OSError, KeyError, IndexError, ValueError, TypeError, RuntimeError, csv.Error,
            zlib.error) as exc:
        sys.exit('Invalid Nora run: '+str(exc))
