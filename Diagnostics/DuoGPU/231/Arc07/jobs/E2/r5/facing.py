"""Pack header and geometric normal of the facade triangle under each W ray change, against the two recovered shading normals."""
import json, math, zlib
from pathlib import Path
import numpy as np
V = Path(__file__).resolve().parent; G = Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/work/f230/graphics/assets'); ev = json.load(open(V/'events.json')); N = json.load(open(V/'normals.json'))['normals']; T = []; head = []
for a, d in (('150','01'),('150','02'),('152','03'),('152','04'),('150','05'),('152','06'),('150','07'),('154','08')):
    b = zlib.decompress((G/f'atlas{a}/{d}.z').read_bytes()); nf = int.from_bytes(b[8:12], 'little'); off = np.empty(nf, np.int64); at = 20
    for i in range(nf): off[i] = at; at += 6+12*b[at]+(12 if 24 <= b[at+2] <= 27 else 0)
    u = np.frombuffer(b, 'u1'); n = u[off]
    for c, ix in ((3, [[0, 1, 2]]), (4, [[0, 1, 2], [0, 2, 3]])):
        s = np.flatnonzero(n == c); q = u[(off[s]+6)[:, None]+np.arange(12*c)].copy().view('<f4').reshape(-1, c, 3)
        for t in ix: T.append(q[:, t]); head.append(u[off[s][:, None]+np.arange(6)])
T = np.concatenate(T); head = np.concatenate(head); lo, hi = T.min(1)-.15, T.max(1)+.15; out = []; w = {(e['serial'], p['x'], p['y']): p['w'] for e in ev if e['run'] == 'obs2-W' for p in e['points']}
for q in N:
    r = w[q['serial'], q['x'], q['y']]; P = np.array([r['sx'], r['sy'], r['sz']])-.11*np.array(q['n_ref']); k = np.flatnonzero(((P >= lo) & (P <= hi)).all(1)); best = []
    for j in k:
        a, b, c = T[j].astype(float); n = np.cross(b-a, c-a); L = np.linalg.norm(n)
        if L == 0: continue
        n /= L; h = abs((P-a)@n); side = min(np.cross(e, P-o)@n/np.linalg.norm(e) for o, e in ((a, b-a), (b, c-b), (c, a-c))); best.append((h+max(0, -side), side, j, n))
    miss, side, j, n = min(best, key=lambda z: (round(z[0], 3), -z[1])); n = n if n@np.array(q['n_ref']) > 0 else -n; ang = lambda v: math.degrees(math.acos(min(1, float(n@(np.array(v)/np.linalg.norm(v)))))); out.append(dict(serial=q['serial'], x=q['x'], y=q['y'], pack_header=head[j].tolist(), plane=n.round(7).tolist(), miss_m=round(float(miss), 4), inside_edge_m=round(float(side), 3), ref_off_plane_deg=ang(q['n_ref']), odd_off_plane_deg=ang(q['n_odd']), ref_to_odd_deg=q['angle_deg'])); print(out[-1])
(V/'facing.json').write_text(json.dumps(out, indent=1))
