"""Per-window DEPTH05 summary of Nora runs (light CPU, read-only inputs).

python3 -I -B summarize.py <nora run dir> [<nora run dir> ...]

Each dir is D/nora/<spec> with raw.csv and, for non-off arms, the
depth05-frames-*.csv written there via SKYARC_DEPTH05_OUT. Measured DEPTH05
rows map to raw.csv rows in order (frame k <-> raw frame k-60). Off arms only
show raw.csv timings so A/B arms can sit side by side.
"""
import csv
import statistics as st
import sys
from pathlib import Path

WINDOWS = [('pre', -9.0, 0.0), ('west', 6.18, 7.18), ('dome', 8.60, 9.60), ('lake', 14.3, 15.3),
           ('east', 16.3, 17.3), ('over', 17.8, 18.8), ('all', -9.0, 99.0)]


def num(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def med(xs):
    xs = [x for x in xs if x is not None and x == x]
    return st.median(xs) if xs else None


def mean(xs):
    xs = [x for x in xs if x is not None and x == x]
    return sum(xs) / len(xs) if xs else None


def fmt(x, nd=3):
    return '' if x is None else (f'{x:.{nd}f}' if isinstance(x, float) else str(x))


def one(run: Path):
    raw = list(csv.DictReader((run / 'raw.csv').open()))
    files = sorted(run.glob('depth05-frames-*.csv'))
    d05 = []
    if files:
        rows = [r for r in csv.DictReader(files[-1].open()) if r['measured'] == '1']
        if len(rows) != len(raw):
            print(f'{run.name}: {len(rows)} measured DEPTH05 rows for {len(raw)} raw rows; joining by frame index')
        by = {int(r['frame']): r for r in rows}
        d05 = [by.get(i) for i in range(len(raw))]
    out = []
    for name, a, b in WINDOWS:
        idx = [i for i, r in enumerate(raw) if a <= float(r['t']) < b]
        if not idx:
            continue
        rec = {'run': run.name, 'window': name, 'frames': len(idx),
               'gpu_ms_med': med(num(raw[i]['gpu_ms']) for i in idx)}
        rows = [d05[i] for i in idx if d05 and d05[i]]
        if rows:
            g = lambda k: [num(r[k]) for r in rows]
            s = lambda k: sum(int(r[k]) for r in rows if r[k] not in ('', None))
            tris, cand = mean(g('tris')), mean(g('tris_cand'))
            rec.update({
                'mode': rows[0]['mode'],
                'entries': mean(g('entries')), 'cand': mean(g('cand')),
                'tris': tris, 'tris_cand': cand,
                'cand_tri_share': (cand / tris) if tris else None,
                'runs_orig': mean(g('runs_orig')), 'runs_cand_whole': mean(g('runs_cand_whole')),
                'draws_remerge': mean(g('draws_remerge')),
                'misjudged': s('misjudged'), 'unverified': s('unverified'),
                'hidden_probed': mean(g('hidden_probed')), 'tris_hidden_probed': mean(g('tris_hidden_probed')),
                'check_bad': s('check_bad'), 'check_drift': s('check_drift'),
                'pre_v_ms': med(g('gpu_pre_v_ms')), 'pre_f_ms': med(g('gpu_pre_f_ms')),
                'pyramid_ms': med(g('gpu_pyramid_ms')), 'cull_ms': med(g('gpu_cull_ms')),
                'check_ms': med(g('gpu_check_ms')), 'cpu_pre_us': med(g('cpu_pre_us')),
                'fallback_frames': sum(1 for r in rows if r['fallback']),
            })
        out.append(rec)
    return out


def main(dirs):
    recs = [r for d in dirs for r in one(Path(d))]
    cols = ['run', 'window', 'mode', 'frames', 'gpu_ms_med', 'entries', 'cand', 'tris', 'tris_cand', 'cand_tri_share',
            'runs_orig', 'runs_cand_whole', 'draws_remerge', 'misjudged', 'unverified', 'hidden_probed',
            'tris_hidden_probed', 'check_bad', 'check_drift', 'pre_v_ms', 'pre_f_ms', 'pyramid_ms', 'cull_ms',
            'check_ms', 'cpu_pre_us', 'fallback_frames']
    w = csv.writer(sys.stdout)
    w.writerow(cols)
    for r in recs:
        w.writerow([fmt(r.get(c), 4 if c == 'cand_tri_share' else 3) for c in cols])


if __name__ == '__main__':
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    main(sys.argv[1:])
