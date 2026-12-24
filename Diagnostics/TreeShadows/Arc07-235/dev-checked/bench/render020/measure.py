"""Offline A20 Pro lab analysis. Run from SkyArcEngine with Python 3.9+.

python3 -B bench/render020/measure.py -o "$X/timing01" "$X"/phone/{phase,flight}[1-4]
Supply a fresh output directory. One input per run.json directory. Keep the same
batch prefix for repetitions, e.g. phase1 / phase2, or specify --family NAME.
Use A78 and 87A --reverse in the recorder. A is ALWAYS the baseline, even in
7AA7. AAAA is a noise control. Positive gain means faster. Stage timings overlap
and are never added. gpu_ms is elapsed command buffer time. P95 and worst
are the 95th percentile of present intervals in ms and the fewest new frames
in a complete second beginning at a present timestamp.

slots.csv retains raw counts and warmup counts. In pairs.csv, valid checks
complete slots, a common heat level (0/1/2), and <10% repeat drift on each
side (GPU duration, main and mirror fragments for stages). usable also limits the difference in
streaming share to 10 percentage points. delta is X-A. summary.csv reports
medians of usable pairs by family, mode, window (samples or seconds), shot,
heat and arm. metric-only needs >=3 controls and >=3 candidate pairs in both
orders combined, all gains positive, median above max absolute AA gain, and
no P95/worst regression beyond AA noise. It is not release approval.
"""
import argparse
import csv
import hashlib
import io
import json
import math
import re
import statistics as st
from bisect import bisect_right
from collections import defaultdict
from itertools import groupby
from pathlib import Path

# Build 190 graphics/src/apple/route.rs. One-based IDs, 14 legs per period.
LEGS = '掠海进场 南部半岛 城区拉升 湖畔滚转 北城回航 低密度住宅 高楼商业区 林地低飞 高海拔山脊 高山湖面 千米海岛远景 海城全景 高楼与住宅远景 跨音速加速'.split()
PHOTO_T = (5, 7, 3.5, 2, 4.5, 2, 3.6, 2.2, 2.5, 2, 2.4, 2.3, 2.5, 7.85)
FIXED = dict(quality='1', rt='1', fx='1', w='1536', h='1081', out_w='2853', out_h='2007',
             low_power='0', interrupted='0', mist_test='0', full_mirror='0', status='4')
POSE = 't x y z speed mach bank yaw pitch'.split()
PASSES = {'Survey and flight': 'main', 'Planar reflection': 'mirror', 'Composite': 'compose',
          'Edge AA and grade': 'edge', 'Cloud volume': 'cloud', 'Articulated aircraft sunlight': 'solar',
          'Condensation': 'condensation', 'Foliage sunlight': 'foliage', 'District depth': 'district'}
STAGE_KEYS = [f'{name}_{axis}_ms' for name in PASSES.values() for axis in 'vf']
DISPLAY_KEYS = ['fps', 'interval_ms', 'p95', 'p99', 'gt50', 'gt100', 'worst', 'stream_pct']
COMMON = ['gpu_ms', 'gpu_p95_ms', 'cpu_ms', 'encode_ms', 'drawable_ms', 'allocated_mib']


def require(ok, message):
    if not ok:
        raise ValueError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read_csv(raw):
    return list(csv.DictReader(io.StringIO(raw.decode('utf-8'))))


def write(out, tables):
    # Exclusive creation also prevents stale output surviving a shorter rerun.
    out.mkdir(parents=True, exist_ok=False)
    for name, rows in tables.items():
        if not rows:
            continue
        fields = list(dict.fromkeys(k for r in rows for k in r))
        with (out / (name + '.csv')).open('x', newline='', encoding='utf-8') as f:
            w = csv.DictWriter(f, fieldnames=fields)
            w.writeheader()
            w.writerows(rows)


def arguments(doc, photos=False):
    p = argparse.ArgumentParser(description=doc, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('-o', '--out', required=True, type=Path, help='new directory for the CSV reports')
    p.add_argument('runs', type=Path, nargs='+', help='batch directories containing run.json')
    if not photos:
        p.add_argument('--family', help='same experiment series for all supplied runs')
    args = p.parse_args()
    if args.out.exists() or any(r.resolve() in args.out.resolve().parents for r in args.runs):
        p.error('choose a new output directory outside the raw runs')
    return args


def batches(args, photos=False):
    seen, poses = set(), {}
    build = None
    for path in args.runs:
        try:
            run, info, blocks = load(path, photos, poses)
            build = build or run['build']
            require(build == run['build'], 'different builds require separate reports')
            for key in ('run', 'raw_sha256', 'batch'):
                require((key, info[key]) not in seen, f'duplicate {key} {info[key]}')
                seen.add((key, info[key]))
            yield path, run, info, blocks
        except (KeyError, ValueError, OSError, TypeError) as e:
            raise ValueError(f'{path}: {e}') from e


def load(path, photos, poses):
    raw = (path / 'run.json').read_bytes()
    run = json.loads(raw)
    mode, arms, ids = run['mode'], run['arms'], run['ids']
    seconds, samples, series = run['seconds'], run['samples'], run['series']
    require(mode in (('photos',) if photos else ('stages', 'timing', 'flight')), f'wrong mode {mode}')
    require(ids and all(s in {f'{i:02}' for i in range(1, 57)} for s in ids), 'bad shot IDs')
    require(re.fullmatch('[A-Z0-9]{1,24}', arms) and type(run['reverse']) is bool and
            not run.get('burst') and 1.8 <= seconds <= 10 and 6 <= samples <= 60, 'bad capture settings')
    if photos:
        require(arms.startswith('AA') and len(set(ids)) == len(ids) and 1 <= series <= 61,
                'photos need unique IDs and a leading AA (warmup, reference)')
        plan = [(i, x, x, slot, k) for i in ids for slot, x in enumerate(arms) for k in range(series)]
    else:
        require(series == 1 and len(set(arms)) == len(arms), 'bad timing arms/series')
        plan = [(i, x, v, slot, 0) for i in ids for x in arms
                for slot, v in enumerate(x+'AA'+x if run['reverse'] else 'A'+x+x+'A')]
    frames = (path / 'data/flight.csv').read_bytes()
    rows = read_csv(frames)
    log_bytes = (path / 'launch.log').read_bytes()
    log = log_bytes.decode(errors='replace').splitlines()
    label = 'timing' if mode == 'flight' else mode
    require(f"Duo start mode={label} run={run['run']} legs={len(plan)}" in log and
            f'Duo done rows={len(rows)} interrupted=false' in log, 'run/plan/row count differs from launch.log')
    require(any('Apple A20 Pro GPU' in s for s in log) and
            'SkyArc A1 Metal hardware RT • 4947196 triangles' in log and
            not any('RT OFF' in s for s in log), 'unexpected GPU or RT scene')
    blocks = []
    last = 0.
    for j, (step, group) in enumerate(groupby(rows, key=lambda r: int(r['step']))):
        require(j == step and j < len(plan), f'unexpected step {step}, expected {j}')
        i, arm, v, slot, k = plan[j]
        period, leg = divmod(int(i)-1, 14)
        block = list(group)
        blocks.append(block)
        if mode == 'stages':
            require(len(block) == samples, f'step {step} expected {samples} frames, found {len(block)}')
        elif photos:
            require(len(block) == 1, f'repeated photo step {step}')
        previous = -1.
        for index, r in enumerate(block):
            tag = f'step {step} row {index}'
            expected = dict(FIXED, id=i, scene=LEGS[leg], period=str(period), variant=v, block=arm,
                            slot=str(slot), pose=str(k), rep=str(index if mode == 'stages' else 0))
            for key, val in expected.items():
                require(r[key] == val, f'{tag} {key}={r[key]}, expected {val}')
            require(r['streaming'] == '0' or (mode == 'flight' and r['streaming'] == '1'), tag+' streaming')
            require(0 < float(r['gpu_start_s']) < float(r['gpu_end_s']) < math.inf, tag+' GPU stamps')
            require(all(math.isfinite(float(r[q])) for q in POSE), tag+' non-finite pose')
            require(int(r['allocated_bytes']) >= 0 and int(r['skips']) >= 0, tag+' resource counts')
            segment = float(r['segment_s'])
            t = PHOTO_T[leg] + (segment-seconds/2 if mode == 'flight' else k/45)
            require(abs(float(r['t'])-t) < .0001, tag+' replay time')
            if mode != 'flight' or index == 0:
                key = (i, mode, k, seconds if mode == 'flight' else 0)
                pose = tuple(r[q] for q in POSE)
                require(poses.setdefault(key, pose) == pose, tag+' mismatched pose')
            if mode not in ('flight', 'timing'):
                continue
            require(previous < segment <= seconds and (index or segment == 0), tag+' segment clock')
            previous = segment
            stamp = float(r['present_s'])
            if last == stamp == 0 and j == 0 and segment < warmup(mode):
                continue
            require(last < stamp < math.inf, tag+' present clock')
            last = stamp
    require(len(blocks) == len(plan), f'{len(blocks)} of {len(plan)} planned steps')
    info = dict(batch=path.name, mode=mode, build=run['build'], run=run['run'], arms=arms,
                reverse=int(run['reverse']), ids=','.join(ids), samples=samples, seconds=seconds,
                series=series, frames=len(rows), heat=heat(rows), peak_mib=max(int(r['allocated_bytes']) for r in rows)/2**20,
                skips=sum(int(r['skips']) for r in rows), max_encode_ms=max(float(r['encode_ms']) for r in rows),
                raw_sha256=sha(frames), launch_sha256=sha(log_bytes), run_sha256=sha(raw), source=str(path.resolve()))
    return run, info, blocks


def heat(rows):
    return '/'.join(sorted({r['thermal'] for r in rows}))


def warmup(mode):
    return 1.0 if mode == 'flight' else .45


def counters(path, info, steps):
    # stages.csv id is the global step number. It is NOT the shot ID.
    raw = (path / 'data/stages.csv').read_bytes()
    info['stages_sha256'] = sha(raw)
    result = defaultdict(dict)
    for r in read_csv(raw):
        i, k, stage = int(r['id']), int(r['repeat']), PASSES[r['stage']]
        data = result[i, stage]
        require(0 <= i < steps and 1 <= k < info['samples'] and k not in data,
                f'{path} bad/duplicate stage counter {(i, k, stage)}')
        data[k] = tuple(float(r[key]) for key in ('v_ms', 'f_ms'))
        require(all(math.isfinite(x) and x >= 0 for x in data[k]), f'{path} invalid counter {(i,k,stage)}')
    return result


def p95(values):
    return sorted(values)[math.ceil(.95*len(values))-1]


def slot(block, info, data):
    r = block[0]
    mode, step = info['mode'], int(r['step'])
    stage = mode == 'stages'
    rows = block[3:] if stage else [q for q in block if float(q['segment_s']) >= warmup(mode)]
    result = dict(batch=info['batch'], mode=mode, step=step, id=r['id'], period=r['period'], scene=r['scene'],
                  arm=r['block'], slot=r['slot'], variant=r['variant'], heat=heat(block), frames=len(block),
                  warm=len(block)-len(rows), kept=len(rows), skips=sum(int(q['skips']) for q in block),
                  stream_frames=sum(int(q['streaming']) for q in rows), reason='')
    if not rows:
        result['reason'] = 'no_kept_frames'
        return result
    gpu = [(float(q['gpu_end_s'])-float(q['gpu_start_s']))*1000 for q in rows]
    result.update(gpu_ms=st.median(gpu), gpu_p95_ms=p95(gpu),
                  allocated_mib=max(int(q['allocated_bytes']) for q in rows)/2**20)
    for key in ('cpu_ms', 'encode_ms', 'drawable_ms'):
        values = [float(q[key]) for q in rows]
        require(all(math.isfinite(x) and x >= 0 for x in values), f"{info['batch']} step {step} {key}")
        result[key] = st.median(values)
    if stage:
        required = {'main', 'compose', 'cloud', 'edge', 'mirror'}
        # Period 2 changes from old sunset to twilight in 020.
        if int(r['period']) < 2 or (info['build'] <= 190 and r['period'] == '2'):
            required.add('solar')
        for name in PASSES.values():
            samples = data[step, name]
            result[name+'_n'] = len(samples)
            # Verified no planar pass at the frozen mountain/lake/distant island poses;
            # builds 189 and 191 also had a deliberate no-mirror diagnostic M.
            absent = (int(r['id'])-1) % 14 in (8, 9, 10) or (info['build'] in (189, 191) and r['variant'] == 'M')
            if name == 'mirror' and not samples and absent:
                result.update(mirror_v_ms=0., mirror_f_ms=0.)
            elif len(samples) == info['samples']-1:
                for axis, index in [('v', 0), ('f', 1)]:
                    result[f'{name}_{axis}_ms'] = st.median(x[index] for k, x in samples.items() if k >= 3)
            elif name in required:
                result['reason'] += f' missing_{name}'
        return result
    ts = [float(q['present_s']) for q in rows]
    result.update(stream_pct=100*result['stream_frames']/len(rows), first_s=float(rows[0]['segment_s']),
                  last_s=float(rows[-1]['segment_s']), span_s=ts[-1]-ts[0])
    if result['span_s'] < 1:
        result['reason'] = 'no_complete_second'
        return result
    gaps = [1000*(b-a) for a,b in zip(ts, ts[1:])]
    result.update(fps=1000/st.mean(gaps), interval_ms=st.mean(gaps), p95=p95(gaps),
                  p99=sorted(gaps)[math.ceil(.99*len(gaps))-1], gt50=sum(g>50 for g in gaps),
                  gt100=sum(g>100 for g in gaps),
                  worst=min(bisect_right(ts,t+1)-i-1 for i,t in enumerate(ts) if t+1 <= ts[-1]))
    return result


def metrics(mode):
    return COMMON + (STAGE_KEYS if mode == 'stages' else DISPLAY_KEYS)


def pair(quad, info, family):
    r = quad[0]
    stage = info['mode'] == 'stages'
    primary = 'gpu_ms' if stage else 'interval_ms'
    outer, inner = (quad[0], quad[3]), (quad[1], quad[2])
    a, x = (inner, outer) if info['reverse'] else (outer, inner)
    p = dict(batch=info['batch'], series=family, mode=info['mode'], first_step=r['step'], id=r['id'],
             period=r['period'], scene=r['scene'], arm=r['arm'], order=''.join(q['variant'] for q in quad),
             reverse=info['reverse'], heat='/'.join(sorted({v for q in quad for v in q['heat'].split('/')})),
             window=info['samples'] if stage else info['seconds'], metric=primary)
    reasons = [q['slot']+':'+q['reason'].strip() for q in quad if q['reason']]
    if p['heat'] not in ('0', '1', '2'):
        reasons.append('heat')
    for side, group in [('A', a), ('X', x)]:
        p[side+'_kept'] = sum(q['kept'] for q in group)
        if all('allocated_mib' in q for q in group):
            p[side+'_peak_mib'] = max(q['allocated_mib'] for q in group)
        for key in ([primary, 'main_f_ms', 'mirror_f_ms'] if stage else [primary, 'fps']):
            v, w = [q.get(key) for q in group]
            mirror = key == 'mirror_f_ms'
            label = side + {'mirror_f_ms':'_mirror_drift', 'main_f_ms':'_main_drift', 'fps':'_fps_drift'}.get(key, '_drift')
            drift = None
            if v and w is not None:
                drift = 100*abs(w-v)/v
            elif mirror and v == w == 0:
                drift = 0.
            p[label] = drift
            if drift is None or drift >= 10:
                reasons.append(label)
    p['outer_drift'], p['inner_drift'] = p['A_drift'], p['X_drift']
    if info['reverse']:
        p['outer_drift'], p['inner_drift'] = p['inner_drift'], p['outer_drift']
    for key in metrics(p['mode']):
        if not all(key in q for q in quad):
            continue
        base, test = (st.mean(q[key] for q in group) for group in (a, x))
        p['A_'+key], p['X_'+key], p['delta_'+key] = base, test, test-base
        if key != 'stream_pct':
            p['gain_'+key] = (test-base) if key in ('fps', 'worst') else (base-test)
    if p.get('A_'+primary):
        p['gain_pct'] = 100*p['gain_'+primary]/p['A_'+primary]
    p['valid'] = int(not reasons)
    if abs(p.get('delta_stream_pct', 0)) > 10:
        reasons.append('stream_delta>10pp')
    p['usable'] = int(not reasons)
    p['reason'] = ' '.join(reasons)
    return p


def summarize(pairs):
    # Group by observed thermal level including warmup. Do not combine
    # measurements with different durations, even under an explicit --family.
    grouped = defaultdict(list)
    for r in pairs:
        grouped[r['series'], r['mode'], r['window'], r['id'], r['heat'], r['arm']].append(r)
    for (*group, arm), all_rows in sorted(grouped.items()):
        series, mode, window, i, heat_level = group
        rows = [r for r in all_rows if r['usable']]
        controls = [r for r in grouped.get((*group, 'A'), ()) if r['usable']]
        primary = all_rows[0]['metric']
        key = 'gain_'+primary
        gains = [r[key] for r in rows]
        noise = max((abs(r[key]) for r in controls), default=None)
        orders = {r['order'] for r in rows}
        status = []
        if min(len(rows), len(controls)) < 3:
            status.append('count')
        if len({r['reverse'] for r in rows}) < 2 or len({r['reverse'] for r in controls}) < 2:
            status.append('order')
        if any(g <= 0 for g in gains):
            status.append('sign')
        if noise is None or not gains or st.median(gains) <= noise:
            status.append('noise')
        if rows and controls:
            for k in (['gain_mirror_f_ms'] if mode=='stages' else ['gain_p95', 'gain_worst']):
                if st.median(r[k] for r in rows) < -max(abs(r[k]) for r in controls):
                    status.append(k)
        summary = dict(series=series, mode=mode, window=window, id=i, period=all_rows[0]['period'],
                       heat=heat_level, arm=arm, metric=primary, n=len(rows), total=len(all_rows), aa=len(controls),
                       orders='/'.join(sorted(orders)), aa_max=noise,
                       screen='AA' if arm == 'A' else (' '.join(status) or 'metric-only'),
                       low=min(gains, default=None), high=max(gains, default=None))
        for order, reverse in [('ABBA', 0), ('BAAB', 1)]:
            vals = [r[key] for r in rows if r['reverse'] == reverse]
            summary[order+'_n'] = len(vals)
            summary[order+'_gain'] = st.median(vals) if vals else None
        for k in ['gain_pct'] + [prefix+m for m in metrics(mode) for prefix in ('A_', 'X_', 'gain_')]:
            if rows and all(k in r for r in rows):
                summary[k] = st.median(r[k] for r in rows)
        for prefix in ('A_', 'X_', 'gain_'):
            summary[prefix+'primary'] = summary.get(prefix+primary)
        for m in metrics(mode):
            if controls and all('gain_'+m in r for r in controls):
                summary['aa_max_'+m] = max(abs(r['gain_'+m]) for r in controls)
        yield summary


def main():
    args = arguments(__doc__)
    runs, slots, pairs = [], [], []
    for path, run, info, blocks in batches(args):
        family = args.family or path.name.rstrip('0123456789') or path.name
        # A separate run loading no other variants does not reproduce PSO
        # memory, ordering or warmup history. Report that noise separately.
        if run['arms']=='A':
            family += '-only-A'
        data = counters(path, info, len(blocks)) if run['mode'] == 'stages' else None
        samples = [slot(b, info, data) for b in blocks]
        batch = [pair(samples[j:j+4], info, family) for j in range(0, len(samples), 4)]
        info.update(family=family, slots=len(blocks), pairs=len(batch), usable=sum(p['usable'] for p in batch))
        runs.append(info)
        pairs.extend(batch)
        slots.extend(samples)
        print(path.name, info['frames'], 'frames,', info['usable'], '/', len(batch), 'usable pairs')
    summary = list(summarize(pairs))
    write(args.out, dict(runs=runs, slots=slots, pairs=pairs, summary=summary))
    fields = 'series mode window id heat arm metric n total aa aa_max A_primary X_primary gain_primary gain_pct gain_p95 gain_worst screen'.split()
    print(*fields)
    for r in summary:
        if r['arm'] != 'A':
            values = (r.get(k) for k in fields)
            print(*(round(v, 4) if isinstance(v, float) else '-' if v is None else v for v in values))


if __name__ == '__main__':
    main()
