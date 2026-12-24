"""E2 recount of maclab r3[a-d] (FC round) and gl3[a-f] (glass round): raw BGRA only, own signatures, history mapped from the 229 FT-F pixels."""
import csv, hashlib, json
from collections import defaultdict, Counter
from itertools import combinations
from pathlib import Path
import numpy as np
V = Path(__file__).resolve().parent; D = V.parents[2]; M = D/'maclab'; W, H = 1536, 1081; SER = (211, 325, 490, 565, 610)
rd = lambda p: list(csv.DictReader(open(p))); sha = lambda b: hashlib.sha256(b).hexdigest(); out = {}
def load(d, s): b = (M/d/f'{s}-0001.bgra').read_bytes(); assert len(b) == W*H*4; return np.frombuffer(b, 'u1').reshape(H, W, 4), sha(b)
def delta(a, b):                          # b minus a, RGBA order, integer signs
    d = b.astype('i2')-a; ys, xs = np.nonzero((d != 0).any(2)); return tuple((int(x), int(y), *(int(d[y, x, c]) for c in (2, 1, 0, 3))) for y, x in zip(ys, xs))
detail = []
for name, blocks, arms, rep in (('fc1', 'abcd', ('f', 'copy', 'true', 'fc'), 'r3'), ('glass1', 'abcdef', ('f', 'copy', 'hlp'), 'gl3')):
    I = {(b, a, s): load(f'{rep}{b}-{a}', s) for b in blocks for a in arms for s in SER}; key = lambda r, arm: (r[len(rep)], arm.lower())
    fr = rd(D/f'analysis/{name}/frames.csv'); bad = [r['run'] for r in fr if I[r['run'][len(rep)], r['run'].split('-')[1], int(r['serial'])][1] != r['sha256']]; assert len(fr) == len(I)
    runs = [(b, a) for b in blocks for a in arms]; cnt = defaultdict(Counter); maps = defaultdict(Counter); seen = {}
    for p, q in combinations(runs, 2):
        i, j = sorted((p, q), key=lambda r: arms.index(r[1]))
        for s in SER:
            A, B = I[(*i, s)], I[(*j, s)]; k = (A[1], B[1]); d = () if A[1] == B[1] else seen.setdefault(k, None) or delta(A[0], B[0]); seen[k] = d if A[1] != B[1] else None
            c = cnt[i[1], j[1]]; c['pairs'] += 1; c['different'] += bool(d); c['pixels'] += len(d); c['peak'] = max(c['peak'], max((max(map(abs, x[2:])) for x in d), default=0))
            if d: maps[i[1], j[1], s][d] += 1
    summ = {(r['a'].lower(), r['b'].lower()): r for r in rd(D/f'analysis/{name}/summary.csv')}; diff = [k for k, c in cnt.items() if any(int(summ[k][f]) != c[f] for f in ('pairs', 'different', 'pixels', 'peak'))]
    uniq = {f'{a}/{s}': Counter(I[b, a, s][1][:12] for b in blocks) for a in arms for s in SER}
    base = {s: I['a', 'f', s][0] for s in SER}; run_sig = {}
    for b, a in runs:
        for s in SER:
            d = delta(base[s], I[b, a, s][0])
            if d: run_sig[f'{b}-{a}/{s}'] = d
    ds = {(s, d) for k, d in run_sig.items() for s in [int(k.split('/')[1])]}
    pts = Counter(); arm_of = defaultdict(set); block_of = defaultdict(set)
    for k, d in run_sig.items():
        for x in d: pts[(int(k.split('/')[1]), *x)] += 1; arm_of[(int(k.split('/')[1]), *x)].add(k.split('/')[0][2:]); block_of[(int(k.split('/')[1]), *x)].add(k[0])
    out[name] = dict(frames=len(I), frame_hash_mismatch=bad, summary_mismatch=diff, pair_table={'-'.join(k): dict(c) for k, c in cnt.items()}, distinct_images={k: dict(v) for k, v in uniq.items()}, frames_unlike_F=len(run_sig), distinct_signed_maps=len(ds), distinct_points=len({p[:3] for p in pts}),
        points=[dict(serial=p[0], x=p[1], y=p[2], dR=p[3], dG=p[4], dB=p[5], dA=p[6], frames=n, arms=sorted(arm_of[p]), blocks=''.join(sorted(block_of[p]))) for p, n in sorted(pts.items())])
    detail += [dict(round=name, **q) for q in out[name]['points']]
    # signature orbit and routes
    ro = Counter()
    for b, a in runs:
        r = rd(M/f'{rep}{b}-{a}/routes.csv'); ro[a, r[0]['mode'], r[0]['shader'][:12], ','.join(x['switches'] for x in r if x['role'] == 'read'), ','.join(x['active_draws'] for x in r if x['role'] == 'read')] += 1
    out[name]['routes'] = {' | '.join(k): v for k, v in ro.items()}
    o = {(b, a): [tuple(r[k] for k in ('serial', 't', 'library', 'sha', 'uploads', 'charged', 'eye_x', 'eye_y', 'eye_z', 'px', 'py', 'pz')) for r in rd(M/f'{rep}{b}-{a}/observed.csv')] for b, a in runs}; out[name]['same_pose_and_uploads'] = len({str(v) for v in o.values()}) == 1
    dr = {(b, a): [tuple(r[k] for k in ('serial', 'rep', 'page', 'first_index', 'end_index', 'index_bytes')) for r in rd(M/f'{rep}{b}-{a}/draws.csv')] for b, a in runs}; out[name]['same_draws'] = len({str(v) for v in dr.values()}) == 1
# earlier discovery set and history
F = {s: load('r3a-f', s)[0] for s in SER}
for d in ('r2p-p1b', 'r2p-p1a', 'r2p-f', 'r2p-f2', 'r2b-f', 'gl3a-f'):
    out.setdefault('other_runs_vs_r3a_f', {})[d] = {s: len(delta(F[s], load(d, s)[0])) for s in SER if (M/d/f'{s}-0001.bgra').exists()}
P = {s: {(x[0], x[1]): x[2:] for x in delta(F[s], load('r2p-p1b', s)[0])} for s in SER}
new = {s: {(q['x'], q['y']): (q['dR'], q['dG'], q['dB'], q['dA']) for q in out['fc1']['points'] if q['serial'] == s} for s in SER}
out['fc_vs_discovery'] = dict(discovery=sum(map(len, P.values())), same_xy_and_sign=sum(P[s].get(k) == v for s in SER for k, v in new[s].items()), only_new=[(s, *k) for s in SER for k in new[s] if k not in P[s]], only_old=[(s, *k) for s in SER for k in P[s] if k not in new[s]])
hist = defaultdict(list)
for r in rd(V.parent/'pixels.csv'): hist[int(r['shot'][5:7])].append((int(r['x']), int(r['y']), int(r['dR']), int(r['dG']), int(r['dB']), int(r['dA'])))
k = 2853/W; ky = 2007/H; near = []
for q in detail:
    h = hist[SER.index(q['serial'])+1]; cx, cy = (q['x']+.5)*k-.5, (q['y']+.5)*ky-.5
    dist = sorted((max(abs(x-cx), abs(y-cy)), x, y, r, g, b) for x, y, r, g, b, a in h); near.append(dict(round=q['round'], serial=q['serial'], x=q['x'], y=q['y'], signed=[q['dR'], q['dG'], q['dB']], history_points=len(h), nearest_history_px=round(dist[0][0], 1) if dist else None, nearest=dist[0][1:] if dist else None, within_6=sum(d[0] <= 6 for d in dist)))
out['history'] = dict(points={f'Nora-{i:02}': len(hist[i]) for i in range(1, 6)}, peak=max(max(map(abs, p[2:])) for v in hist.values() for p in v), nearest=near)
with open(V/'points.csv', 'w', newline='') as f: w = csv.DictWriter(f, detail[0], lineterminator='\n'); w.writeheader(); w.writerows([{**q, 'arms': '|'.join(q['arms'])} for q in detail])
(V/'images.json').write_text(json.dumps(out, indent=1)); print(json.dumps({k: v for k, v in out.items()}, indent=None)[:9000])
