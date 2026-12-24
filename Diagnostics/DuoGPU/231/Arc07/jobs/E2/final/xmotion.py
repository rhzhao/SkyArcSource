"""E2 recount of maclab/xmotion01-{F1,F2,D,F3}: 123 poses x main, planar, post. Raw BGRA only; analysis/xmotion2 is used for comparison, never as input."""
import csv, hashlib, json
from collections import Counter, defaultdict
from itertools import combinations
from multiprocessing import get_context
from pathlib import Path
import numpy as np
V = Path(__file__).resolve().parent; D = V.parents[2]; M = D/'maclab'; RUN = ('F1', 'F2', 'D', 'F3'); SER = [211, *range(289, 349), 490, *range(520, 580), 610]; DIM = dict(main=(1536, 1081), planar=(768, 541), post=(1536, 1081))
rd = lambda p: list(csv.DictReader(open(p))); path = lambda r, l, s: M/f'xmotion01-{r}'/(f'{s}-0000.bgra' if l == 'post' else f'{l}/{s}-0000.bgra')
def arr(b, l): w, h = DIM[l]; assert len(b) == w*h*4; return np.frombuffer(b, 'u1').reshape(h, w, 4)
def delta(a, b): d = b[..., [2, 1, 0, 3]].astype('<i2')-a[..., [2, 1, 0, 3]]; ys, xs = np.nonzero(d.any(2)); return d, [[int(x), int(y), *map(int, d[y, x])] for y, x in zip(ys, xs)]
def pose(s):
    o = []
    for l in DIM:
        raw = {r: path(r, l, s).read_bytes() for r in RUN}; h = {r: hashlib.sha256(b).hexdigest() for r, b in raw.items()}; im = {r: arr(b, l) for r, b in raw.items()}; std = float(im['F1'][::7, ::7, :3].std()); pr = {}
        for a, b in combinations(RUN, 2):
            if h[a] == h[b]: pr[a, b] = ([], None)
            else: d, p = delta(im[a], im[b]); pr[a, b] = (p, hashlib.sha256(d.tobytes()).hexdigest())
        o.append((s, l, h, pr, std))
    return o
if __name__ == '__main__':
    with get_context('fork').Pool(4) as p: R = [x for v in p.map(pose, SER, 4) for x in v]
    out = dict(images=len(R)*4, flat_images=sum(x[4] < 1 for x in R))
    # arm, order, pose, draws
    sw = {r: rd(M/f'xmotion01-{r}/switch.csv') for r in RUN}; ob = {r: rd(M/f'xmotion01-{r}/observed.csv') for r in RUN}; dr = {r: (M/f'xmotion01-{r}/draws.csv').read_bytes() for r in RUN}; ro = {r: rd(M/f'xmotion01-{r}/routes.csv') for r in RUN}
    out['switch'] = {r: dict(rows=len(v), order_ok=[int(x['serial']) for x in v] == SER, state=dict(Counter('/'.join(x[k] for k in ('variant', 'aux', 'resolve', 'mask', 'src')) for x in v)), applied=[int(v[0]['applied']), int(v[-1]['applied'])], applied_steps=dict(Counter(int(b['applied'])-int(a['applied']) for a, b in zip(v, v[1:])))) for r, v in sw.items()}
    key = ('serial', 't', 'rep', 'role', 'library', 'origin', 'sha', 'rt', 'planar', 'uploads', 'charged', 'eye_x', 'eye_y', 'eye_z', 'px', 'py', 'pz'); out['same_pose_uploads_library'] = len({str([[x[k] for k in key] for x in v]) for v in ob.values()}) == 1; out['same_draws'] = len(set(dr.values())) == 1
    out['routes_say'] = {r: dict(Counter(x['mode']+'/'+x['shader'][:12] for x in v)) for r, v in ro.items()}; out['x2_source_sha'] = hashlib.sha256((D/'jobs/X2/out/x2_daylight.metal').read_bytes()).hexdigest() == sw['D'][0]['src']
    out['run_order_by_gpu_clock'] = sorted(RUN, key=lambda r: float(ob[r][0]['gpu_start'])); out['no_time_overlap'] = all(float(ob[a][-1]['gpu_end']) < float(ob[b][0]['gpu_start']) for a, b in zip(out['run_order_by_gpu_clock'], out['run_order_by_gpu_clock'][1:]))
    # against analysis/xmotion2
    A = {(r['process'], int(r['serial']), r['layer']): r for r in rd(D/'analysis/xmotion2/frames.csv') if r['group'] == 'xmotion01'}; out['frames_csv'] = dict(rows=len(A), sha_mismatch=sum(A[r, s, l]['sha'] != h[r] for s, l, h, *_ in R for r in RUN))
    B = {(r['a'], r['b'], int(r['serial']), r['layer']): r for r in rd(D/'analysis/xmotion2/pairs.csv') if r['group'] == 'xmotion01'}; T = Counter(); diff = []; pts = []; sig = defaultdict(set)
    for s, l, h, pr, _ in R:
        for (a, b), (p, g) in pr.items():
            T[a+'-'+b, l, 'pairs'] += 1; T[a+'-'+b, l, 'different'] += bool(p); T[a+'-'+b, l, 'px'] += len(p); r = B[a, b, s, l] if (a, b, s, l) in B else B[b, a, s, l]; pk = max((max(map(abs, x[2:])) for x in p), default=0)
            if int(r['px']) != len(p) or int(r['peak']) != pk: diff.append((a, b, s, l))
            if p: pts += [dict(a=a, b=b, serial=s, layer=l, x=x[0], y=x[1], dR=x[2], dG=x[3], dB=x[4], dA=x[5]) for x in p]; sig[s, l].add(json.dumps([[x[0], x[1], *(x[2:] if b == 'D' else [-v for v in x[2:]])] for x in p]))
    out['pairs'] = {f'{k[0]}/{k[1]}': {n: T[k[0], k[1], n] for n in ('pairs', 'different', 'px')} for k in sorted({x[:2] for x in T})}; out['pairs_csv_mismatch'] = diff
    q = {(r['a'], r['b'], *(int(r[k]) if k != 'layer' else r[k] for k in ('serial', 'layer', 'x', 'y', 'dR', 'dG', 'dB', 'dA'))) for r in rd(D/'analysis/xmotion2/points.csv') if r['group'] == 'xmotion01'}; mine = {tuple(r.values()) for r in pts}; out['points_csv'] = dict(theirs=len(q), mine=len(mine), only_theirs=len(q-mine), only_mine=len(mine-q))
    out['distinct_signed_maps'] = {f'{s}/{l}': len(v) for (s, l), v in sig.items()}; one = [r for r in pts if r['a'] == 'F1' and r['b'] == 'D']
    for l in ('main', 'post'): z = [r for r in one if r['layer'] == l]; out['D_minus_F_550_'+l] = dict(points=len(z), poses=sorted({r['serial'] for r in z}), peak=max(abs(r[c]) for r in z for c in ('dR', 'dG', 'dB', 'dA')), over_2=sum(max(abs(r[c]) for c in ('dR', 'dG', 'dB')) > 2 for r in z), alpha=sum(r['dA'] != 0 for r in z), box=[min(r['x'] for r in z), min(r['y'] for r in z), max(r['x'] for r in z), max(r['y'] for r in z)], positive_channels=sum(r[c] > 0 for r in z for c in ('dR', 'dG', 'dB')), negative_channels=sum(r[c] < 0 for r in z for c in ('dR', 'dG', 'dB')))
    a, b = ({(r['x'], r['y']) for r in one if r['layer'] == l} for l in ('main', 'post')); out['main_vs_post'] = dict(shared_xy=len(a & b), post_max_distance_from_main=max(min(max(abs(x-u), abs(y-v)) for u, v in a) for x, y in b))
    # history on the same Mac at the same pose, post layer only (older runs saved nothing else)
    old = [M/n for n in ('ff123-a', 'ff123-b', 'ff123-c', 'r2c-f', 'r2c-f2')]; H = {(s, l): h['F1'] for s, l, h, *_ in R}; dev = []; box = {}
    for d in old:
        for s in SER:
            raw = (d/f'{s}-{"0000" if (d/f"{s}-0000.bgra").exists() else "0001"}.bgra').read_bytes()
            if hashlib.sha256(raw).hexdigest() != H[s, 'post']: _, p = delta(arr(path('F1', 'post', s).read_bytes(), 'post'), arr(raw, 'post')); dev.append(dict(run=d.name, serial=s, points=p)); 
    dp = {(r['serial'], r['x'], r['y']) for r in one if r['layer'] == 'post'}; out['history_F_same_pose'] = dict(images=len(old)*len(SER), differing=[dict(run=x['run'], serial=x['serial'], n=len(x['points']), peak=max(max(map(abs, y[2:])) for y in x['points'])) for x in dev], at_550=sum(x['serial'] == 550 for x in dev), overlap_same_pose=sum((x['serial'], y[0], y[1]) in dp for x in dev for y in x['points']), nearest_any_pose_px=min(max(abs(y[0]-u), abs(y[1]-v)) for x in dev for y in x['points'] for _, u, v in dp))
    n = {}                                 # is 550 a lone pop?
    for l in ('main', 'post'):
        z = [(r['x'], r['y']) for r in one if r['layer'] == l]; f = {s: arr(path('F1', l, s).read_bytes(), l).astype(int) for s in (549, 550, 551)}; n[l] = max(int(np.abs(f[550][y, x]-f[t][y, x]).max()) for x, y in z for t in (549, 551))
    out['F_own_change_at_those_points_549_551'] = n
    with open(V/'points.csv', 'w', newline='') as f: w = csv.DictWriter(f, pts[0], lineterminator='\n'); w.writeheader(); w.writerows(pts)
    with open(V/'frames.csv', 'w', newline='') as f: w = csv.writer(f, lineterminator='\n'); w.writerow(['serial', 'layer', *RUN]); w.writerows([[s, l, *(h[r] for r in RUN)] for s, l, h, *_ in R])
    (V/'xmotion.json').write_text(json.dumps(out, indent=1)); print(json.dumps(out, indent=1))
