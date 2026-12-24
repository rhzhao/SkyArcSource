"""Offline, read-only re-analysis of frozen phone logs. No device, GPU or build.
Aligns the same legs across short / long / night-only runs by flight time t.
Usage: python3 night_study.py   (writes CSVs in results/nightStudy)
"""
import csv, math, statistics as st
from bisect import bisect_right
from collections import defaultdict, Counter
from pathlib import Path

D = Path('/Volumes/SkyArcStorage/Diagnostics')
S = D/'0.10.15/solar'
E = D/'0.10.17/endurance'
OUT = Path(__file__).resolve().parent/'results'/'nightStudy'
OUT.mkdir(exist_ok=True, parents=True)
RUNS = [  # label, build, kind, path
 ('180-short', 180, 'short8',  S/'phone/city-180-20261217-194835-ae6913/data/flight.csv'),
 ('185-short', 185, 'short8',  S/'phone/city-185-20261217-203308-0bcfd4/data/flight.csv'),
 ('185-long',  185, 'long56',  S/'phone/timing-185-20261217-203544-3111e1/data/flight.csv'),
 ('185-night', 185, 'night14', S/'phone/night-check/timing-185-20261217-204332-bbc726/data/flight.csv'),
 ('188-long1', 188, 'long56',  E/'phone/release/timing-188-20261217-212912-7365a9/data/flight.csv'),
 ('188-long2', 188, 'long56',  E/'phone/validated/timing-188-20261217-213751-33033c/data/flight.csv'),
 ('159.1-short','159.1','short8', S/'legacy/hot/city-183-20261217-202949-1516f5/data/flight.csv'),
 ('159.1-long', '159.1','long56', S/'legacy/phone/timing-183-20261217-202134-deb310/data/flight.csv'),
]
VSYNC = 1000/120

def load(p):
    with p.open() as f: return list(csv.DictReader(f))

def med(v): return st.median(v) if v else math.nan
def pct(v, q):
    v = sorted(v); return v[math.ceil(q*len(v))-1] if v else math.nan

def legs(rows):
    """Split into contiguous legs, keeping warm-up (t<0) rows separately."""
    out = []; cur = None
    for i, r in enumerate(rows):
        if cur is None or r['id'] != cur['id']:
            cur = dict(id=r['id'], warm=[], rows=[], first=i); out.append(cur)
        (cur['rows'] if float(r['t']) >= 0 else cur['warm']).append(r)
    return out

def measure(rows):
    ts = [float(r['present_s']) for r in rows]
    ok = len(ts) > 2 and min(ts) > 0 and all(a < b for a, b in zip(ts, ts[1:]))
    gaps = [1000*(b-a) for a, b in zip(ts, ts[1:])] if ok else []
    ge = [float(r['gpu_end_s']) for r in rows]
    gs = [float(r['gpu_start_s']) for r in rows]
    gend = [1000*(b-a) for a, b in zip(ge, ge[1:])]
    gstart = [1000*(b-a) for a, b in zip(gs, gs[1:])]
    span = [1000*(e-s) for s, e in zip(gs, ge)]
    # latency from GPU completion to the on-glass time of the same row
    lat = [1000*(t-e) for t, e in zip(ts, ge)] if ok else []
    # overlap: how many command buffers are in flight when one starts
    depth = [sum(1 for k in range(max(0, i-6), i) if ge[k] > gs[i]) for i in range(len(rows))]
    f = lambda k: [float(r[k]) for r in rows]
    worst = min((bisect_right(ts, t+1)-i-1 for i, t in enumerate(ts) if t+1 <= ts[-1]), default=math.nan) if ok else math.nan
    return dict(frames=len(rows), seconds=round(ts[-1]-ts[0], 3) if ok else math.nan,
        fps=round(1000/st.mean(gaps), 3) if ok else math.nan,
        gap_p50=round(med(gaps), 3), gap_p95=round(pct(gaps, .95), 3), worst_1s=worst,
        gpu_end_gap_mean=round(st.mean(gend), 3), gpu_end_gap_p50=round(med(gend), 3),
        gpu_start_gap_mean=round(st.mean(gstart), 3),
        gpu_span_p50=round(med(span), 3), gpu_span_p95=round(pct(span, .95), 3),
        inflight_mean=round(st.mean(depth), 3),
        end_to_glass_p50=round(med(lat), 3),
        drawable_p50=round(med(f('drawable_ms')), 3), cpu_p50=round(med(f('cpu_ms')), 3),
        encode_p50=round(med(f('encode_ms')), 3), hud_p50=round(med(f('hud_ms')), 3),
        stream_pct=round(100*st.mean(int(r['streaming']) for r in rows), 2),
        stream_runs=sum(1 for a, b in zip(rows, rows[1:]) if a['streaming'] == '0' and b['streaming'] == '1') + int(rows[0]['streaming']),
        thermal='/'.join(sorted({r['thermal'] for r in rows})),
        alloc_mib=round(max(float(r['allocated_bytes']) for r in rows)/1048576, 2),
        skips=sum(int(r['skips']) for r in rows),
        vsync_hist=' '.join(f'{k}:{v}' for k, v in sorted(Counter(round(g/VSYNC) for g in gaps).items())))

def write(name, rows):
    if not rows: return
    keys = list(dict.fromkeys(k for r in rows for k in r))
    with (OUT/name).open('w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=keys); w.writeheader(); w.writerows(rows)

def main():
    per_leg, bins, pose, steady = [], [], [], []
    data = {}
    for label, build, kind, path in RUNS:
        rows = load(path); L = legs(rows); data[label] = L
        t0 = float(rows[0]['gpu_start_s'])
        for n, leg in enumerate(L):
            r = leg['rows']; m = measure(r)
            prev_end = float(L[n-1]['rows'][-1]['gpu_end_s']) if n else math.nan
            per_leg.append(dict(run=label, build=build, kind=kind, id=leg['id'], period=r[0]['period'], scene=r[0]['scene'],
                order=n+1, since_run_start_s=round(float(r[0]['gpu_start_s'])-t0, 2),
                switch_gap_s=round(float(r[0]['gpu_start_s'])-prev_end, 3) if n else '',
                warm_frames=len(leg['warm']), warm_stream=sum(int(q['streaming']) for q in leg['warm']),
                t_first=r[0]['t'], t_last=r[-1]['t'], **m))
            # 1 s bins on flight time so the same route segment is compared
            b = defaultdict(list)
            for q in r: b[int(float(q['t']))].append(q)
            for k, q in sorted(b.items()):
                if len(q) < 4: continue
                mm = measure(q)
                bins.append(dict(run=label, id=leg['id'], t_bin=k, frames=len(q), fps=mm['fps'],
                    gpu_end_gap_mean=mm['gpu_end_gap_mean'], gpu_span_p50=mm['gpu_span_p50'],
                    drawable_p50=mm['drawable_p50'], cpu_p50=mm['cpu_p50'], stream_pct=mm['stream_pct'],
                    inflight=mm['inflight_mean'], thermal=mm['thermal']))
            # frames with no streaming flag on self and both neighbours
            calm = [(a, c) for a, b_, c in zip(r, r[1:], r[2:]) if a['streaming'] == b_['streaming'] == c['streaming'] == '0']
            busy = [(a, c) for a, b_, c in zip(r, r[1:], r[2:]) if b_['streaming'] == '1']
            def rate(pairs):
                v = [500*(float(c['present_s'])-float(a['present_s'])) for a, c in pairs if float(a['present_s']) > 0]
                return (round(1000/st.mean(v), 3), len(v)) if v else (math.nan, 0)
            cf, cn = rate(calm); bf, bn = rate(busy)
            steady.append(dict(run=label, id=leg['id'], calm_fps=cf, calm_n=cn, stream_fps=bf, stream_n=bn))
    write('legs.csv', per_leg); write('bins.csv', bins); write('steady.csv', steady)
    # pose identity at matched t: interpolate reference path
    ref = {leg['id']: leg['rows'] for leg in data['185-long']}
    for label in data:
        for leg in data[label]:
            if leg['id'] not in ref: continue
            a = ref[leg['id']]; ta = [float(q['t']) for q in a]; worst = 0.0; n = 0
            for q in leg['rows']:
                t = float(q['t']); i = bisect_right(ta, t)
                if i == 0 or i >= len(ta): continue
                u = (t-ta[i-1])/(ta[i]-ta[i-1])
                d = max(abs(float(a[i-1][k])+u*(float(a[i][k])-float(a[i-1][k]))-float(q[k])) for k in ('x', 'y', 'z'))
                worst = max(worst, d); n += 1
            pose.append(dict(run=label, id=leg['id'], checked=n, max_xyz_dev_m=round(worst, 3)))
    write('pose.csv', pose)

if __name__ == '__main__':
    main()
