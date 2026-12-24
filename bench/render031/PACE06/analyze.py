"""PACE06 analysis of one pacing run (stdlib only, light CPU).

  python3 -I analyze.py RUN/pace [--out DIR]

Reads flight.csv, pace.csv, events.csv, pace.json (+ nora.csv) written by the
patched app and writes summary.json and summary.md into --out (default: the
parent of the pace directory). Refuses to overwrite. Real display timing is
CAMetalDrawable presentedTime; the input figure without NSEvent rows is a proxy.
"""
from pathlib import Path
import argparse, csv, json, math, sys

ORIGINAL_MS = 1000 / 60
# Contract analysis windows on the Nora clock (seconds). Analysis only.
NORA_WINDOWS = [('港铁', 6.18, 7.18), ('绿穹顶', 8.60, 9.60), ('湖心', 14.3, 15.3),
                ('东岸', 16.3, 17.3), ('越顶', 17.8, 18.8)]


def pct(xs, q):
    if not xs:
        return None
    s = sorted(xs)
    k = (len(s) - 1) * q
    lo, hi = math.floor(k), math.ceil(k)
    return s[lo] + (s[hi] - s[lo]) * (k - lo)


def dist(xs):
    if not xs:
        return dict(n=0)
    return dict(n=len(xs), mean=sum(xs) / len(xs), p50=pct(xs, .5), p95=pct(xs, .95), p99=pct(xs, .99), max=max(xs))


def r(x, d=3):
    if isinstance(x, float):
        return round(x, d)
    if isinstance(x, dict):
        return {k: r(v, d) for k, v in x.items()}
    if isinstance(x, list):
        return [r(v, d) for v in x]
    return x


def load(d):
    flight = list(csv.DictReader((d / 'flight.csv').open(encoding='utf-8')))
    pace = list(csv.DictReader((d / 'pace.csv').open(encoding='utf-8')))
    events = list(csv.DictReader((d / 'events.csv').open(encoding='utf-8')))
    meta = json.loads((d / 'pace.json').read_text()) if (d / 'pace.json').is_file() else {}
    problems = []
    if len(flight) != len(pace):
        problems.append(f'flight.csv {len(flight)} rows vs pace.csv {len(pace)}')
    for i, p in enumerate(pace):
        if int(p['serial']) != i + 1:
            problems.append(f'pace serial gap at row {i + 1}')
            break
    rows = []
    for f, p in zip(flight, pace):
        row = dict(f)
        row.update(p)
        for k in ('present_s', 'frame_media_s', 'gpu_start_s', 'gpu_end_s', 't', 'run_s', 'target_ms', 'drawable_ms', 'encode_ms', 'cpu_ms'):
            row[k] = float(row[k]) if row.get(k) not in (None, '') else None
        for k in ('allocated_bytes', 'footprint_bytes', 'thermal', 'lap', 'capped', 'city', 'id', 'quality', 'rt', 'fx'):
            row[k] = int(row[k]) if row.get(k) not in (None, '') else None
        rows.append(row)
    if not meta:
        problems.append('pace.json missing (run not closed cleanly)')
    return rows, events, meta, problems


BREAKS = set()  # serials that start a new run after a window pause (filled in main)


def runs(rows):
    """Split a row subset into serial-contiguous runs, also cut at pause/resume."""
    out, cur, prev = [], [], None
    for row in rows:
        s = int(row['serial'])
        if cur and (s != prev + 1 or s in BREAKS):
            out.append(cur)
            cur = []
        cur.append(row)
        prev = s
    if cur:
        out.append(cur)
    return out


def intervals(rows):
    """(row, interval_ms) between consecutive shown frames inside each run."""
    out = []
    for run in runs(rows):
        prev = None
        for row in run:
            p = row['present_s']
            if p is None or p <= 0:
                continue
            if prev is not None:
                out.append((row, (p - prev) * 1e3))
            prev = p
    return out


def slowest_second(times):
    """Fewest presents in any full 1 s window starting at a present."""
    if len(times) < 2 or times[-1] - times[0] < 1.0:
        return None
    best, j = None, 0
    for i, t in enumerate(times):
        if t + 1.0 > times[-1]:
            break
        while j < len(times) and times[j] < t + 1.0:
            j += 1
        n = j - i
        best = n if best is None else min(best, n)
    return best


def segment(rows):
    iv = [ms for _, ms in intervals(rows)]
    shown = [row for row in rows if row['present_s'] and row['present_s'] > 0]
    slow = [slowest_second([row['present_s'] for row in run if row['present_s'] and row['present_s'] > 0])
            for run in runs(rows)]
    slow = [x for x in slow if x is not None]
    gpu = [(row['gpu_end_s'] - row['gpu_start_s']) * 1e3 for row in rows
           if row['gpu_end_s'] and row['gpu_start_s'] and row['gpu_end_s'] > row['gpu_start_s'] > 0]
    proxy = [float(row['input_proxy_ms']) for row in rows if row.get('input_proxy_ms')]
    return dict(frames=len(rows), shown=len(shown),
                not_shown=sum(1 for row in rows if row['present_s'] == 0),
                no_callback=sum(1 for row in rows if row['present_s'] is not None and row['present_s'] < 0),
                fps=len(iv) / (sum(iv) / 1e3) if iv else None,
                interval_ms=dist(iv), slowest_full_second_frames=min(slow) if slow else None,
                gpu_ms=dist(gpu), input_proxy_ms=dist(proxy))


def startup(rows):
    """First 200 ms, 200-500 ms and steady part after each cut (lap, leg)."""
    out = {}
    legs = []
    for run in runs(rows):
        for row in run:
            if not legs or legs[-1][0] is not run or (legs[-1][1][-1]['lap'], legs[-1][1][-1]['id']) != (row['lap'], row['id']):
                legs.append((run, []))
            legs[-1][1].append(row)
    agg = {'0-200ms': [], '200-500ms': [], 'steady': []}
    for _, seg in legs:
        shown = [(row, row['present_s']) for row in seg if row['present_s'] and row['present_s'] > 0]
        if not shown:
            continue
        t0 = shown[0][1]
        prev = None
        for row, p in shown:
            if prev is not None:
                dt = p - t0
                name = '0-200ms' if dt < 0.2 else '200-500ms' if dt < 0.5 else 'steady'
                agg[name].append((p - prev) * 1e3)
            prev = p
    for name, xs in agg.items():
        out[name] = dist(xs)
    return out


def releases(rows, events, cap):
    if not cap:
        return []
    by_serial = {int(row['serial']): row for row in rows}
    shown = [(int(row['serial']), row['present_s']) for row in rows if row['present_s'] and row['present_s'] > 0]
    out = []
    for e in events:
        if e['event'] != 'city_enter' or 'was=Some(false)' not in e['detail']:
            continue
        s, m = int(e['serial']), float(e['media_s'])
        after = [(k, p) for k, p in shown if k >= s]
        if not after:
            continue
        first = after[0]
        under_cap = next(((k, p) for (k0, p0), (k, p) in zip(after, after[1:]) if (p - p0) * 1e3 < 0.95 * 1000 / cap), None)
        at_original = next(((k, p) for (k0, p0), (k, p) in zip(after, after[1:]) if (p - p0) * 1e3 <= 1.25 * ORIGINAL_MS), None)
        before = [ms for row, ms in intervals([by_serial[k] for k in range(max(1, s - 30), s) if k in by_serial])]
        out.append(dict(serial=s, leg=by_serial.get(s, {}).get('id'), lap=by_serial.get(s, {}).get('lap'),
                        first_present_ms=(first[1] - m) * 1e3,
                        first_interval_under_cap_ms=(under_cap[1] - m) * 1e3 if under_cap else None,
                        first_interval_at_original_ms=(at_original[1] - m) * 1e3 if at_original else None,
                        light_interval_before_ms=dist(before)))
    return out


def memory(rows, meta):
    pts = [(row['run_s'], row['footprint_bytes']) for row in rows if row['footprint_bytes']]
    alloc = [row['allocated_bytes'] for row in rows if row['allocated_bytes'] is not None]
    slope = None
    if len(pts) > 10 and pts[-1][0] - pts[0][0] > 30:
        n = len(pts)
        mx = sum(x for x, _ in pts) / n
        my = sum(y for _, y in pts) / n
        den = sum((x - mx) ** 2 for x, _ in pts)
        slope = sum((x - mx) * (y - my) for x, y in pts) / den * 60 / 2**20 if den else None
    first = [y for x, y in pts if x - pts[0][0] < 60] if pts else []
    last = [y for x, y in pts if pts[-1][0] - x < 60] if pts else []
    m = meta.get('memory', {})
    return dict(footprint_max_mb=max((y for _, y in pts), default=0) / 2**20,
                footprint_ledger_peak_mb=(m.get('footprint_ledger_peak_bytes') or 0) / 2**20,
                footprint_first_minute_mean_mb=sum(first) / len(first) / 2**20 if first else None,
                footprint_last_minute_mean_mb=sum(last) / len(last) / 2**20 if last else None,
                footprint_slope_mb_per_min=slope,
                metal_allocated_max_mb=max(alloc, default=0) / 2**20)


def thermal(rows):
    secs, prev = {}, None
    for row in rows:
        if prev is not None and row['run_s'] is not None and prev['run_s'] is not None:
            dt = max(0., row['run_s'] - prev['run_s'])
            secs[str(prev['thermal'])] = secs.get(str(prev['thermal']), 0.) + dt
        prev = row
    return dict(seconds_by_state=secs, max=max((row['thermal'] for row in rows if row['thermal'] is not None), default=None))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('pace_dir')
    ap.add_argument('--out')
    a = ap.parse_args()
    d = Path(a.pace_dir).resolve()
    out = Path(a.out).resolve() if a.out else d.parent
    if (out / 'summary.json').exists() or (out / 'summary.md').exists():
        raise SystemExit(f'PACE06: summary exists in {out}; refusing to overwrite')
    rows, events, meta, problems = load(d)
    BREAKS.update(int(e['serial']) for e in events if e['event'] == 'resume')
    if not rows:
        raise SystemExit('PACE06: no rows')
    cap = meta.get('cap_fps', rows[0].get('cap_fps') and int(rows[0]['cap_fps']))
    city = [row for row in rows if row['city'] == 1]
    light = [row for row in rows if row['city'] == 0]
    combos = {}
    for row in rows:
        k = f"q{row['quality']} rt{row['rt']} fx{row['fx']} in {row['w']}x{row['h']} out {row['out_w']}x{row['out_h']}"
        combos[k] = combos.get(k, 0) + 1
    want = meta.get('window_requested')
    if want and want.get('unit') == 'px':
        exp = f"{round(want['w'])}x{round(want['h'])}"
        if not any(k.endswith('out ' + exp) for k in combos):
            problems.append(f'drawable never matched the requested {exp} px (window clamped?)')
    nora = {}
    if rows[0].get('scene', '').startswith('Nora'):
        for name, lo, hi in NORA_WINDOWS:
            seg = [row for row in rows if row['t'] is not None and lo <= row['t'] < hi]
            nora[name] = segment(seg)
    gaps = [e for e in events if e['event'] in ('pause', 'resume', 'occluded', 'focus')]
    inputs = [float(row['input_event_ms']) for row in rows if row.get('input_kind') == 'nsevent' and row.get('input_event_ms')]
    summary = dict(
        task='PACE06', source=str(d), mode=meta.get('mode'), cap_fps=cap, long_run=meta.get('long_run'),
        rulers='none (long run is not bound to the GPU rulers)', reason=meta.get('reason'),
        interrupted=meta.get('interrupted'), laps=meta.get('laps_completed'), run_s=meta.get('run_s'),
        gap_s=meta.get('gap_s'), problems=problems, drawable=combos,
        overall=segment(rows), city=segment(city), light=segment(light),
        capped=segment([row for row in rows if row['capped'] == 1]),
        startup_windows=startup(rows), nora_windows=nora,
        city_release=releases(rows, events, cap),
        input=dict(proxy_ms=segment(rows)['input_proxy_ms'],
                   proxy_note='frame begin to presentedTime (proxy, excludes OS queue)',
                   nsevent_ms=dist(inputs), nsevent_note='real event timestamp to next presented frame; trial ignores the input'),
        memory=memory(rows, meta), thermal=thermal(rows), startup=meta.get('startup'),
        lifecycle_events=[{k: e[k] for k in ('media_s', 'run_s', 'event', 'detail')} for e in gaps][:200])
    summary = r(summary)
    out.mkdir(parents=True, exist_ok=True)
    with open(out / 'summary.json', 'x', encoding='utf-8') as f:
        json.dump(summary, f, indent=2, ensure_ascii=False)
    o, c, l = summary['overall'], summary['city'], summary['light']
    def line(name, s):
        iv = s.get('interval_ms', {})
        return (f"| {name} | {s['shown']} | {s['fps']} | {iv.get('p50')} | {iv.get('p95')} | {iv.get('p99')} | "
                f"{iv.get('max')} | {s['slowest_full_second_frames']} | {s['gpu_ms'].get('p95')} |")
    md = [f"# PACE06 · {summary['mode']} · cap {cap}", '',
          f"reason={summary['reason']} interrupted={summary['interrupted']} laps={summary['laps']} "
          f"run_s={summary['run_s']} gap_s={summary['gap_s']} long_run={summary['long_run']}", '',
          '| segment | shown | FPS | P50 ms | P95 ms | P99 ms | max ms | slowest 1 s | GPU P95 ms |',
          '|---|---:|---:|---:|---:|---:|---:|---:|---:|',
          line('overall', o), line('city', c), line('light', l), line('capped', summary['capped'])]
    for name, s in summary['nora_windows'].items():
        md.append(line('Nora ' + name, s))
    md += ['', 'Startup windows after each cut (interval ms): ' + json.dumps(summary['startup_windows'], ensure_ascii=False),
           '', f"City release events: {len(summary['city_release'])}; "
           + json.dumps(summary['city_release'][:5], ensure_ascii=False),
           '', 'Input: ' + json.dumps(summary['input'], ensure_ascii=False),
           '', 'Memory: ' + json.dumps(summary['memory']), '', 'Thermal: ' + json.dumps(summary['thermal']),
           '', 'Drawable: ' + json.dumps(summary['drawable']), '', 'Problems: ' + json.dumps(problems, ensure_ascii=False)]
    with open(out / 'summary.md', 'x', encoding='utf-8') as f:
        f.write('\n'.join(md) + '\n')
    print('\n'.join(md[:12 + len(summary['nora_windows'])]))
    return 1 if problems else 0


if __name__ == '__main__':
    sys.exit(main())
