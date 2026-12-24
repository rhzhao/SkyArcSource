"""What surface do the unstable main-colour pixels sit on? Pixel + stored depth -> world point -> nearest facade triangle and its material byte (own pack decode, own camera)."""
import csv, json, math, zlib
from collections import Counter
from pathlib import Path
import numpy as np
np.seterr(all='ignore'); V = Path(__file__).resolve().parent; D = V.parents[2]; M = D/'maclab'; G = Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/work/f230/graphics/assets'); rd = lambda p: list(csv.DictReader(open(p)))
src = (D/'jobs/E2/r3/phone.py').read_text(); ns = dict(np=np, math=math); exec(src[src.index('K = np.array('):src.index("tl = rd(D1")], ns)
T = []; mat = []
for a, d in (('150','01'),('150','02'),('152','03'),('152','04'),('150','05'),('152','06'),('150','07'),('154','08')):
    b = zlib.decompress((G/f'atlas{a}/{d}.z').read_bytes()); nf = int.from_bytes(b[8:12], 'little'); off = np.empty(nf, np.int64); at = 20
    for i in range(nf): off[i] = at; at += 6+12*b[at]+(12 if 24 <= b[at+2] <= 27 else 0)
    u = np.frombuffer(b, 'u1'); n = u[off]; m = u[off+2]
    for c, ix in ((3, [[0, 1, 2]]), (4, [[0, 1, 2], [0, 2, 3]])):
        s = np.flatnonzero(n == c); q = u[(off[s]+6)[:, None]+np.arange(12*c)].copy().view('<f4').reshape(-1, c, 3)
        for t in ix: T.append(q[:, t]); mat.append(m[s])
T = np.concatenate(T); mat = np.concatenate(mat); lo, hi = T.min(1)-.15, T.max(1)+.15
def point(s, x, y):
    z = np.frombuffer((M/f'i04/data/{s}-0000-mainZ.bin').read_bytes(), '<f4').reshape(1081, 1536)[y, x]; p, eye = ns['pose'](round((s-61)/30*100000)); f = (p-eye)/30.5; r = np.cross(f, [0, 1, 0]); r /= np.linalg.norm(r); up = np.cross(r, f); fy = 1/math.tan(math.radians(39)/2); fx = fy*2007/2853; dist = .55/float(z) if z > 0 else math.inf
    return eye+dist*(f+r*((x+.5)/1536*2-1)/fx+up*(1-(y+.5)/1081*2)/fy), dist
def near(P):
    k = np.flatnonzero(((P >= lo) & (P <= hi)).all(1)); 
    if not len(k): return None
    a, b, c = (T[k, j].astype(float) for j in range(3)); n = np.cross(b-a, c-a); L = np.linalg.norm(n, axis=1); g = L > 0; k, a, b, c, n = k[g], a[g], b[g], c[g], n[g]/L[g, None]; h = ((P-a)*n).sum(1); q = P-h[:, None]*n; side = np.stack([(np.cross(e, q-o)*n).sum(1)/np.maximum(np.linalg.norm(e, axis=1), 1e-9) for o, e in ((a, b-a), (b, c-b), (c, a-c))]).min(0); score = np.abs(h)+np.maximum(0, -side); j = int(score.argmin()); return int(mat[k[j]]), float(score[j])
L = [dict(src=f"{r['run']}/{r['rep']}", serial=int(r['serial']), x=int(r['x']), y=int(r['y'])) for r in rd(V/'points.csv') if r['layer'] == 'main']; import hashlib
W, H = 1536, 1081; A = lambda d, s, k=0: np.frombuffer((M/d/f'main/{s}-{k:04}.bgra').read_bytes(), 'u1').reshape(H, W, 4)
for d, ref in (('i03', 'xmotion01-F1'), ('i04', 'xmotion01-F1'), ('stage1-b', 'xmotion01-F1'), ('stage1-c', 'xmotion01-F1'), ('xmotion01-D', 'xmotion01-F1'), ('x550c-F1', 'xmotion01-F1'), ('x550c-F2', 'xmotion01-F1')):
    for s in [211, *range(289, 349), 490, *range(520, 580), 610]:
        if not (M/d/f'main/{s}-0000.bgra').exists(): continue
        ys, xs = np.nonzero((A(d, s) != A(ref, s)).any(2)); L += [dict(src=d, serial=s, x=int(x), y=int(y)) for y, x in zip(ys, xs)]
for q in L:
    P, dist = point(q['serial'], q['x'], q['y']); v = near(P); q.update(metres=round(dist, 1), material=v[0] if v and v[1] < .05 else 'not facade', miss_m=round(v[1], 4) if v else None)
# baseline: material share over a sparse grid on the same frames, four workers sharing the decoded arrays
def one(a):
    s, x, y = a; P, dist = point(s, x, y); v = near(P) if dist < 1e5 else None; return v[0] if v and v[1] < .05 else 'not facade'
from multiprocessing import get_context
ser = sorted({q['serial'] for q in L}); grid = [(s, x, y) for s in ser for y in range(60, 1081, 120) for x in range(50, 1536, 130)]
with get_context('fork').Pool(4) as p: base = Counter(p.map(one, grid, 16))
glass = {32, 37, 63}; tot = sum(base.values()); ev = {}
for q in L: ev.setdefault((q['src'], q['serial']), set()).add(q['material'])
out = dict(events={f'{a} {b}': sorted(map(str, v)) for (a, b), v in ev.items()}, points=len(L), by_material=dict(Counter(str(q['material']) for q in L)), by_source={s: dict(Counter(str(q['material']) for q in L if q['src'] == s)) for s in dict.fromkeys(q['src'] for q in L)}, grid_samples=tot, grid_share={str(k): round(v/tot, 4) for k, v in base.most_common()}, glass_grid_share=round(sum(base[k] for k in glass)/tot, 4), glass_points=sum(q['material'] in glass for q in L))
(V/'material.json').write_text(json.dumps(dict(out, rows=L), indent=1)); print(json.dumps(out))
for q in L: print(q)
