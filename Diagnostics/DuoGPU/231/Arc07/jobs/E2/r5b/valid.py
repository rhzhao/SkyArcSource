"""Record-level validity of W and C over every distinct frame, plus W/C receiver agreement, all pixels."""
import csv, json
from collections import Counter, defaultdict
from pathlib import Path
import numpy as np
V = Path(__file__).resolve().parent; M = V.parents[2]/'maclab'
src = (V.parent/'r5/pairs.py').read_text(); FMT = eval(src[src.index('FMT = ')+6:src.index('\ndef img')]); exec(src[src.index('def img'):src.index('rows = []')])
H = {(q['run'], int(q['serial']), int(q['rep']), q['tag']): q['sha'] for q in [*csv.DictReader(open(V/'files.csv')), *csv.DictReader(open(V.parent/'r5/files.csv'))]}; S = sorted({k[1] for k in H})
D = defaultdict(list)
for q in csv.DictReader(open(M/'obs4-W/draws.csv')):
    if q['rep'] == '0': D[int(q['serial']), int(q['page'])].append((int(q['first_index'])//3, int(q['end_index'])//3))
CITY, TERR = 3720158, 1318380; MISS = 0x80000000; fl = lambda a: a.view('<f4'); T = Counter(); bad = Counter(); per = {}; frames = 0; mats = Counter()
for s in S:
    seen = {}
    for k in range(4): seen.setdefault(tuple(H['obs4-W', s, k, t] for t in 'abcde'), k)
    refc = {H['obs3-C', s, k, 'a'] for k in range(4)}; bad['C receiver differs between reps'] += len(refc) != 1; ca = img('obs3-C', s, 0, 'a')[..., 0]
    bad['C nonzero beyond key'] += int(img('obs3-C', s, 0, 'a')[..., 1:].any())+sum(int(img('obs3-C', s, 0, t).any()) for t in 'bcde')
    for n, k in enumerate(seen.values()):
        frames += 1; a, b, c, d, e = (img('obs4-W', s, k, t) for t in 'abcde'); key = a[..., 0]; g = key >> 31 == 1; on = key != 0; page = key >> 19 & 31; tri = key & 0x7ffff; mat = key >> 24 & 127
        bad['W/C receiver differs'] += int(((key & 0x7fffffff) != ca).sum()); bad['C glass bit'] += int((ca >> 31).any())
        bad['mat 127'] += int((on & (mat == 127)).sum()); bad['page range'] += int((on & ((page < 1) | (page > 22))).sum()); bad['glass bit vs material'] += int((g != (on & np.isin(mat, (32, 37, 63)))).sum())
        ok = np.zeros_like(on)
        for p in np.unique(page[on]):
            m = on & (page == p); t = tri[m]; hit = np.zeros(len(t), bool)
            for lo, hi in D[s, int(p)]: hit |= (t >= lo) & (t < hi)
            ok[m] = hit
        bad['triangle outside drawn range'] += int((on & ~ok).sum()); rest = a[..., 1:].any(2) | b.any(2) | c.any(2) | d.any(2) | e.any(2); bad['record without glass'] += int((rest & ~g).sum())
        q = a[..., 1] != 0; first, order, ter, fd = (c[..., i] for i in range(4)); od, ex = d[..., 0], d[..., 1]; td = e[..., 0]; hit = q & (first != MISS)
        bad['query without glass'] += int((q & ~g).sum()); bad['miss disagreement'] += int((q & ((first == MISS) != (order == MISS))).sum()); bad['miss with distance'] += int((q & (first == MISS) & ((fd | od) != 0)).sum())
        oi = (order & 0x3fffffff).astype(np.int64)-1; fi = first.astype(np.int64)-1; bad['city index range'] += int((hit & ((fi < 0) | (fi >= CITY) | (oi < 0) | (oi >= CITY))).sum())
        F, O, Bd = fl(fd), fl(od), fl(a[..., 1]); bad['ordered farther than first'] += int((hit & (O > F)).sum()); bad['same distance, higher index'] += int((hit & (O == F) & (oi > fi)).sum()); bad['first beyond bound or under 0.11'] += int((hit & ((F > Bd) | (F < .11))).sum()); bad['ordered below window'] += int((hit & (O < F-.0021)).sum())
        L = np.sqrt((fl(b)[..., 1:]**2).sum(2)); bad['direction not unit'] += int((q & (np.abs(L-1) > 1e-5)).sum()); bad['nonfinite'] += int((g & ~(np.isfinite(fl(a)[..., 1:]).all(2) & np.isfinite(fl(b)).all(2) & np.isfinite(fl(ex)) & np.isfinite(fl(td)))).sum())
        th = (ter != 0) & (ter != MISS); ti = (ter & 0x3fffffff).astype(np.int64)-1; TD = fl(td); bad['terrain index range'] += int((th & ((ti < 0) | (ti >= TERR))).sum()); bad['terrain hit not taken'] += int((th & (ter >> 30 & 1 == 0)).sum()); bad['terrain under 6 m'] += int((th & (TD < 6)).sum()); tk = order >> 30 & 1 == 1; bad['terrain beyond accepted city'] += int((th & tk & (TD > O)).sum()); bad['exposure outside 0..1.5'] += int((g & ((fl(ex) < 0) | (fl(ex) > 1.5))).sum())
        if n == 0:
            T += Counter(facade=int(on.sum()), glass=int(g.sum()), query=int(q.sum()), city_hit=int(hit.sum()), city_taken=int(tk.sum()), city_rejected_by_material=int((hit & ~tk).sum()), reordered=int((hit & (fi != oi)).sum()), reordered_distance_same=int((hit & (fi != oi) & (F == O)).sum()), terrain_query=int((ter != 0).sum()), terrain_hit=int(th.sum()), glass_without_query=int((g & ~q).sum())); per[s] = dict(facade=int(on.sum()), glass=int(g.sum()), query=int(q.sum()))
            for m, v in zip(*np.unique(mat[on], return_counts=True)): mats[int(m)] += int(v)
out = dict(frames=frames, bad=dict(bad), totals_first_variant=dict(T), per_serial=per, materials=dict(mats)); (V/'valid.json').write_text(json.dumps(out, indent=1)); print(json.dumps(out))
