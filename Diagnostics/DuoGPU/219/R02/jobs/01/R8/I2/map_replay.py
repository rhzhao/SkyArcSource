#!/usr/bin/env python3
"""Read-only attribution of sealed DuoMap219 runs. This is never an acceptance gate."""
import argparse
import runpy
from collections import Counter, defaultdict
import hashlib
import json
import math
from pathlib import Path
import re
import sys
import zlib

PREFIX = b'DuoMap219 '
RAW = 'map219.jsonl'
COMMIT = 'map219.commit.json'
REQUIRED = {'before.json', 'after.json', 'run.json', 'launch.log', 'metrics.json',
            'libraries.json', 'first60.csv', 'flight.csv', 'load.csv', 'stream.csv', 'startup.csv'}
KINDS = {'renderer', 'ready', 'load', 'cut', 'shell', 'skip', 'invalid', 'frame', 'present',
         'complete', 'notes', 'texture', 'discard', 'request', 'expand', 'upload', 'stream', 'end'}
LIMIT = 4096
ERRORS = (OSError, ValueError, KeyError, TypeError, IndexError, OverflowError, AttributeError, RecursionError)
LIBS = ('apple', 'hardware', 'daylight', 'clear_dusk', 'nocturnal', 'night')
BASE = {
    0:'37769e22b637b0afe00be6566babfbceb13417b427143fa99725c21021a989dd',
    4:'89ba634a6c14d253b61ef9b0f741c11b5828fc7e208fcf968ce16961d1956896',
    5:'231dfbd80d4627b0b204a730088411a581a7ce90c60ddecf2734d841c0dd6ce6',
    1:'20a0a8c643175b3644bca7d691c5c75bcd8a0a041e8ea80da849f91fe2e7f6d9',
    2:'390d1659a8f578c7ccb524aaf35a5ff3ec726028457f7ba1777967c6130d124d',
    3:'ddbc937ce4bf473ee8b5971ea0df4bdcb5b11adc4db4e1cc13719227d1892877',
}
POST = '799513c3f15bac4a84bc4945ab5ab2f2aa2b573e6ee055007841c4dfada2e1e9'


def require(ok, message):
    if not ok:
        raise ValueError(message)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def finite(t):
    return type(t) in (int, float) and math.isfinite(t)


def uint(x):
    return type(x) is int and x >= 0


def record(raw):
    def unique(items):
        obj = dict(items)
        require(len(items) == len(obj), 'duplicate JSON key')
        return obj
    def number(s):
        v = float(s)
        require(math.isfinite(v), 'nonfinite JSON number')
        return v
    value = json.loads(raw.decode('utf8'), object_pairs_hook=unique, parse_float=number,
                       parse_constant=number)
    require(type(value) is dict, 'expected JSON object')
    return value


def read(p):
    require(p.resolve(strict=True) == p and p.is_file() and p.stat().st_size <= 16 << 20,
            'linked or oversized file: ' + p.name)
    with p.open('rb') as f:
        data = f.read((16 << 20) + 1)
    require(len(data) <= 16 << 20, 'input grew')
    return data


def archive(path):
    path = Path(path).absolute()
    stamp = read(path / 'complete.json')  # Never read any other item before closure.
    seal = record(stamp)
    if seal.get('protocol')=='map219-r5':
        host=runpy.run_path(str(Path(__file__).with_name('duo-map-cut.py')))
        summary=host['offline'](path)
        meta=record(read(path/'run.json'))
        folder=host['pair_folder'](path,meta)
        prefix=str(folder.relative_to(path))+'/'
        data={k:read(folder/k) for k in (RAW,COMMIT)}
        data.update({k:read(path/k) for k in ('launch.log','metrics.json')})
        require(read(path/'complete.json')==stamp and
                all(sha(v)==seal['hashes'][(prefix if k in (RAW,COMMIT) else '')+k] for k,v in data.items()),
                'changed R5 archive')
        return meta,data,summary,sha(stamp)
    hashes = seal['hashes']
    minimal = {'run.json','before.json','after.json',RAW,COMMIT}
    require(type(hashes) is dict and len(hashes) <= 64 and
            (REQUIRED <= hashes.keys() or set(hashes)==minimal), 'incomplete receipt')
    data = {}
    for k, expected in hashes.items():
        require(re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]*', k) and k != 'complete.json',
                'unsafe receipt entry')
        raw = read(path / k)
        require(sha(raw) == expected, 'archive hash mismatch: ' + k)
        if k in REQUIRED or k in (RAW, COMMIT):
            data[k] = raw
    for k in (RAW, COMMIT):
        require(k in hashes or not ((path/k).exists() or (path/k).is_symlink()), 'unsealed ' + k)
    require(read(path/'complete.json') == stamp, 'receipt changed')
    meta = record(data['run.json'])
    require(meta['run'] == seal['run'] and re.fullmatch(r'map-[A-Za-z0-9-]{1,44}', meta['run'])
            and meta['schema'] == 2 and meta['entry'] in ('flight','cold')
            and meta['mode'] == meta['entry']+'-map' and uint(meta['build']) and meta['build'] >= 221
            and uint(meta['period']) and meta['period'] <= 1
            and uint(meta['quality']) and meta['quality'] in (1,2), 'wrong run identity')
    require('protocol' not in meta,'Unsealed R5 receipt')
    a, b = (record(data[k+'.json']) for k in ('before', 'after'))
    require(sha(a['devicePin'].encode())=='b2b642ee55cb8e516457ce1dc959b483e4850dceddef0aa1ca7afbf85f1079c6',
            'different 221 archive unit')
    app = dict(bundleIdentifier='org.skyarc.flightlab', version='0.10.32', bundleVersion=str(meta['build']))
    for host in (a, b):
        require(host['matched'] is True and host['app'] == app and host['transport'] == 'wired'
                and host['product'] == 'iPhone19,4' and all(host[k] and host[k] == a[k]
                for k in ('os','osBuild','devicePin','model')), 'different unit / OS / bundle')
    if 'metrics.json' not in data:
        require(meta['build'] > 221 and all(not ((path/k).exists() or (path/k).is_symlink())
                    for k in REQUIRED-minimal), 'partial or hidden legacy evidence')
        return meta, data, None, sha(stamp)
    old = record(data['metrics.json'])
    require(old['run'] == meta['run'] and old['flight_eligible'] is False
            and old['log_sha256'] == sha(data['launch.log'].decode(errors='replace').encode()),
            'legacy summary is not bound to the log')
    for k in ('build','entry','period','quality','stop'):
        require(k not in old or old[k] == meta[k], 'inconsistent summary: '+k)
    return meta, data, old, sha(stamp)


def parse(raw, run, console):
    """LF only. Consume bytes through each terminator, never join torn fragments."""
    rows, issues, index = [], [], defaultdict(list)
    offset = 0
    for n, block in enumerate(raw.split(b'\n'), 1):
        loc = dict(line=n, offset=offset)
        offset += len(block)+1
        if not block and offset == len(raw)+1:
            break
        if console and not block.startswith(PREFIX):
            if b'DuoMap219' in block:
                issues.append(dict(**loc, kind='broken_prefix'))
            continue
        if offset > len(raw):
            issues.append(dict(**loc, kind='unterminated'))
            continue
        payload = block[len(PREFIX):] if console else block
        try:
            r = record(payload)
            require(r['run'] == run and r['event'] in KINDS and finite(r['s']) and r['s'] > 0
                    and uint(r['seq']) and r['seq'] <= LIMIT, 'identity, event, timestamp or sequence')
        except ERRORS as exc:
            issues.append(dict(**loc, kind='bad_record', reason=str(exc)))
            continue
        seq = r['seq']
        cr = len(payload)-len(payload.rstrip(b'\r'))
        if cr > int(console) or b'\r' in payload.rstrip(b'\r'):
            issues.append(dict(**loc, kind='delimiter_anomaly', seq=seq, cr_before_lf=cr, event=r['event']))
        if r['event'] == 'invalid':
            issues.append(dict(**loc, kind='recorder_invalid', seq=seq, reason=r.get('reason')))
        if len(rows) > LIMIT:
            issues.append(dict(**loc, kind='overflow'))
            break
        rows.append(r)
        index[seq].append(n)
    ends = [r for r in rows if r['event']=='end']
    end = ends[0] if len(ends)==1 else {}
    if not end or rows[-1] is not end or not uint(end.get('reserved')) or end['reserved'] != end['seq']:
        issues.append(dict(kind='absent_or_unclosed_end'))
    if end and any(r['s']>end['s'] for r in rows):
        issues.append(dict(kind='event_after_stop'))
    if end.get('stop') not in ('idle','observed','missing','overflow','timeout','invalid','unsettled','unconfirmed'):
        issues.append(dict(kind='unknown_stop'))
    expected = end.get('seq', max(index, default=-1))
    missing = sorted(set(range(expected+1))-index.keys())
    duplicates = {str(k):v for k,v in index.items() if len(v)>1}
    ordered = [x['seq'] for x in rows] == sorted(index)
    kinds = {x['kind'] for x in issues}
    status = ('truncated_or_gap' if missing or kinds & {'bad_record','unterminated','absent_or_unclosed_end','broken_prefix'}
              else 'duplicate_or_unordered' if duplicates or not ordered
              else 'delimiter_anomaly' if kinds == {'delimiter_anomaly'}
              else 'invalid' if issues else 'complete')
    return rows, dict(status=status, events=len(rows), end=end, missing_seq=missing,
                      duplicates=duplicates, ordered=ordered, issues=issues, sha256=sha(raw))


def lab_ok(lab, needed):
    try:
        require(lab['schema']==1 and lab['requested']==lab['actual']=='A' and lab['table']=='on'
                and lab['partial']=='' and lab['seal_version']==2 and lab['post']==POST
                and lab['resources']=='b7223c8befd5f07a' and lab['content']=='9000037dfb342b05'
                and set(lab['libs'])==set(LIBS) and re.fullmatch(
                    r'name="Apple A20 Pro GPU" chip=\S+ apple9=true rt=true rt_render=true '
                    r'requested=true active=true reason="ok"',lab['rt']), 'generation')
        fields = ['A','A']
        for i,name in enumerate(LIBS):
            item = lab['libs'][name]
            loaded = item['loaded']
            require(type(loaded) is bool and uint(item['id']) and item['id']==i and item['error']==''
                    and item['note']=='' and item['origin']==('A' if loaded else '-')
                    and item['sha256']==(BASE[i] if loaded else '') and (loaded or i not in needed), 'library')
            fields.extend([item['origin'],item['sha256'],item['note']])
        h = 0xcbf29ce484222325
        for field in fields+[lab['resources'],lab['content']]:
            for b in field.encode()+b'\xff':
                h = ((h^b)*0x100000001b3)&0xffffffffffffffff
        return lab['seal']==f'{h:016x}'
    except ERRORS:
        return False


def classify(frame, done, shown, previous_gpu, previous_display):
    """Match by (phase,serial), independent of callback arrival order."""
    submit = frame.get('submit_s')
    valid_submit = finite(submit) and 0 < submit <= frame.get('s', 0)
    g = done[0] if len(done)==1 else {}
    a,b = g.get('gpu_start_s'),g.get('gpu_end_s')
    ok = (valid_submit and all(finite(t) for t in (a,b,g.get('s'))) and type(g.get('status')) is int
          and g['status']==4 and submit <= a < b <= g['s'] and previous_gpu < a)
    gpu = 'completed' if ok else 'missing' if not done else 'duplicate' if len(done)>1 else 'invalid'
    p = shown[0] if len(shown)==1 else {}
    t = p.get('present_s')
    if len(shown)!=1:
        display = 'missing' if not shown else 'duplicate'
    elif not valid_submit or not finite(t) or not finite(p.get('s')) or p['s'] < submit:
        display = 'invalid'
    elif t == 0:
        display = 'zero_not_displayed'
    elif t <= max(previous_display,submit) or t > p['s'] or (ok and t < b):
        display = 'invalid_or_unordered'
    else:
        display = 'displayed' if ok else 'positive_gpu_unproven'
    state = ('gpu_completed_not_displayed' if ok and display=='zero_not_displayed'
             else 'displayed' if display=='displayed' else 'unproven')
    return dict(gpu=gpu, presentation=display, state=state, submit_s=submit,
                complete=done, present=shown, gpu_ms=(b-a)*1000 if ok else None,
                present_callback_before_gpu_end=(p['s']<b if ok and finite(p.get('s')) else None),
                present_s=t), (a if ok else previous_gpu), (t if display=='displayed' else previous_display)


def inventory(rows, cut):
    """Separate samples from counts. Upload and stream rows describe overlapping work."""
    notes, phases, tasks, errors = [], [], [], []
    streams = []
    def interval(r):
        return finite(r.get('start_s')) and 0 < r['start_s'] <= r['s']
    for r in rows:
        k = r['event']
        if k=='notes':
            notes.append(r)
            if not interval(r) or r.get('ok') is not True or not uint(r.get('bytes')):
                errors.append(['notes',r['seq']])
        if k=='load':
            detail=r.get('detail')
            if (type(detail) is dict and detail.get('schema')==1 and detail.get('enabled') is True
                    and type(detail.get('phases')) is list):
                phases.extend(detail['phases'])
            else:
                errors.append(['load',r['seq']])
        if k not in ('stream','request','expand','upload','discard','texture'):
            continue
        if k not in ('request','discard') and not interval(r):
            errors.append(['interval',r['seq']])
            continue
        when = r.get('start_s',r['s'])
        if not finite(when):
            errors.append(['timestamp',r['seq']])
            continue
        scope = ('unknown' if cut is None else 'pre_cut' if r['s'] < cut
                 else 'cross_cut' if when < cut else 'map')
        tasks.append((scope,r))
        if k=='stream':
            ids = r.get('missing')
            if not (type(ids) is list and all(uint(x) and x<2304 for x in ids) and len(set(ids))==len(ids)
                    and all(uint(r.get(x)) for x in ('jobs','active','wanted','uploads','charged_bytes','resident_bytes'))
                    and len(ids)<=r['wanted']<=168 and r['active']<=168 and r.get('settle') is False
                    and r.get('stopped') is False and r.get('pending') is bool(ids or r['jobs'])):
                errors.append(['stream',r['seq']])
            elif scope=='map':
                streams.append(r)
        elif k=='texture':
            if not uint(r.get('bytes')) or not r['bytes']:
                errors.append(['texture',r['seq']])
        elif not (uint(r.get('tile')) and r['tile']<2304 and (k=='request' or uint(r.get('charged_bytes')))
                  and (k!='upload' or r.get('ok') is True)):
            errors.append([k,r['seq']])
    if [n.get('phase') for n in notes] not in (['absent'], ['read','decode']):
        errors.append(['notes_sequence'])
    names = {'init','scene_build_start','lib_apple','lib_hardware','rt_gate','content_digest','scene_build_end'}
    if not names <= {x.get('phase') for x in phases if type(x) is dict and finite(x.get('ms')) and x['ms']>=0}:
        errors.append(['missing_load_phases'])
    if not any(r['event']=='texture' for _,r in tasks):
        errors.append(['missing_textures'])
    last = streams[-1] if streams else None
    io = {r['phase']:(r['s']-r['start_s'])*1000 for r in notes
          if interval(r) and r.get('phase') in ('read','decode')}
    return dict(notes=notes,notes_read_ms=io.get('read'),notes_decode_ms=io.get('decode'),
                load_phases=phases,issues=errors,
                event_counts={scope:dict(Counter(r['event'] for s,r in tasks if s==scope))
                              for scope in ('pre_cut','cross_cut','map','unknown')},
                map_samples=len(streams), last_snapshot=last,
                last_snapshot_settled=bool(last and not last['pending']),
                peak_missing=max((len(r['missing']) for r in streams), default=None),
                peak_resident_bytes=max((r['resident_bytes'] for r in streams),default=None),
                uploads=sum(r['uploads'] for r in streams) if streams else None,
                charged_bytes=sum(r['charged_bytes'] for r in streams) if streams else None)


def analyze(rows, meta, source_ok):
    groups = defaultdict(list)
    errors = []
    buckets = {k:defaultdict(list) for k in ('frame','present','complete')}
    for r in rows:
        k = r['event']
        groups[k].append(r)
        if k in buckets:
            if type(r.get('map')) is not bool or not uint(r.get('serial')) or not 1<=r['serial']<=60:
                errors.append(['bad_callback_key',r['seq']])
                continue
            buckets[k][r['map'],r['serial']].append(r)
    def one(k):
        if len(groups[k])!=1:
            errors.append(['count',k,len(groups[k])])
            return {}
        return groups[k][0]
    launch, switch, ready, end = map(one, ('renderer','cut','ready','end'))
    one('load')
    flight = meta['entry']=='flight'
    cut = switch.get('s')
    if not (launch.get('seq')==0 and launch.get('entry')==meta['entry']
            and uint(launch.get('build')) and launch['build']==meta['build']
            and uint(switch.get('flight_frames'))
            and switch.get('flight_frames')==(60 if flight else 0)
            and launch and ready and switch and launch['s']<=min(cut, ready['s'])
            and (ready['s']<=cut and ready['seq']<switch['seq'] if flight
                 else cut<=ready['s'] and switch['seq']<ready['seq'])):
        errors.append(['boundary'])
    q,p = meta['quality'], meta['period']
    needed = {0,1}
    if flight and q==1:
        needed.add(2+p)
    lab = ready.get('lab',{})
    generation = lab_ok(lab,needed)
    if not generation:
        errors.append(['unverified_generation_or_libraries'])
    frames = buckets['frame']
    n = sum(is_map for is_map,i in frames)
    required = ([(False,i) for i in range(1,61)] if flight else [])+[(True,i) for i in range(1,n+1)]
    if not n or list(frames)!=required or any(len(v)!=1 for v in frames.values()):
        errors.append(['submission_order_or_count'])
    if groups['invalid']:
        errors.append(['recorder_invalid'])
    if not ((n==60 and end.get('stop')=='observed') or (0<n<60 and end.get('stop')=='idle')):
        errors.append(['stop_or_count'])
    prev, camera, vp, vp_count = 0, None, None, 0
    for (m,i),items in frames.items():
        r = items[0]
        lib = 1 if m or q==2 else 2+p
        size = (1536,1081) if q==1 else (2853,2007)
        if not (all(uint(r.get(k)) for k in ('quality','period','library','camera','w','h','out_w','out_h'))
                and (r['quality'],r['period'],r['library'],r['camera'])==(q,p,lib,0)
                and (r['w'],r['h'],r['out_w'],r['out_h'])==(*size,2853,2007)
                and r.get('rt') is True and r.get('fx') is (q==1) and r.get('preview') is False
                and type(r.get('streaming')) is bool and uint(r.get('allocated_bytes')) and r['allocated_bytes']>0
                and all(finite(r.get(k)) for k in ('x','y','z','start_s','submit_s','encode_ms','drawable_ms'))
                and min(r['encode_ms'],r['drawable_ms'])>=0 and ready and cut is not None
                and ready['s']<=r['start_s']<=r['submit_s']<=r['s'] and prev<r['submit_s']
                and ready['seq']<r['seq'] and
                (cut<=r['start_s'] and switch['seq']<r['seq'] if m else
                 r['s']<=cut and r['seq']<switch['seq'])):
            errors.append(['frame_identity_or_time',m,i])
        else:
            prev = r['submit_s']
        matrix = r.get('vp')
        if matrix is not None:
            if type(matrix) is list and len(matrix)==16 and all(finite(z) for z in matrix) and any(matrix):
                vp_count += 1
            else:
                errors.append(['bad_vp',m,i])
        if m:
            pos = [r.get(k) for k in ('x','y','z','camera')]
            if camera is None:
                camera, vp = pos, matrix
            elif pos!=camera or matrix!=vp:
                errors.append(['map_motion',i])
    if vp_count!=len(frames) and (vp_count or meta['build']!=221):
        errors.append(['missing_vp'])
    expected = ([(False,60)] if flight else []) + [(True,i) for i in range(1,max(
        [i for m,i in frames if m], default=0)+1)]
    for k in ('present','complete'):
        for key in buckets[k]:
            if key not in expected or key not in frames:
                errors.append(['orphan',k,*key])
                if key not in expected:
                    expected.append(key)
    observed, pg, pt = [], 0, 0
    for key in expected:
        m,i = key
        frame = frames[key][0] if len(frames.get(key,()))==1 else {}
        verdict, pg, pt = classify(frame,buckets['complete'][key],buckets['present'][key],pg,pt)
        if meta.get('protocol')=='map219-r5':
            def timely(cb):
                return bool(frame and uint(frame.get('epoch')) and frame['epoch']==frame.get('seq',-2)+1
                            and uint(cb.get('epoch')) and cb['epoch']==frame['epoch'] and cb['seq']>frame['seq']
                            and finite(frame.get('submit_s')) and 0<=cb['s']-frame['submit_s']<5)
            # Show the raw callback even when the linkage is insufficient.
            done,shown_rows=verdict['complete'],verdict['present']
            gpu_bound=len(done)==1 and timely(done[0])
            display_bound=(len(shown_rows)==1 and timely(shown_rows[0]) and all(
                uint(shown_rows[0].get(k)) and shown_rows[0][k]==frame.get(k)
                for k in ('drawable_id','settle_epoch')))
            verdict.update(gpu_bound=gpu_bound,presentation_bound=display_bound)
            if not gpu_bound or not display_bound:
                errors.append(['callback_binding',m,i])
                verdict['state']='unproven'
                if not gpu_bound and verdict['gpu']=='completed':
                    verdict.update(gpu='unbound',gpu_ms=None)
                if not display_bound and verdict['presentation']=='displayed':
                    verdict['presentation']='positive_unbound'
        observed.append(dict(phase='map' if m else 'flight', serial=i, frame_seq=frame.get('seq'),
                             submissions=frames.get(key,[]), streaming=frame.get('streaming'), **verdict))
    maps = [r for r in observed if r['phase']=='map']
    tail = next((r for r in observed if r['phase']=='flight' and r['serial']==60),None)
    first = maps[0] if maps and maps[0]['serial']==1 else None
    last = maps[-1] if maps else None
    summary = inventory(rows,cut)
    if generation:
        for name, fields in [('content_digest',['content='+lab['content']]),
                             ('scene_build_end',['content='+lab['content'],'res='+lab['resources']])]:
            stamps=[x for x in summary['load_phases'] if type(x) is dict and x.get('phase')==name]
            if len(stamps)!=1 or not set(fields)<=set(str(stamps[0].get('extra','')).split()):
                summary['issues'].append(['missing_or_mixed_content_digest',name])
                generation=False
                errors.append(['load_generation',name])
    def shown(row):
        return bool(row and row['state']=='displayed')
    ok = source_ok and not errors
    proven = ok and shown(first)
    complete = ok and bool(maps) and all(map(shown,maps))
    last_stream = summary['last_snapshot']
    final = bool(ok and last and last_stream and summary['last_snapshot_settled'] and not summary['issues']
                 and last['streaming'] is False and last_stream['s']<=last['submit_s'] and shown(last))
    state = ('display_complete' if complete else 'first_screen_unproven' if not proven
             else 'first_displayed_later_incomplete')
    zero = [r['serial'] for r in maps if r['presentation']=='zero_not_displayed']
    coverage = (bool(maps) and not any(e[0] in ('orphan','bad_callback_key','submission_order_or_count')
                                     for e in errors)
                and all(len(r['present'])==len(r['complete'])==1 for r in observed))
    captured_map = [r for r in groups['frame'] if r.get('map') is True]
    memory = [r['allocated_bytes'] for r in captured_map if uint(r.get('allocated_bytes'))]
    return dict(issues=errors, generation_bound=generation, resource_seal=lab.get('seal') if generation else None,
                view_evidence='vp_recorded' if vp_count and vp_count==len(frames) else 'vp_unproven',
                map_xyz_camera=camera, map_vp=vp, flight_submissions=sum(not m for m,i in frames),
                map_submissions=n, remaining_to_60=60-n, observed_limit=60,
                first_callback=first['presentation'] if first else 'missing',
                complete_callback_coverage=coverage, sampled_map_peak_allocated_bytes=max(memory,default=None),
                shells=len(groups['shell']), skips=dict(Counter(str(r.get('reason')) for r in groups['skip'])),
                stop=end.get('stop'), natural_short=bool(ok and n<60 and end.get('stop')=='idle'),
                gpu_completed_map_serials=[r['serial'] for r in maps if r['gpu']=='completed'],
                zero_present_map_serials=zero,
                first_screen='displayed' if proven else 'unproven', display=state,
                final_settled_display='displayed' if final else 'unproven',
                transition_display_complete=bool(complete and (not flight or shown(tail))),
                renderer_to_first_present_ms=(first['present_s']-launch['s'])*1000 if proven else None,
                cut_to_first_present_ms=(first['present_s']-cut)*1000 if proven else None,
                flight_to_first_present_ms=(first['present_s']-tail['present_s'])*1000
                if proven and shown(tail) else None, callbacks=observed, streaming=summary)


def replay(path):
    meta, data, old, receipt = archive(path)
    launch = data.get('launch.log',b'')
    console, wire = parse(launch,meta['run'],True)
    if old is None:
        wire = dict(status='not_collected')
    flags = [s for s in ('Duo219 stale','Duo219 unbound','Metal submission error','A1 scene error:',
             'Terrain worker disconnected','Terrain worker unavailable','DuoMapFile219 error','Metal render target allocation failed')
             if s.encode() in launch]
    trace, origin = console, 'launch.log'
    export = {'console':wire, 'runtime_flags':flags, 'independent':{'status':'not_collected'}}
    usable = wire['status']=='complete' and wire['end'].get('stop')==meta['stop']
    modern=meta.get('protocol')=='map219-r5'
    if RAW in data or COMMIT in data or meta['build']!=221:
        usable = False
        export['independent'] = {'status':'missing_or_uncommitted'}
        if RAW in data and COMMIT in data:
            body = data[RAW]
            file_rows, details = parse(body,meta['run'],False)
            export['independent'] = details
            try:
                marker = record(data[COMMIT])
                expected=dict(schema=2 if modern else 1,run=meta['run'],build=meta['build'],entry=meta['entry'],
                        bytes=len(body),lines=len(file_rows),crc32=f'{zlib.crc32(body):08x}',
                        stop=details['end']['stop'],reserved=details['end']['reserved'])
                if modern and any('launch' in r for r in file_rows):
                    key=file_rows[0]['launch']
                    require(type(key) is str and re.fullmatch('[0-9a-f]{32}',key) and int(key,16)>0
                            and all(r['launch']==key for r in file_rows),'cross-launch archive')
                    expected.update(schema=3,launch=key)
                require(marker==expected and all(uint(marker[k]) for k in ('schema','build','bytes','lines','reserved')),
                        'file commit mismatch')
                details['commit_verified'] = True
                trace, origin = file_rows, RAW
                # Match intact console events by their original sequence, never splice the streams.
                by_seq = {r['seq']:r for r in trace}
                conflicts = [r['seq'] for r in console if
                             json.dumps(r,sort_keys=True) != json.dumps(by_seq.get(r['seq']),sort_keys=True)]
                export['console_conflicts'] = conflicts
                stop_matches = meta.get('stop')==details['end']['stop']
                # The original console parser can report invalid solely on transport damage.
                transport_only = (old is not None and wire['status'] in ('delimiter_anomaly','truncated_or_gap')
                                  and meta.get('stop') in ('invalid','console-exit','timeout'))
                usable = details['status']=='complete' and not conflicts and (stop_matches or transport_only)
            except ERRORS as e:
                details['commit_verified'] = False
                details['commit_error'] = str(e)
    if 'error' in meta:
        flags.append('host_error')
    if modern:
        export['console_exit']=meta.get('console')
        usable=usable and old.get('handoff_confirmed') is True and old['status'] in ('complete','settled_short')
    elif meta['build']!=221:
        usable=False
        export['legacy_only']=True
    export['qualified_source'] = bool(usable and not flags)
    result = analyze(trace,meta,export['qualified_source'])
    return dict(run=meta['run'], entry=meta['entry'], build=meta['build'],period=meta['period'],
                quality=meta['quality'], receipt_sha256=receipt, flight_eligible=False, acceptance=False,
                original=(dict(status=old['status'],stop=meta['stop'],errors=dict(Counter(old['errors'])),
                               metrics_sha256=sha(data['metrics.json'])) if old is not None
                          else dict(status='not_collected')),
                r3='not_accepted', evidence=origin, export=export, **result)


def scan(root):
    require(root.absolute().resolve(strict=True)==root.absolute() and root.is_dir(),'invalid root')
    for i in range(1,9):
        folder = root/f'cmpMap{i}'
        if folder.is_dir() and not folder.is_symlink():
            for p in sorted(folder.iterdir()):
                if not p.is_symlink() and p.is_dir() and (p/'complete.json').is_file():
                    yield p


def main():
    parser=argparse.ArgumentParser(description=__doc__,allow_abbrev=False)
    arg=parser.add_mutually_exclusive_group(required=True)
    arg.add_argument('--offline',type=Path,nargs='+',metavar='RUN')
    arg.add_argument('--root',type=Path,help='scan only closed cmpMap1..8 child runs')
    opts=parser.parse_args()
    runs=[]
    seen=set()
    error=False
    try:
        paths = opts.offline or list(scan(opts.root))
        require(paths,'no sealed runs')
        for path in paths:
            key = str(path.parent.name+'/'+path.name)
            try:
                report = replay(path)
                require(report['run'] not in seen,'repeated run')
                seen.add(report['run'])
                runs.append(dict(directory=key,**report))
            except ERRORS as exc:
                error=True
                runs.append(dict(directory=key, archive_error=str(exc),acceptance=False,flight_eligible=False))
    except ERRORS as exc:
        print(str(exc),file=sys.stderr)
        return 1
    print(json.dumps(dict(schema=1, purpose='offline attribution only',acceptance=False,flight_eligible=False,
                          runs=runs),ensure_ascii=False,allow_nan=False,indent=2))
    return int(error)


if __name__=='__main__':
    sys.exit(main())
