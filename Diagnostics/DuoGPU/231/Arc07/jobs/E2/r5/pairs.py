"""570 pairs from files.csv digests; decode only images whose digests differ; list every changed pixel."""
import csv, json
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path
import numpy as np
V = Path(__file__).resolve().parent; M = V.parents[2]/'maclab'; RUNS = ('obs1-F', 'obs2-W', 'obs3-C')
H = {(q['run'], int(q['serial']), int(q['rep']), q['tag']): q['sha'] for q in csv.DictReader(open(V/'files.csv'))}; S = sorted({k[1] for k in H})
P = [('within', r, r, s, a, b) for r in RUNS for s in S for a, b in combinations(range(4), 2)]+[('cross', a, b, s, k, k) for a, b in combinations(RUNS, 2) for s in S for k in range(4)]
COM = 'post main planar mainZ planarZ globals rev tiles traffic fine cloud shadow leaves'.split(); AUX = list('abcde'); FMT = dict(post=('u1', 4, 1536), main=('u1', 4, 1536), planar=('u1', 4, 768), a=('<u4', 4, 1536), b=('<u4', 4, 1536), c=('<u4', 4, 1536), d=('<u4', 2, 1536), e=('<u4', 1, 1536), mainZ=('<u4', 1, 1536), planarZ=('<u4', 1, 768))
def img(r, s, k, t):
    p = M/r/(f'{s}-{k:04}.bgra' if t == 'post' else f'{t}/{s}-{k:04}.bgra' if t in ('main', 'planar') else f'data/{s}-{k:04}-{t}.bin'); d, c, w = FMT[t]; return np.frombuffer(p.read_bytes(), d).reshape(-1, w, c)
rows = []; diff = defaultdict(Counter)
for kind, ra, rb, s, a, b in P:
    for t in COM+(AUX if kind == 'within' and ra != 'obs1-F' else []):
        if H[ra, s, a, t] != H[rb, s, b, t]:
            n = -1
            if t in FMT: n = int((img(ra, s, a, t) != img(rb, s, b, t)).any(2).sum())
            rows.append((kind, ra, rb, s, a, b, t, n)); diff[f'{kind} {ra}/{rb}'][t] += 1
with open(V/'pairs.csv', 'w') as f: w = csv.writer(f, lineterminator='\n'); w.writerow('kind left right serial rep_a rep_b tag pixels'.split()); w.writerows(rows)
# patterns per serial and tag
pat = {}
for r in RUNS:
    for s in S:
        for t in COM+(AUX if r != 'obs1-F' else []):
            h = [H[r, s, k, t] for k in range(4)]; u = list(dict.fromkeys(h))
            if len(u) > 1: pat[f'{r} {s} {t}'] = ''.join('ABCD'[u.index(x)] for x in h)
# across all 12 images: how many values per serial and tag
multi = {f'{s} {t}': len({H[r, s, k, t] for r in RUNS for k in range(4)}) for s in S for t in COM}; multi = {k: v for k, v in multi.items() if v > 1}
csvs = {n: len({(M/r/n).read_bytes() for r in RUNS}) for n in ('fixed.txt', 'draws.csv', 'routes.csv', 'platform.txt')}
dr = defaultdict(list)
for q in csv.reader(open(M/'obs2-W/draws.csv')): dr[q[0], q[1]].append(tuple(q[2:]))
drawrep = all(dr[str(s), '0'] == dr[str(s), str(k)] for s in S for k in range(4))
up = {}
for r in RUNS:
    a = list(csv.DictReader(open(M/r/'observed.csv'))); i = list(csv.DictReader(open(M/r/'inputs.csv')))
    up[r] = dict(upload_reps=dict(Counter(q['rep'] for q in a if q['uploads'] != '0')), leaf_refresh_reps=dict(Counter(q['rep'] for q in i if q['tag'] == 'globals' and q['shadow_refresh'] == '1')), keys=[(int(q['serial']), int(q['rep'])) for q in a] == [(s, k) for s in S for k in range(4)], rep_state_same=all(len({(q['eye_x'], q['eye_y'], q['eye_z'], q['px'], q['py'], q['pz'], q['t'], q['sha'], q['rt'], q['planar']) for q in a if int(q['serial']) == s}) == 1 for s in S), applied=[int(q['applied']) for q in csv.DictReader(open(M/r/'witness.csv'))] == ([0]*76 if r == 'obs1-F' else list(range(1, 77))))
out = dict(pairs=len(P), within=sum(p[0] == 'within' for p in P), diff_pairs={k: dict(v) for k, v in diff.items()}, patterns=pat, multi=multi, csv_distinct=csvs, draws_same_every_rep=drawrep, upload=up)
(V/'pairs.json').write_text(json.dumps(out, indent=1)); print(json.dumps(out)); 
for r in rows: print(*r)
