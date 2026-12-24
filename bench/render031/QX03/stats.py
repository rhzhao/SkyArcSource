"""QX03 · ladder statistics with same-code noise gates (O03 F1, F2). Light CPU, read only.

Usage:
  python3 -I -B stats.py --census DIR[,DIR] [--out NEW_FILE] [--min-dirs 4]
                         [--include-sentinel] [--preroll] [--round-regex RE]
                         [--pairs "A16-A,Ac-A16,A'-Ac,B-A',C-B"] RUN_DIR...

RUN_DIR: accepted performance runs (run intake.py first). Each run is one variant
(q03_timing.csv); whole-command GPU time comes from raw.csv gpu_ms.
--census: run(s) giving per-frame ray counts: a verify run (q03_verify.csv, any
variant row) or a run with qx03_check.csv. The replay is deterministic, so frame
strata are shared; stats.py reports any census disagreement between sources.

Strata by water share of the rays (lake + sea): w<0.25, 0.25-0.5, 0.5-0.75, >=0.75,
plus 'all' (valid > 0). Zero-ray frames are 'untested' and never enter a mean.
Frames < 0 (preroll) are dropped unless --preroll; sentinel frames (qx03_check
kind=sentinel, timed after a fill) are dropped unless --include-sentinel.

Gate (per stratum and measure, bypass = probe total ms, gpu = raw gpu_ms):
  threshold = max |mean(x - y)| over every same-code pair of runs in the session
              (same variant and options, any rounds)
  pair X-Y  = every (x run, y run) inside the same round (round from the directory
              name, --round-regex; default '-(?P<round>[A-Za-z]*\\d)\\d\\d' on the
              tag, e.g. q105q_A -> q1); fallback one round
  effect    = >= --min-dirs directional pairs, all the same sign, every |d| above the
              threshold, and whole-command gpu not worse beyond its own threshold
              in the opposite direction; otherwise 'noise', 'insufficient' or
              'rejected: gpu regress'
Only adjacent ladder rungs are reported (single factor each). Stability: frames
where order_sig (qx03_audit) or census counts differ across runs of a variant.
"""
from pathlib import Path
import csv
import itertools
import re
import statistics as st
import sys

STRATA = [('w<0.25', 0.0, 0.25), ('0.25-0.5', 0.25, 0.5), ('0.5-0.75', 0.5, 0.75), ('w>=0.75', 0.75, 1.01)]


def rd(p):
    with open(p, newline='') as f:
        return list(csv.DictReader(f))


def args():
    a = sys.argv[1:]
    o = dict(census=[], out=None, min_dirs=4, sentinel=False, preroll=False,
             round_re=r'-(?P<round>[A-Za-z]*\d)\d\d', pairs="A16-A,Ac-A16,A'-Ac,B-A',C-B", runs=[])
    i = 0
    while i < len(a):
        k = a[i]
        if k == '--census':
            o['census'] += [Path(x) for x in a[i + 1].split(',')]; i += 2
        elif k == '--out':
            o['out'] = Path(a[i + 1]); i += 2
        elif k == '--min-dirs':
            o['min_dirs'] = int(a[i + 1]); i += 2
        elif k == '--round-regex':
            o['round_re'] = a[i + 1]; i += 2
        elif k == '--pairs':
            o['pairs'] = a[i + 1]; i += 2
        elif k == '--include-sentinel':
            o['sentinel'] = True; i += 1
        elif k == '--preroll':
            o['preroll'] = True; i += 1
        else:
            o['runs'].append(Path(k)); i += 1
    return o


def census(dirs):
    per, notes = {}, []
    for d in dirs:
        rows = []
        if (d / 'q03_verify.csv').is_file():
            for r in rd(d / 'q03_verify.csv'):
                if r['variant'] != 'ALL' and r['inject'] == 'none':
                    rows.append((int(r['frame']), int(r['valid']), int(r['valid_lake']) + int(r['valid_sea'])))
        if (d / 'qx03_check.csv').is_file():
            for r in rd(d / 'qx03_check.csv'):
                rows.append((int(r['frame']), int(r['valid']), int(r['water'])))
        for f, v, w in rows:
            if f in per and per[f] != (v, w):
                notes.append(f'census disagreement frame {f}: {per[f]} vs {(v, w)} ({d.name})')
            per.setdefault(f, (v, w))
    return per, notes


def stratum(c):
    v, w = c
    if v == 0:
        return None
    share = w / v
    return next(n for n, lo, hi in STRATA if lo <= share < hi)


def load(run, o):
    cfg = {}
    for line in (run / 'q03_config.txt').read_text().splitlines():
        if '=' in line and not line.startswith(('pso_simd', 'bytes', 'qx03')):
            k, v = line.split('=', 1)
            cfg[k] = v
    rows = rd(run / 'q03_timing.csv')
    perf = [r for r in rows if r['arm'] == 'performance' and r['phase'] == 'total' and r['status'] == 'ok']
    variants = {r['variant'] for r in perf}
    if len(variants) != 1:
        return None
    sent = set()
    if (run / 'qx03_check.csv').is_file() and not o['sentinel']:
        sent = {int(r['frame']) for r in rd(run / 'qx03_check.csv') if r['kind'] == 'sentinel'}
    bypass = {int(r['frame']): float(r['ms']) for r in perf if int(r['frame']) not in sent}
    gpu = {}
    if (run / 'raw.csv').is_file():
        gpu = {int(r['frame']): float(r['gpu_ms']) for r in rd(run / 'raw.csv') if r.get('gpu_ms') and int(r['frame']) not in sent}
    if not o['preroll']:
        bypass = {f: v for f, v in bypass.items() if f >= 0}
        gpu = {f: v for f, v in gpu.items() if f >= 0}
    m = re.search(o['round_re'], run.name)
    key = (variants.pop(), cfg.get('cap'), cfg.get('drain_tg'), cfg.get('split'))
    sigs = {}
    if (run / 'qx03_audit.csv').is_file():
        sigs = {int(r['frame']): r['order_sig'] for r in rd(run / 'qx03_audit.csv') if r['neg'] == 'none'}
    return dict(name=run.name, key=key, variant=key[0], round=m.group('round') if m else 'all',
                bypass=bypass, gpu=gpu, sigs=sigs)


def mean_diff(x, y, frames):
    common = [f for f in frames if f in x and f in y]
    return (st.fmean(x[f] - y[f] for f in common), len(common)) if common else (None, 0)


def main():
    o = args()
    if not o['runs'] or not o['census']:
        print(__doc__)
        return 2
    cen, notes = census(o['census'])
    runs = [r for r in (load(p, o) for p in o['runs']) if r]
    frames = {s: [f for f, c in cen.items() if stratum(c) == s] for s, _, _ in STRATA}
    frames['all'] = [f for f, c in cen.items() if c[0] > 0]
    untested = sorted(f for f, c in cen.items() if c[0] == 0)
    out = [f'runs {len(runs)}: ' + ', '.join(f"{r['name']}={r['variant']}/{r['round']}" for r in runs),
           f'untested zero-ray frames: {len(untested)}' + (f' [{untested[0]}..{untested[-1]}]' if untested else ''),
           'frames per stratum: ' + ', '.join(f'{s}={len(v)}' for s, v in frames.items())]
    out += notes[:10]

    # same-code thresholds (session-wide)
    thr, aa = {}, []
    for x, y in itertools.combinations(runs, 2):
        if x['key'] != y['key']:
            continue
        for s, fr in frames.items():
            for meas in ('bypass', 'gpu'):
                d, n = mean_diff(x[meas], y[meas], fr)
                if d is None:
                    continue
                thr[(s, meas)] = max(thr.get((s, meas), 0.0), abs(d))
                aa.append((x['name'], y['name'], s, meas, d, n))
    out.append(f'same-code pairs: {len({(a, b) for a, b, *_ in aa})}')
    rows = [['pair', 'stratum', 'measure', 'dirs', 'mean_ms', 'min_ms', 'max_ms', 'same_sign', 'threshold_ms', 'verdict']]
    for pair in o['pairs'].split(','):
        X, Y = pair.split('-', 1)
        xs = [r for r in runs if r['variant'] == X]
        ys = [r for r in runs if r['variant'] == Y]
        for s, fr in frames.items():
            res = {}
            for meas in ('bypass', 'gpu'):
                ds = []
                for x in xs:
                    for y in ys:
                        if x['round'] == y['round']:
                            d, n = mean_diff(x[meas], y[meas], fr)
                            if d is not None:
                                ds.append(d)
                res[meas] = ds
            b, g = res['bypass'], res['gpu']
            t = thr.get((s, 'bypass'))
            tg = thr.get((s, 'gpu'))
            if not b:
                verdict = 'no data'
            elif t is None:
                verdict = 'insufficient A/A'
            elif len(b) < o['min_dirs']:
                verdict = f'insufficient directions ({len(b)})'
            else:
                sign = all(d > 0 for d in b) or all(d < 0 for d in b)
                if sign and min(abs(d) for d in b) > t:
                    gm = st.fmean(g) if g else None
                    if gm is not None and tg is not None and (gm > tg if st.fmean(b) < 0 else gm < -tg):
                        verdict = 'rejected: gpu regress'
                    elif gm is None or tg is None:
                        verdict = 'effect (gpu unchecked)'
                    else:
                        verdict = 'effect'
                else:
                    verdict = 'noise'
            for meas, ds in res.items():
                if not ds:
                    continue
                th = thr.get((s, meas))
                rows.append([pair, s, meas, str(len(ds)), f'{st.fmean(ds):+.5f}', f'{min(ds):+.5f}', f'{max(ds):+.5f}',
                             str(all(d > 0 for d in ds) or all(d < 0 for d in ds)), '' if th is None else f'{th:.5f}',
                             verdict if meas == 'bypass' else ''])
    widths = [max(len(r[i]) for r in rows) for i in range(len(rows[0]))]
    out += ['  '.join(c.ljust(w) for c, w in zip(r, widths)) for r in rows]

    # stability: order signatures and census per variant across runs
    by = {}
    for r in runs:
        by.setdefault(r['key'], []).append(r)
    for key, rs in by.items():
        if len(rs) > 1 and any(r['sigs'] for r in rs):
            fs = set.intersection(*[set(r['sigs']) for r in rs if r['sigs']])
            diff = [f for f in fs if len({r['sigs'][f] for r in rs if r['sigs']}) > 1]
            out.append(f'stability {key[0]}: order_sig differs on {len(diff)} of {len(fs)} audited frames')
    out.append('display (presented interval) not in this harness: unverified')
    text = '\n'.join(out) + '\n'
    print(text, end='')
    if o['out']:
        with open(o['out'], 'x') as f:
            f.write(text)
    return 0


if __name__ == '__main__':
    sys.exit(main())
