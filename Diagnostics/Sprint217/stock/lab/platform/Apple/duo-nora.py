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
import math
from pathlib import Path
import runpy
import secrets
import statistics as stats
import sys
import time

ROOT = Path(__file__).resolve().parent
SHOTS = (150, 264, 429, 504)
LABELS = ['01', '02', '03', '04']
LEAD, N = 60, 630
MODES = ('nora', 'nora-photos', 'nora-stages')


def read(p):
    with p.open() as f:
        return list(csv.DictReader(f))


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


def validate(run_dir):
    meta = json.loads((run_dir / 'run.json').read_text())
    path = run_dir / 'data'
    mode, p = meta['mode'], int(meta['period'])
    if mode not in MODES or p not in (0, 1) or int(meta['build']) < 217:
        raise ValueError('Invalid run metadata')
    flight, trace = read(path / 'flight.csv'), read(path / 'nora.csv')
    if not flight or len(trace) != len(flight) or list(dict.fromkeys(r['id'] for r in flight)) != LABELS:
        raise ValueError('Incomplete flight')
    sizes = set()
    last = -math.inf
    for i, (r, t) in enumerate(zip(flight, trace)):
        clock = float(r['t'])
        if not all(math.isfinite(float(t[k])) for k in ('cx','cy','cz','throttle','agl','gear')) or not (last < clock < 21) or clock - last > 1 and i:
            raise ValueError(f'Clock discontinuity {clock} after {last}')
        last = clock
        if mode != 'nora' and abs(clock - (i - LEAD) / 30.) > .00001:
            raise ValueError('Unexpected fixed step')
        if int(t['serial']) != i+1 or r['id'] != t['id'] or r['t'] != t['t'] or not r['scene'].startswith('Nora-'+r['id']):
            raise ValueError('Trace identity mismatch')
        if any(r[k] != '0' for k in ['low_power', 'interrupted', 'weather', 'mist_test', 'full_mirror']) or r['status'] != '4':
            raise ValueError('Invalid frame, weather or override')
        if any(r[k] != '1' for k in ['quality','fx','rt']) or int(r['period']) != p or float(t['gear']) != 0.:
            raise ValueError('Balanced settings, period, RT, MetalFX or gear changed')
        if int(t['shot']) != int(mode == 'nora-photos' and i-LEAD in SHOTS):
            raise ValueError('Capture index mismatch')
        if t['aircraft'] != 'Arc07' or (clock >= 0 and abs(float(t['throttle']) - 0.57) >= .005):
            raise ValueError('Wrong aircraft or throttle')
        sizes.add(tuple(int(r[k]) for k in ['w','h','out_w','out_h']))
        r.update(t)
    if len(sizes) != 1 or float(flight[0]['t']) != -2. or last < 20.8:
        raise ValueError('Changed resolution or incomplete flight')
    if mode != 'nora' and len(flight) != N + LEAD:
        raise ValueError('Incomplete fixed flight')
    rows = [r for r in flight if float(r['t']) >= 0]
    result = dict(build=meta['build'], mode=mode, period=p, size=next(iter(sizes)),
                  lead_frames=len(flight)-len(rows), lead_uploads=sum(int(r['uploads']) for r in flight if float(r['t'])<0),
                  lead_missing=sum(not (0 < float(r['present_s']) < math.inf) for r in flight if float(r['t'])<0))
    if mode == 'nora':
        result['all'] = summarize(rows)
        result['sections'] = {n:summarize([r for r in rows if r['id']==n]) for n in LABELS}
        result['transition'] = summarize([r for r in rows if SHOTS[2]/30 <= float(r['t']) <= SHOTS[3]/30])
    else:
        for k, i in enumerate(SHOTS):
            r = rows[i]
            if r['id'] != LABELS[k] or abs(float(r['agl']) - (371,241,148,133)[k])>1 or abs(float(r['speed'])-(181,206,232,246)[k])>1:
                raise ValueError('View not at the designated pose')
        if mode == 'nora-photos':
            if sorted(f.stem for f in path.glob('*.png')) != LABELS:
                raise ValueError('Photo set incomplete')
            for n in LABELS:
                with (path / (n+'.png')).open('rb') as f:
                    data=f.read(24)
                if data[:8] != b'\x89PNG\r\n\x1a\n' or tuple(int.from_bytes(data[i:i+4],'big') for i in (16,20))!=result['size'][2:]:
                    raise ValueError('Unexpected image format')
        else:
            stage_map={}
            for counter in read(path/'stages.csv'):
                index = int(counter['repeat']) - 1
                if index<0 or index>=len(flight) or counter['id']!=flight[index]['id']:
                    raise ValueError('Bad stage frame number')
                slot=stage_map.setdefault(index,{})
                if counter['stage'] in slot:
                    raise ValueError('Duplicate counter')
                slot[counter['stage']]=float(counter['f_ms'])
            for i,r in enumerate(flight):
                slot=stage_map.get(i,{})
                if any(not math.isfinite(x) or x < 0 for x in slot.values()):
                    raise ValueError('Invalid stage duration')
                if not {'Survey and flight','Composite'} <= slot.keys() or ('Planar reflection' in slot)!=bool(int(r['planar'])):
                    raise ValueError(f'Missing or inconsistent pass at {i+1}')
            result['markers']={n:stage_map[i+LEAD] for n,i in zip(LABELS,SHOTS)}
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode',choices=MODES,nargs='?',default='nora')
    parser.add_argument('--period',type=int,choices=(0,1),default=1)
    how=parser.add_mutually_exclusive_group(required=True)
    how.add_argument('--output',type=Path)
    how.add_argument('--offline',type=Path)
    opts=parser.parse_args()
    if opts.offline:
        print(json.dumps(validate(opts.offline),indent=2,ensure_ascii=False))
        return
    helpers=runpy.run_path(str(ROOT / 'install-duo.py'))
    device, udid=helpers['duo']()
    build=int(helpers['device_build'](device) or 0)
    if build<217:
        parser.error('This build does not support Nora')
    label=f'{opts.mode}-{build}-'+datetime.now().strftime('%Y%m%d-%H%M%S-')+secrets.token_hex(3)
    dest=opts.output.resolve()/label
    dest.mkdir(parents=True,exist_ok=False)
    opts.shot=opts.mist_test=None
    opts.photo_weather=0
    opts.full_mirror=False
    meta=dict(build=build,mode=opts.mode,period=opts.period,ids=LABELS,weather=0,run=label,start=time.time())
    (dest/'run.json').write_text(json.dumps(meta,indent=2))
    print(dest,flush=True)
    runpy.run_path(str(ROOT/'duo-flight.py'))['record'](device,dest,label,opts)
    if helpers['duo']()!=(device,udid) or int(helpers['device_build'](device))!=build:
        raise RuntimeError('Device or build changed')
    result=validate(dest)
    (dest/'metrics.json').write_text(json.dumps(result,indent=2,ensure_ascii=False))
    print(result,flush=True)


if __name__=='__main__':
    try:
        main()
    except (OSError, ValueError, RuntimeError) as exc:
        sys.exit(str(exc))
