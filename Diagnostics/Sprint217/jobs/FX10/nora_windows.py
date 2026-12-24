#!/usr/bin/env python3
"""Read only completed Nora 217 stage CSVs. No benchmark or artifact mutation.
Run python3 -B nora_windows.py [--tag flight1] [--quality 1] [--out my_snapshot].
All frame ranges in the output are inclusive. No speedup or FPS calculation.
"""
import argparse
import csv
import hashlib
import io
import json
import math
import re
from collections import defaultdict
from datetime import datetime
from itertools import groupby
from pathlib import Path
from statistics import mean

HERE = Path(__file__).resolve().parent
NORA = HERE.parents[1] / 'stock/nora'
ORIGINAL = {'A': None, 'B': None, 'Lake': 'A', 'MixLake': 'B',
            'MixPH2glass': 'B', 'MixPH3city_rt': 'B', 'MixPH3all_shadow': 'B',
            'M03stable': None, 'SEA': None}
PATTERN = re.compile(r'(\w+)-([01])-([12])-stages-(\w+)')
PHOTOS = (150, 264, 429, 504)
START = (0, 207, 347, 467, 630)
POSE = 'id frame t x y z cx cy cz speed agl bank throttle gear lib quality period'.split()
MAIN, MIRROR = 'Survey and flight', 'Planar reflection'
SUN = 'Foliage sunlight'
REQUIRED = {MAIN, 'Cloud volume', 'Articulated aircraft sunlight', 'Edge AA and grade'}
FLOATS = 't_ms advance_us wait_us gen_worker_us gen_inline_us stale_gen_us upload_us'.split()
LEDGER = ('uploads upload_charged_bytes upload_resident_bytes upload_failed upload_skipped '
          'evicted evicted_bytes stale rejected requested queue_full gen_worker gen_inline '
          'stopped pending disk_read_bytes').split()


def check(ok, msg):
    if not ok:
        raise ValueError(msg)


def number(x, nonnegative=True):
    v = float(x)
    check(math.isfinite(v) and (v >= 0 or not nonnegative), f'bad number {x}')
    return v


def load_csv(path, hashes):
    data = path.read_bytes()
    hashes[path.name] = hashlib.sha256(data).hexdigest()
    reader = csv.DictReader(io.StringIO(data.decode('utf-8')))
    rows = list(reader)
    check(rows and len(set(reader.fieldnames)) == len(reader.fieldnames)
          and all(None not in r and None not in r.values() for r in rows), 'malformed ' + path.name)
    return rows


def read_run(path, key):
    arm, period, q, tag = key
    lib = 'hardware' if q == '2' else ('clear_dusk' if period == '1' else 'daylight')
    proof = int(arm not in ('A', 'M03stable', 'Lake'))
    hashes = {}
    check((path / 'ok').is_file(), 'no ok')
    raw, stages, stream = [load_csv(path / (n+'.csv'), hashes) for n in ('raw', 'stages', 'stream')]
    check(len(raw) == len(stream) == 690, 'need 690 raw and stream rows')
    samples = defaultdict(dict)
    for r in stages:
        k, label = int(r['repeat']), r['stage']
        check(1 <= k <= 690 and raw[k-1]['id'] == r['id'] and label not in samples[k],
              f'bad or duplicate timestamp {k} {label}')
        intervals = {}
        for s in 'vf':
            start, width = number(r[s+'_start_ms']), number(r[s+'_ms'])
            intervals[s] = (start, start + width, width)
        samples[k][label] = intervals

    frames, poses = {}, {}
    active = charged = 0
    prev = -1
    for i, (r, line) in enumerate(zip(raw, stream)):
        f = i - 60
        ident = '%02d' % sum(f >= b for b in (-60, *START[1:-1]))
        check(int(r['serial']) == i+1 and int(r['frame']) == f and r['id'] == ident and
              abs(number(r['t'], False) - f/30) < 0.000005, f'raw clock or marker f{f}')
        check((r['lib'], r['period'], r['quality'], r['gear']) == (lib, period, q, '0'),
              f'program or gear f{f}')
        poses[f] = tuple(r[k] for k in POSE)
        for k in POSE[1:-3]:
            number(r[k], False)
        skip, planar = int(r['skip']), int(r['planar'])
        check(int(r['proof']) == proof and skip in (0, 1) and skip <= proof and planar in (0,1) and not (skip and planar),
              f'unexpected SEA path f{f}')
        stage = samples[i+1]
        check(REQUIRED <= stage.keys() and (MIRROR in stage) == bool(planar),
              f'missing stage or inconsistent planar f{f}')
        gpu = number(r['gpu_ms'])
        check(gpu > 0, f'GPU duration f{f}')
        end = max(interval[1] for pair in stage.values() for interval in pair.values())
        mv, mf = stage[MAIN]['v'], stage[MAIN]['f']
        pv, pf = (stage[MIRROR]['v'], stage[MIRROR]['f']) if planar else ((0,0,0), (0,0,0))
        def overlap(a, b):
            return max(0., min(a[1], b[1]) - max(a[0], b[0]))

        u = {k: (number(v) if k in FLOATS else int(v)) for k, v in line.items()}
        check(all(x >= 0 for x in u.values()) and u['seq'] == i and u['steps'] == 1 and
              u['settle'] == 0 and u['pending'] == int(r['pending']) and u['t_ms'] > prev,
              f'stream clock, advance or pending f{f}')
        if i:
            frames[f-1]['next_advance_ms'] = u['t_ms'] - prev
        prev = u['t_ms']
        active += u['uploads'] - u['evicted']
        charged += u['upload_charged_bytes'] - u['evicted_bytes']
        check(active == u['active'] and charged == u['charged_bytes'] <= u['limit_bytes'],
              f'broken streaming ledger f{f}')
        # Stage timestamps and GPU command timestamps use different calibration.
        # Keep small positive excursions visible. Never rescale either measurement.
        frames[f] = dict(frame=f, serial=i+1, marker=ident, sim_s=f/30, heat=int(r['heat']),
                         gpu_ms=gpu, encode_ms=number(r['encode_ms']), allocated=int(r['allocated']),
                         proof=proof, skip=skip, planar=planar, foliage_stage=int(SUN in stage),
                         main_f_ms=mf[2], main_v_ms=mv[2], main_f_start_ms=mf[0], main_v_start_ms=mv[0],
                         mirror_f_ms=pf[2] if planar else None, mirror_v_ms=pv[2] if planar else None,
                         mirror_f_start_ms=pf[0] if planar else None,
                         overlap_main_v_mirror_f_ms=overlap(mv,pf), overlap_main_f_mirror_f_ms=overlap(mf,pf),
                         overlap_main_v_main_f_ms=overlap(mv,mf), stage_end_ms=end, end_minus_gpu_ms=end-gpu,
                         stage_nonpositive=int(any(x[2] <= 0 for st in stage.values() for x in st.values())),
                         next_advance_ms=None, **u)
    check((path / 'ok').is_file(), 'ok disappeared')
    return dict(path=path.name, arm=arm, period=period, quality=q, lib=lib, tag=tag, proof=proof,
                pose_sha256=hashlib.sha256(json.dumps(poses, sort_keys=True).encode()).hexdigest(),
                csv_sha256=hashes, stage_rows=len(stages)), frames


def pct(xs, fraction):
    ys = sorted(xs)
    where = fraction * (len(ys)-1)
    i = int(where)
    return ys[i] + (where-i)*(ys[math.ceil(where)]-ys[i])


def mean_if(rows, k):
    xs = [r[k] for r in rows if r[k] is not None]
    return mean(xs) if xs else None


def summary(rows):
    gpu = [r['gpu_ms'] for r in rows]
    main = [r['main_f_ms'] for r in rows]
    mx = max(rows, key=lambda r:r['gpu_ms'])
    result = dict(n=len(rows), heat=','.join(map(str, sorted({r['heat'] for r in rows}))),
                  gpu_mean_ms=mean(gpu), gpu_total_ms=math.fsum(gpu), gpu_p95_ms=pct(gpu,.95),
                  gpu_p99_ms=pct(gpu,.99), gpu_max_ms=mx['gpu_ms'], gpu_max_frame=mx['frame'],
                  main_f_p95_ms=pct(main,.95), main_f_p99_ms=pct(main,.99),
                  encode_p95_ms=pct([r['encode_ms'] for r in rows],.95),
                  encode_max_ms=max(r['encode_ms'] for r in rows),
                  charged_peak=max(r['charged_bytes'] for r in rows),
                  allocated_peak=max(r['allocated'] for r in rows),
                  upload_frames=sum(r['uploads'] > 0 for r in rows),
                  upload_max_us=max(r['upload_us'] for r in rows),
                  upload_max_frame=max(rows,key=lambda r:r['upload_us'])['frame'] if any(r['upload_us'] for r in rows) else None,
                  overrun_max_ms=max(0., max(r['end_minus_gpu_ms'] for r in rows)))
    for k in ('main_f_ms main_v_ms main_f_start_ms main_v_start_ms mirror_f_ms mirror_v_ms '
              'overlap_main_v_mirror_f_ms overlap_main_f_mirror_f_ms overlap_main_v_main_f_ms '
              'encode_ms next_advance_ms').split():
        result[k] = mean_if(rows, k)
    for k in ['planar','skip','foliage_stage','stage_nonpositive', *LEDGER, *FLOATS[1:]]:
        result[k] = sum(r[k] for r in rows)
    return result


def windows():
    spans = dict(full=(-60,629), lead=(-60,-1), official=(0,629), first60=(0,59),
                 bridge03_04=(429,504), strip03_04=(424,559), strip02=(252,276),
                 before557=(467,556), tail557=(557,629), around557=(542,571))
    for i, (a,b,f) in enumerate(zip(START,START[1:],PHOTOS),1):
        spans.update({f'seg{i:02d}':(a,b-1), f'anchor{i:02d}':(f,f), f'center30_{i:02d}':(f-15,f+14),
                      f'entry6_{i:02d}':(a,a+5), f'next9_{i:02d}':(a+6,a+14), f'late_{i:02d}':(a+15,b-1)})
        if i < 4:
            spans[f'boundary{i:02d}_{i+1:02d}'] = (b-15,b+14)
    return spans


def span(frames,a,b):
    return [frames[j] for j in range(a,b+1)]


def peaks(frames):
    # Sliding 30 consecutive simulated poses, never cross a process boundary.
    sums = {j: math.fsum(frames[k]['gpu_ms'] for k in range(j,j+30)) for j in range(601)}
    def best(choices):
        a = max(choices, key=sums.get)
        return a, a+29
    out = {'slow30': best(sums), 'slow30_bridge03_04':best(range(429,477))}
    crossings = []
    for i, (a,b) in enumerate(zip(START,START[1:]),1):
        out[f'slow30_seg{i:02d}'] = best(range(a,b-29))
        if i < 4:
            choices = range(b-29,b)
            crossings.extend(choices)
            out[f'slow30_cross{i:02d}_{i+1:02d}'] = best(choices)
    out['slow30_cross_any'] = best(crossings)
    return out


def classify(r):
    if r['uploads']:
        return 'upload'
    if (r['stale'] or r['rejected'] or r['evicted'] or r['queue_full'] or r['upload_skipped']
            or r['upload_failed'] or r['stopped'] or r['gen_worker'] or r['gen_inline']):
        return 'turnover'
    if r['pending'] or r['jobs_in_flight']:
        return 'pending'
    return 'quiet'


def fmt(x):
    return f'{x:.6f}' if isinstance(x,float) else x


def write_csv(dest, name, rows):
    with (dest/name).open('x', newline='', encoding='utf-8') as out:
        if rows:
            w = csv.DictWriter(out, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows({k:fmt(x) for k,x in row.items()} for row in rows)


def fixed(r):
    return {k:r[k] for k in ['path','arm','period','quality','lib','tag','proof']}


def risk(x,y):
    return (x['heat'] != y['heat'] or x['planar'] != y['planar'] or x['proof'] != y['proof']
            or x['foliage_stage'] != y['foliage_stage'] or x['stage_nonpositive'] or y['stage_nonpositive']
            or x['active'] != y['active'] or x['charged_bytes'] != y['charged_bytes']
            or classify(x) != 'quiet' or classify(y) != 'quiet')


def comparisons(groups, frames, cache):
    pairs, repeats = [], []
    for (period,q,lib,pose), arms in groups.items():
        group = dict(period=period, quality=q, lib=lib, pose_sha256=pose)
        for arm, names in arms.items():
            for key in windows():
                baseline = ORIGINAL[arm]
                vals = [cache[n][key] for n in names]
                rep = dict(**group, arm=arm, window=key, runs=len(vals), paths='|'.join(names),
                           heat='|'.join(v['heat'] for v in vals))
                for metric in ['gpu_mean_ms','main_f_ms','main_v_ms','encode_ms','uploads','pending']:
                    series = [v[metric] for v in vals]
                    rep[metric+'_min'], rep[metric+'_max'] = min(series), max(series)
                    rep[metric+'_span_pct'] = (100*(max(series)-min(series))/min(series)
                                               if len(vals)>1 and min(series)>0 else None)
                repeats.append(rep)
                # Include each reference separately. Do not average repeated flights or
                # choose a single conveniently close matching control after the fact.
                if baseline is None:
                    continue
                a,b = windows()[key]
                for probe in names:
                    for ref in arms.get(baseline,[]):
                        left,right = span(frames[ref],a,b),span(frames[probe],a,b)
                        quiet = [(x,y) for x,y in zip(left,right) if not risk(x,y)]
                        row = dict(**group, window=key, first=a,last=b, reference=ref,probe=probe,
                                   n=len(left),quiet_matched_n=len(quiet),
                                   heat_mismatch=sum(x['heat']!=y['heat'] for x,y in zip(left,right)),
                                   planar_mismatch=sum(x['planar']!=y['planar'] for x,y in zip(left,right)),
                                   upload_either=sum(bool(x['uploads'] or y['uploads']) for x,y in zip(left,right)),
                                   ledger_mismatch=sum((x['active'],x['charged_bytes'])!=(y['active'],y['charged_bytes'])
                                                       for x,y in zip(left,right)))
                        for label,n,idx in [('ref',ref,0),('probe',probe,1)]:
                            for metric in ('gpu_mean_ms','main_f_ms','main_v_ms','mirror_f_ms','encode_ms','uploads','pending'):
                                row[label+'_'+metric] = cache[n][key][metric]
                            for metric in ('gpu_ms','main_f_ms'):
                                row[label+'_quiet_'+metric] = mean(t[idx][metric] for t in quiet) if quiet else None
                        pairs.append(row)
    return pairs,repeats


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--out',default=datetime.now().strftime('scan_%Y%m%d_%H%M%S_%f'),
                    help='new local snapshot name, no slashes')
    ap.add_argument('--tag',action='append',help='exact flight label, may repeat')
    ap.add_argument('--arm',action='append',choices=sorted(ORIGINAL))
    ap.add_argument('--period',choices=['0','1'])
    ap.add_argument('--quality',choices=['1','2'])
    args = ap.parse_args()
    if not re.fullmatch(r'[A-Za-z0-9_][A-Za-z0-9_.-]*', args.out):
        ap.error('choose a new snapshot name inside FX10')
    dest = HERE / args.out
    dest.mkdir()
    manifest = dict(source=str(NORA), script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                    filters=vars(args), accepted=[],excluded=[], warnings=[])
    runs, frames, cache = {}, {}, {}
    groups = defaultdict(lambda:defaultdict(list))
    for path in sorted(NORA.glob('*-stages-*')):
        match = PATTERN.fullmatch(path.name)
        if not match:
            continue
        arm, period, q, tag = match.groups()
        if ((args.period and args.period != period) or (args.quality and args.quality != q)
                or (args.tag and tag not in args.tag) or (args.arm and arm not in args.arm)):
            continue
        if not (path / 'ok').is_file() or arm not in ORIGINAL:
            manifest['excluded'].append([path.name,'incomplete' if arm in ORIGINAL else 'unknown arm'])
            continue
        try:
            info, data = read_run(path,match.groups())
        except (OSError,ValueError,KeyError,TypeError,csv.Error) as err:
            manifest['excluded'].append([path.name,'invalid: '+str(err)])
            continue
        name = path.name
        manifest['accepted'].append(info)
        runs[name], frames[name], cache[name] = info, data, {}
        groups[(period,q,info['lib'],info['pose_sha256'])][arm].append(name)
    rows, strata, raw, rolling = [], [], [], []
    slow = {n:peaks(data) for n,data in frames.items()}
    for name, info in runs.items():
        data = frames[name]
        for f,r in data.items():
            raw.append(dict(path=name, risk=classify(r), **r))
        spans = windows()
        spans.update(slow[name])
        for a in range(601):
            part = span(data,a,a+29)
            row = dict(path=name,first=a,last=a+29,first_id=part[0]['marker'],last_id=part[-1]['marker'],
                       heat=','.join(map(str,sorted({r['heat'] for r in part}))),
                       gpu_total_ms=math.fsum(r['gpu_ms'] for r in part))
            for k in ('gpu_ms','main_f_ms','main_v_ms','main_f_start_ms','mirror_f_ms',
                      'overlap_main_v_mirror_f_ms','encode_ms'):
                xs = [r[k] for r in part if r[k] is not None]
                row[k] = math.fsum(xs)/len(xs) if xs else None
            for k in ('skip','planar','uploads','upload_us','pending','stale','rejected','evicted'):
                row[k] = sum(r[k] for r in part)
            rolling.append(row)
        for (skip,heat),part in groupby(range(630), key=lambda f:(data[f]['skip'],data[f]['heat'])):
            seq = list(part)
            spans[f'route_skip{skip}_heat{heat}_from{seq[0]}'] = (seq[0],seq[-1])
        # Reuse the exact slow window chosen by every other arm in this matched track.
        # Keep the name of the source flight, even when two starts coincide.
        armset = groups[(info['period'],info['quality'],info['lib'],info['pose_sha256'])]
        for ids in armset.values():
            for other in ids:
                if other != name:
                    spans['slow30_at_'+other] = slow[other]['slow30']
        for label,(a,b) in spans.items():
            common = dict(**fixed(info), window=label, first=a, last=b, t_first_s=a/30, t_last_s=b/30)
            part = span(data,a,b)
            stats = summary(part)
            cache[name][label] = stats
            rows.append(dict(**common, **stats))
            if label.startswith(('slow30_at_', 'route_skip')) or len(part) < 2:
                continue
            for level in ['upload','turnover','pending','quiet']:
                subset = [r for r in part if classify(r) == level]
                if subset:
                    strata.append(dict(**common,risk=level,**summary(subset)))
        if any(r['skip'] + r['planar'] != 1 for r in data.values()):
            manifest['warnings'].append([name,'no planar for reasons other than SEA'])
        if len({r['heat'] for r in data.values()}) > 1:
            manifest['warnings'].append([name,'thermal state changed'])
        if any(r['stage_nonpositive'] or r['upload_failed'] or r['stopped'] for r in data.values()):
            manifest['warnings'].append([name,'check stages, uploads and worker'])
        print(name, 'slow30', slow[name]['slow30'], 'official GPU ms',
              fmt(cache[name]['official']['gpu_mean_ms']), 'skip',cache[name]['official']['skip'])
    for key,arms in groups.items():
        for arm in arms:
            if ORIGINAL[arm] and ORIGINAL[arm] not in arms:
                manifest['warnings'].append([arm,key,'no matched '+ORIGINAL[arm]])
    pairs,repeats = comparisons(groups,frames,cache)
    for file,table in [('windows.csv',rows),('strata.csv',strata),('frames.csv',raw),
                       ('aligned.csv',pairs),('repeat_span.csv',repeats),('rolling30.csv',rolling)]:
        write_csv(dest,file,table)
    (dest/'manifest.json').write_text(json.dumps(manifest, indent=2)+'\n')
    print(dest,'excluded',manifest['excluded'],'warnings',manifest['warnings'])
    if not runs or any(err.startswith('invalid:') for _,err in manifest['excluded']):
        raise SystemExit(1)


if __name__ == '__main__':
    main()
