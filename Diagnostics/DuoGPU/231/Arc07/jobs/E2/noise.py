"""E2 independent section-05 estimator on archived unphotographed Nora flights (228-230).
Own parser, no import of C2/upload.py or fixed.py. Read-only on archives.
Sign: first minus second, positive = second shorter. Bins of 100 ms anchored at window start."""
import csv, json, hashlib, statistics as st
from decimal import Decimal as D
from itertools import combinations
from pathlib import Path
E = Path(__file__).resolve().parent; O = Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/runs')
WIN = dict(town=('7.37', '9.60'), sub0=('7.37', '8.60'), dome=('8.60', '9.60'), east=('16.30', '17.30'), full=('1', '21'))
def load(name):
    d = O/name; rec = json.loads((d/'record.json').read_text())
    for k, h in rec['hashes'].items(): assert hashlib.sha256((d/k).read_bytes()).hexdigest() == h, k
    f, n, r = [list(csv.DictReader((d/'data'/x).open())) for x in ('flight.csv', 'nora.csv', 'route218.csv')]
    rows = [dict(t=D(a['t']), a=D(a['gpu_start_s']), b=D(a['gpu_end_s']), show=D(a['present_s']), heat=a['thermal'], up=int(b['uploads']), by=int(b['charged_bytes']),
                 skips=int(a['skips']), stream=a['streaming'], shot=b['shot'], planar=b['planar'], tris=c['tris'], batches=c['batches'], lib=c['library_sha256']) for a, b, c in zip(f, n, r)]
    return dict(name=name, rec=rec, rows=rows)
def win(run, k):
    lo, hi = map(D, WIN[k]); return [x for x in run['rows'] if lo <= x['t'] < hi and x['shot'] == '0']
ms = lambda x: float(x['b']-x['a'])*1000
def bins(run, k, anchor=None):
    lo = D(WIN[k][0]) if anchor is None else anchor; o = {}
    for x in win(run, k): o.setdefault(int((x['t']-lo)//D('0.1')), []).append(ms(x))
    return {i: st.median(v) for i, v in o.items()}
def busy(run, k):
    """Union of GPU spans over the window / frames: exclusive cost per frame."""
    tot = D(0); edge = None
    for x in win(run, k):
        a = x['a'] if edge is None else max(x['a'], edge)
        if x['b'] > a: tot += x['b']-a
        edge = x['b'] if edge is None else max(edge, x['b'])
    return float(tot)*1000/len(win(run, k))
def cmp(p, q, k):
    a, b = bins(p, k), bins(q, k); c = sorted(set(a) & set(b)); d = [a[i]-b[i] for i in c]
    a2, b2 = bins(p, k, D(0)), bins(q, k, D(0)); c2 = sorted(set(a2) & set(b2))
    u = [(sum(x['up'] for x in win(z, k)), sum(x['by'] for x in win(z, k))) for z in (p, q)]
    return dict(bins=len(c), missing=len(set(a) ^ set(b)), paired=round(st.median(d), 3), positive=sum(v > 0 for v in d), paired_abs_grid=round(st.median([a2[i]-b2[i] for i in c2]), 3),
        window=round(st.median(map(ms, win(p, k)))-st.median(map(ms, win(q, k))), 3), busy=round(busy(p, k)-busy(q, k), 3), uploads=u, uploads_equal=u[0] == u[1], zero_both=u == [(0, 0)]*2)
names = [d.name for d in sorted(O.iterdir()) if (d/'record.json').is_file() and json.loads((d/'record.json').read_text())['mode'] == 'nora']
R = {n: load(n) for n in names}
print('run arm build heat rows skips town_n town_med sub0 dome east town_up overlap%% planar tris/batches lib')
takes = []
for n, r in R.items():
    w = win(r, 'town'); ov = sum(y['a'] < x['b'] for x, y in zip(w, w[1:]))/(len(w)-1)
    t = dict(run=n, arm=r['rec']['arm'], build=r['rec']['build'], heat=r['rec']['heat'], rows=len(r['rows']), skips=sum(x['skips'] for x in r['rows']), town_frames=len(w),
        **{k: round(st.median(map(ms, win(r, k))), 3) for k in WIN}, town_uploads=[sum(x['up'] for x in w), sum(x['by'] for x in w)], sub0_uploads=sum(x['up'] for x in win(r, 'sub0')),
        town_overlap=round(ov, 3), town_busy=round(busy(r, 'town'), 3), planar=sorted({x['planar'] for x in r['rows']}), tris=sorted({x['tris'] for x in r['rows']}), batches=sorted({x['batches'] for x in r['rows']}), lib=r['rows'][0]['lib'][:12])
    takes.append(t); print(t)
null, real = [], []
for a, b in combinations(names, 2):
    ra, rb = R[a]['rec'], R[b]['rec']
    same = ra['arm'] == rb['arm'] and R[a]['rows'][0]['lib'] == R[b]['rows'][0]['lib']; grp = a.split('-')[0] == b.split('-')[0]
    if same: null.append(dict(a=a, b=b, arm=ra['arm'], same_group=grp, heat=[ra['heat'], rb['heat']], win={k: cmp(R[a], R[b], k) for k in WIN}))
    elif grp: real.append(dict(a=a, b=b, arms=[ra['arm'], rb['arm']], heat=[ra['heat'], rb['heat']], win={k: cmp(R[a], R[b], k) for k in WIN}))
def show(L):
    for x in L: print(x['a'], x['b'], x.get('arm', x.get('arms')), 'grp' if x.get('same_group', True) else 'cross', x['heat'], {k: (v['paired'], v['paired_abs_grid'], v['window'], v['busy'], f"{v['positive']}/{v['bins']}", 'up=' if v['uploads_equal'] else 'up!') for k, v in x['win'].items() if k != 'full'})
print('\nNULL (same code)'); show(null); print('\nREAL within group'); show(real)
warm = [x for x in null if x['heat'] == [[1], [1]]]
stat = {}
for k in WIN:
    for lab, L in (('same_group', [x for x in warm if x['same_group']]), ('all_warm', warm), ('F_only', [x for x in warm if x['arm'] == 'F']), ('F_same_group', [x for x in warm if x['arm'] == 'F' and x['same_group']])):
        v = sorted(abs(x['win'][k]['paired']) for x in L); stat[f'{k}/{lab}'] = dict(n=len(v), median=round(st.median(v), 3), max=v[-1], over_1ms=sum(z >= 1 for z in v), over_2_5=sum(z > 2.5 for z in v))
print('\nABS NULL PAIRED-BIN'); [print(k, v) for k, v in stat.items()]
(E/'noise.json').write_text(json.dumps(dict(takes=takes, null=null, real=real, stat=stat), indent=1))
