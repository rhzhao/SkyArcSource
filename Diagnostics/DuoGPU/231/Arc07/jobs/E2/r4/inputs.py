"""E2 recount of maclab i01..i04 (unmodified F, Mac, offscreen). Raw dumps only; analysis/inputs01 is compared at the end, never used as input. tools/inputs/analyze.py was not read."""
import csv, hashlib, json
from collections import Counter, defaultdict
from itertools import combinations
from multiprocessing import get_context
from pathlib import Path
import numpy as np
V = Path(__file__).resolve().parent; D = V.parents[2]; M = D/'maclab'; rd = lambda p: list(csv.DictReader(open(p))); sha = lambda b: hashlib.sha256(b).hexdigest(); LAY = dict(main=(1536, 1081), planar=(768, 541), post=(1536, 1081)); RUN = ('i01', 'i02', 'i03', 'i04')
path = lambda r, l, s, k: M/r/(f'{s}-{k:04}.bgra' if l == 'post' else f'{l}/{s}-{k:04}.bgra'); raw = lambda r, t, s, k: M/r/f'data/{s}-{k:04}-{t}.bin'
def img(r, l, s, k): w, h = LAY[l]; return np.frombuffer(path(r, l, s, k).read_bytes(), 'u1').reshape(h, w, 4)[..., [2, 1, 0, 3]].astype('i2')
def pts(a, b): d = b-a; ys, xs = np.nonzero(d.any(2)); return [[int(x), int(y), *map(int, d[y, x])] for y, x in zip(ys, xs)]
def Z(r, t, s, k): w = 1536 if t == 'mainZ' else 768; return np.frombuffer(raw(r, t, s, k).read_bytes(), '<f4').reshape(-1, w)
def load(a):
    r, s, k, tags = a; return (r, s, k), {**{l: sha(path(r, l, s, k).read_bytes()) for l in LAY}, **{t: sha(raw(r, t, s, k).read_bytes()) for t in tags}}
if __name__ == '__main__':
    inp = {r: rd(M/r/'inputs.csv') for r in RUN}; tag = defaultdict(list); ref = {}
    for r in RUN:
        for x in inp[r]: tag[r, int(x['serial']), int(x['rep'])].append(x['tag']); ref[r, int(x['serial']), int(x['rep']), x['tag']] = x
    with get_context('fork').Pool(4) as p: H = dict(p.map(load, [(*k, v) for k, v in tag.items()], 8))
    out = dict(frames={r: sum(k[0] == r for k in H) for r in RUN}, raw_vs_logged_sha_bad=sum(H[r, s, k][t] != x['sha'] for (r, s, k, t), x in ref.items()), dumps=len(ref), fixed_equal=len({(M/r/'fixed.txt').read_bytes() for r in RUN}) == 1, fixed_entries=[x.split('=')[0] for x in (M/'i01/fixed.txt').read_text().splitlines()])
    ob = {(r, int(x['serial']), int(x['rep'])): x for r in RUN for x in rd(M/r/'observed.csv')}; fresh = {k: ref[(*k, 'globals')]['shadow_refresh'] for k in H}
    out['uploads_or_refresh'] = {r: dict(by_rep={k: dict(uploads=sum(ob[r, s, k]['uploads'] != '0' for q, s, j in H if q == r and j == k), leaf_refresh=sum(fresh[r, s, k] == '1' for q, s, j in H if q == r and j == k), n=sum(q == r and j == k for q, s, j in H)) for k in sorted({j for q, s, j in H if q == r})}) for r in RUN}
    # A: repeats of one scene inside one process
    IN = ('globals', 'rev', 'tiles', 'traffic', 'fine', 'cloud', 'shadow', 'leaves'); same = []
    for r in ('i01', 'i02'):
        for s in sorted({x[1] for x in H if x[0] == r}):
            v = [H[r, s, k] for k in range(4)]; same.append(dict(run=r, serial=s, **{l: ''.join(chr(65+list(dict.fromkeys(q[l] for q in v)).index(x[l])) for x in v) for l in LAY}, inputs_identical=all(len({q[t] for q in v}) == 1 for t in IN), **({z: len({q[z] for q in v}) == 1 for z in ('mainZ', 'planarZ')} if r == 'i02' else {})))
    out['repeat_patterns'] = [x for x in same if len(set(x['main']+x['post']+x['planar'])) > 1]; out['repeat_groups'] = len(same); out['repeat_inputs_all_identical'] = all(x['inputs_identical'] for x in same); out['repeat_depth_all_identical'] = all(x['mainZ'] and x['planarZ'] for x in same if x['run'] == 'i02')
    # B: every readable field at one serial across all four runs
    cross = Counter(); bad = []
    for s in sorted({k[1] for k in H}):
        ks = [k for k in H if k[1] == s]
        for t in (*IN, 'mainZ', 'planarZ', *LAY):
            u = {H[k][t] for k in ks if t in H[k]}
            if len(u) > 1: cross[t] += 1; bad.append((s, t, len(u)))
    out['cross_run_serials_with_more_than_one_value'] = dict(cross); out['cross_run_detail'] = bad
    # C: consensus F and every deviating image, all older F runs included
    old = [d.name for d in sorted(M.iterdir()) if d.is_dir() and d.name in ('ff8-a', 'ff8-b', 'ff123-a', 'ff123-b', 'ff123-c', 'r2c-f', 'r2c-f2', 'stage1-a', 'stage1-b', 'stage1-c', 'xmotion01-F1', 'xmotion01-F2', 'xmotion01-F3', 'x550c-F1', 'x550c-F2')]
    pool = defaultdict(list); serials = {k[1] for k in H}
    for (r, s, k), v in H.items(): pool[s].append((r, k, v['post']))
    for d in old:
        for p in (M/d).glob('*.bgra'):
            s, k = p.stem.split('-')
            if int(s) in serials: pool[int(s)].append((d, int(k), sha(p.read_bytes())))
    var = []
    for s, v in sorted(pool.items()):
        c = Counter(x[2] for x in v); top = c.most_common(1)[0][0]; f = next(x for x in v if x[2] == top); base = img(f[0], 'post', s, f[1]) if (M/f[0]/f'{s}-{f[1]:04}.bgra').exists() else None
        for h, n in c.most_common()[1:]:
            w = [x for x in v if x[2] == h]; q = pts(base, img(w[0][0], 'post', s, w[0][1])); var.append(dict(serial=s, images=len(v), variant=h[:12], seen=n, where=[f'{x[0]}/{x[1]}' for x in w], points=len(q), peak=max(max(map(abs, p[2:])) for p in q), box=[min(p[0] for p in q), min(p[1] for p in q), max(p[0] for p in q), max(p[1] for p in q)]))
    out['F_post_variants'] = var; out['F_post_images'] = sum(map(len, pool.values()))
    # D: 322 and 558 in detail
    det = {}; rows = []
    for r, s in sorted({(x['run'], x['serial']) for x in out['repeat_patterns']}):
        cons = Counter(H[k]['main'] for k in H if k[1] == s).most_common(1)[0][0]; g = next(k for k in H if k[1] == s and H[k]['main'] == cons); o = []
        for k in range(4):
            a = pts(img(*(g[0], 'main', s, g[2])), img(r, 'main', s, k)); gp = next(q for q in H if q[1] == s and H[q]['post'] == Counter(H[x]['post'] for x in H if x[1] == s).most_common(1)[0][0]); b = pts(img(gp[0], 'post', s, gp[2]), img(r, 'post', s, k)); e = dict(rep=k, uploads=ob[r, s, k]['uploads'], leaf_refresh=fresh[r, s, k], main=a, post_points=len(b), post_peak=max((max(map(abs, p[2:])) for p in b), default=0))
            if a and b: e['post_max_distance_from_main'] = max(min(max(abs(x[0]-y[0]), abs(x[1]-y[1])) for y in a) for x in b)
            if a:
                z = Z('i02', 'mainZ', s, k if r == 'i02' else 0); m = img(r, 'main', s, k); e['depth_at_points'] = [dict(xy=p[:2], z=float(z[p[1], p[0]]), metres=round(.55/float(z[p[1], p[0]]), 2), neighbour_ratio=round(float(z[p[1]-1:p[1]+2, p[0]-1:p[0]+2].max()/max(z[p[1]-1:p[1]+2, p[0]-1:p[0]+2].min(), 1e-12)), 3)) for p in a]
            for l, q in (('main', a), ('post', b)): rows += [dict(run=r, serial=s, rep=k, layer=l, x=p[0], y=p[1], dR=p[2], dG=p[3], dB=p[4], dA=p[5]) for p in q]
            o.append(e)
        det[f'{r}/{s}'] = o
    out['detail'] = det
    with open(V/'points.csv', 'w', newline='') as f: w = csv.DictWriter(f, rows[0], lineterminator='\n'); w.writeheader(); w.writerows(rows)
    # E: against analysis/inputs01
    P = rd(D/'analysis/inputs01/pairs.csv'); miss = []
    for q in P:
        if q['kind'] in ('same-scene', 'stored-mini', 'stored-full'):
            a, b = ((*(q[k].split('_')[:1]), int(q['serial']), int(q[k].split('_')[1]) if '_' in q[k] else 0) for k in ('left', 'right'))
            for l in LAY:
                n = 0 if H[a][l] == H[b][l] else len(pts(img(a[0], l, a[1], a[2]), img(b[0], l, b[1], b[2])))
                if n != int(q[l]): miss.append((q['kind'], q['left'], q['right'], q['serial'], l, n, q[l]))
    out['pairs_csv'] = dict(kinds=dict(Counter(q['kind'] for q in P)), checked=sum(q['kind'] in ('same-scene', 'stored-mini', 'stored-full') for q in P), mismatch=miss[:10])
    (V/'inputs.json').write_text(json.dumps(out, indent=1)); print(json.dumps({k: v for k, v in out.items() if k != 'detail'})[:7000]); print(json.dumps(det)[:9000])
