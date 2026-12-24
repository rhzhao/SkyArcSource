"""obs4-W on its own (114 pairs) and against obs2-W at equal serial and rep (76 pairs); every changed pixel with the full W record."""
import csv, json, math
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path
import numpy as np
V = Path(__file__).resolve().parent; M = V.parents[2]/'maclab'; H = {}
for p in (V/'files.csv', V.parent/'r5/files.csv'):
    for q in csv.DictReader(open(p)): H[q['run'], int(q['serial']), int(q['rep']), q['tag']] = q['sha']
N, O = 'obs4-W', 'obs2-W'; S = sorted({k[1] for k in H if k[0] == N}); COM = 'post main planar mainZ planarZ globals rev tiles traffic fine cloud shadow leaves'.split(); AUX = list('abcde')
FMT = dict(post=('u1', 4, 1536), main=('u1', 4, 1536), planar=('u1', 4, 768), a=('<u4', 4, 1536), b=('<u4', 4, 1536), c=('<u4', 4, 1536), d=('<u4', 2, 1536), e=('<u4', 1, 1536), mainZ=('<u4', 1, 1536), planarZ=('<u4', 1, 768))
def img(r, s, k, t):
    p = M/r/(f'{s}-{k:04}.bgra' if t == 'post' else f'{t}/{s}-{k:04}.bgra' if t in ('main', 'planar') else f'data/{s}-{k:04}-{t}.bin'); d, c, w = FMT[t]; return np.frombuffer(p.read_bytes(), d).reshape(-1, w, c)
# 190 pairs
P = [('within', N, N, s, a, b) for s in S for a, b in combinations(range(4), 2)]+[('cross', O, N, s, k, k) for s in S for k in range(4)]; tab = defaultdict(Counter); rows = []
for kind, ra, rb, s, a, b in P:
    for t in COM+AUX:
        if H[ra, s, a, t] != H[rb, s, b, t]: tab[kind][t] += 1; rows.append((kind, ra, rb, s, a, b, t, int((img(ra, s, a, t) != img(rb, s, b, t)).any(2).sum()) if t in FMT else -1))
with open(V/'pairs.csv', 'w') as f: w = csv.writer(f, lineterminator='\n'); w.writerow('kind left right serial rep_a rep_b tag pixels'.split()); w.writerows(rows)
def mode(r, s, t): return Counter(H[r, s, k, t] for k in range(4)).most_common(1)[0][0]
modal = {t: [s for s in S if mode(N, s, t) != mode(O, s, t)] for t in COM+AUX}
pat = {}
for s in S:
    for t in COM+AUX:
        h = [H[N, s, k, t] for k in range(4)]; u = list(dict.fromkeys(h))
        if len(u) > 1: pat[f'{s} {t}'] = ''.join('ABCD'[u.index(x)] for x in h)
csvs = {n: (M/N/n).read_bytes() == (M/O/n).read_bytes() for n in ('fixed.txt', 'draws.csv', 'routes.csv', 'platform.txt', 'witness.csv')}
A = {r: list(csv.DictReader(open(M/r/'observed.csv'))) for r in (N, O)}; state = [[tuple(v for n, v in q.items() if n not in ('cpu_ms', 'gpu_start', 'gpu_end', 'gpu_ms')) for q in A[r]] for r in (N, O)]
# decode
F = 'key bound sx sy sz dx dy dz first ordered terrain first_d ordered_d exposure terrain_d'.split(); FL = {'bound', 'sx', 'sy', 'sz', 'dx', 'dy', 'dz', 'first_d', 'ordered_d', 'exposure', 'terrain_d'}
f32 = lambda u: float(np.array([u], '<u4').view('<f4')[0]); o32 = lambda u: int(u) if u < 2**31 else -(int(u)-2**31)
idx = lambda u: 'miss' if u == 0x80000000 else 'none' if u == 0 else f"{(u & 0x3fffffff)-1}{'+taken' if u >> 30 & 1 else ''}"
def show(v): k = int(v[0]); return dict(page=k >> 19 & 31, tri=k & 0x7ffff, mat=k >> 24 & 127, glass=k >> 31, **{n: f32(v[i]) if n in FL else idx(int(v[i])) for i, n in enumerate(F) if i})
old = defaultdict(list)
for q in csv.DictReader(open(V.parent/'r4/points.csv')):
    if q['layer'] == 'main': old[int(q['serial']), int(q['x']), int(q['y'])].append((q['run'], q['rep'], [int(q[c]) for c in ('dR', 'dG', 'dB')]))
obs = {int(q['serial']): q for q in A[N]}; events = []; odd = []
for s in S:
    ref = {t: next(k for k in range(4) if H[N, s, k, t] == mode(N, s, t)) for t in COM+AUX}
    for k in range(4):
        ch = [t for t in ['main', 'post']+AUX if H[N, s, k, t] != H[N, s, ref[t], t]]
        if not ch: continue
        X = {t: img(N, s, k, t) for t in ['main']+AUX}; Y = {t: img(N, s, ref[t], t) for t in ['main']+AUX}; m = np.zeros((1081, 1536), bool); cm = (X['main'] != Y['main']).any(2); rm = np.zeros_like(m)
        for t in AUX: rm |= (X[t] != Y[t]).any(2)
        m = cm | rm; g = Y['a'][..., 0] >> 31 == 1; ray = (X['a'] == Y['a']).all(2) & (X['b'] == Y['b']).all(2); hit = (X['c'] == Y['c']).all(2) & (X['d'] == Y['d']).all(2) & (X['e'] == Y['e']).all(2)
        px, py = img(N, s, k, 'post').astype(int), img(N, s, ref['post'], 'post').astype(int); pm = np.abs(px-py).max(2); q = obs[s]; eye = np.array([float(q[c]) for c in ('px', 'py', 'pz')])+np.array([float(q[c]) for c in ('eye_x', 'eye_y', 'eye_z')]); Z = img(N, s, 0, 'mainZ')[..., 0].view('<f4'); pts = []
        def normal(z):
            o = np.array([*z['a'][y, x, 2:4].view('<f4').astype(float), float(z['b'][y, x, :1].view('<f4')[0])]); d = z['b'][y, x, 1:4].view('<f4').astype(float); p = o.copy()
            for _ in range(4): i = (p-eye)/np.linalg.norm(p-eye); n = (d-i)/np.linalg.norm(d-i); p = o-n*.11
            return n
        for y, x in zip(*np.nonzero(m)):
            y, x = int(y), int(x); u, v = (np.concatenate([z[t][y, x] for t in AUX]) for z in (Y, X)); K = Y['a'][y//2*2:y//2*2+2, x//2*2:x//2*2+2, 0].ravel()
            r = dict(x=x, y=y, dRGB=(X['main'][y, x].astype(int)-Y['main'][y, x].astype(int))[[2, 1, 0]].tolist(), before=Y['main'][y, x][[2, 1, 0]].tolist(), colour=bool(cm[y, x]), record=bool(rm[y, x]), metres=round(.55/float(Z[y, x]), 2) if Z[y, x] > 0 else None, was=show(u), now=show(v), changed={n: (dict(ulp=o32(v[i])-o32(u[i]), delta=f32(v[i])-f32(u[i])) if n in FL else [int(u[i]), int(v[i])]) for i, n in enumerate(F) if u[i] != v[i]}, quad=[x//2, y//2], quad_ids=[f'p{int(c) >> 19 & 31}:{int(c) & 0x7ffff}@{int(c) >> 24 & 127}' if c else '-' for c in K], quad_mixed=len(set((K & 0x7fffffff).tolist())) > 1, same_point_in_i02=old.get((s, x, y), []))
            if u[0] >> 31 and (u[5:8] != v[5:8]).any(): a, b = normal(Y), normal(X); r['normal_was'], r['normal_now'] = a.round(7).tolist(), b.round(7).tolist(); r['normal_turn_deg'] = math.degrees(math.acos(min(1, float(a@b)))); r['ray_turn_deg'] = math.degrees(np.linalg.norm(X['b'][y, x, 1:].view('<f4').astype(float)-Y['b'][y, x, 1:].view('<f4').astype(float)))
            pts.append(r)
        events.append(dict(serial=s, rep=k, layers=ch, colour_points=int(cm.sum()), record_points=int(rm.sum()), both=int((cm & rm).sum()), post_points=int((pm > 0).sum()), post_peak=int(pm.max()), same_ray_different_hit=int((g & ray & ~hit).sum()), depth_same=H[N, s, k, 'mainZ'] == H[N, s, ref['mainZ'], 'mainZ'], points=pts))
out = dict(pairs=len(P), diff_pairs={k: dict(v) for k, v in tab.items()}, patterns=pat, modal_differs_from_obs2=modal, same_csv=csvs, state_same=state[0] == state[1], events=events); (V/'repeat.json').write_text(json.dumps(out, indent=1))
print(json.dumps({k: v for k, v in out.items() if k != 'events'}))
for e in events:
    print({k: v for k, v in e.items() if k != 'points'})
    for p in e['points']: print('  ', json.dumps(p))
