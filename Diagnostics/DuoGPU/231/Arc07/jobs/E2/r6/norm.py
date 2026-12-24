"""E2 round 6. One process, every raw file read once, serial by serial. Layout taken from the tail of tools/norm6/witness.metal:
a = key, local.xyz | b = dx.xyz, dy.x | c = dy.y, dy.z, n.x, n.y | d = n.z, footprint | e = paint.w. Key bit 31 = derivative-normal branch."""
import csv, hashlib, json, math, sys, time
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path
import numpy as np
np.seterr(all='ignore'); V = Path(__file__).resolve().parent; M = V.parents[2]/'maclab'; SMOKE = sys.argv[1:] == ['smoke']; OUT = V/'tmp' if SMOKE else V
RUNS = ('n601-F', 'n602-N', 'n603-C') if SMOKE else ('n61-F', 'n62-N', 'n63-C', 'n64-N'); REPS = 1 if SMOKE else 4
S = [322, 558, 610] if SMOKE else [211,296,314,317,318,322,325,333,490,523,524,530,534,545,550,558,565,575,610]
INP = 'globals rev tiles traffic fine cloud shadow leaves'.split(); PIX = ['main', 'post', 'planar', 'mainZ', 'planarZ']; AUX = list('abcde'); kind = lambda r: r[-1]
FMT = dict(post=('u1', 4, 1536), main=('u1', 4, 1536), planar=('u1', 4, 768), a=('<u4', 4, 1536), b=('<u4', 4, 1536), c=('<u4', 4, 1536), d=('<u4', 2, 1536), e=('<u4', 1, 1536), mainZ=('<u4', 1, 1536), planarZ=('<u4', 1, 768))
F = 'key lx ly lz dxx dxy dxz dyx dyy dyz nx ny nz footprint paintW'.split(); GROUP = dict(key_low31=[0], branch_bit=[0], local=[1, 2, 3], dx=[4, 5, 6], dy=[7, 8, 9], n=[10, 11, 12], footprint=[13], paintW=[14])
def rec(z): return np.concatenate([z[t] for t in AUX], 2)           # H x W x 15
def fields(u, v):                                                     # masks per group for two 15-word images
    x = u ^ v; m = {g: (x[..., i] != 0).any(-1) for g, i in GROUP.items() if g not in ('key_low31', 'branch_bit')}
    m['key_low31'] = (x[..., 0] & 0x7fffffff) != 0; m['branch_bit'] = (x[..., 0] >> 31) != 0; return {g: m[g] for g in GROUP}
f32 = lambda u: float(np.array([u], '<u4').view('<f4')[0]); o32 = lambda u: int(u) if int(u) < 2**31 else 2**31-int(u)
def selftest():
    u = np.zeros((4, 4, 15), '<u4'); u[..., 0] = 1 << 31 | 32 << 24 | 7 << 19 | 5; ok = []
    for w in range(15):
        v = u.copy(); v[1, 2, w] ^= 1; m = fields(u, v); hit = [g for g in m if m[g].any()]; ok.append(hit == [next(g for g, i in GROUP.items() if w in i)] and sum(int(k.sum()) for k in m.values()) == 1)
    v = u.copy(); v[0, 0, 0] ^= 1 << 31; m = fields(u, v); ok.append([g for g in m if m[g].any()] == ['branch_bit']); ok.append(not any(k.any() for k in fields(u, u.copy()).values()))
    b = np.array([[127 << 24 | 1 << 19, 32 << 24, 32 << 24 | 23 << 19, 32 << 24 | 7 << 19 | 1]], '<u4'); ok.append(badkey(b).tolist() == [[True, True, True, False]]); z = np.array([0x7f800000, 0x7fc00000, 0x3f800000], '<u4').view('<f4'); ok.append(np.isfinite(z).tolist() == [False, False, True]); return all(ok), len(ok)
def badkey(k): p, m = k >> 19 & 31, k >> 24 & 127; return (k != 0) & ((p < 1) | (p > 22) | (m == 127))
def valid(r, s, k, z):                                                # record-level constraints on one aux variant
    a = z['a'][..., 0]; on = a != 0; q = Counter(images=1, facade=int(on.sum())); q['bad key'] = int(badkey(a).sum()); tri = a & 0x7ffff; page = a >> 19 & 31; ok = np.zeros_like(on)
    for p in np.unique(page[on]):
        m = on & (page == p); t = tri[m]; h = np.zeros(len(t), bool)
        for lo, hi in DR.get((s, int(p)), []): h |= (t >= lo) & (t < hi)
        ok[m] = h
    q['bad triangle not drawn'] = int((on & ~ok).sum())
    if kind(r) == 'C': q['bad C word beyond key'] = int((z['a'][..., 1:] != 0).sum())+sum(int((z[t] != 0).sum()) for t in 'bcde'); q['bad C high bit'] = int((a >> 31).sum()); return q
    R = rec(z); q['bad record off facade'] = int((R[~on][:, 1:] != 0).any(1).sum()); f = R.view('<f4'); q['bad non-finite'] = int((~np.isfinite(f[on][:, 1:])).any(1).sum()); q['bad material vs paintW'] = int((np.rint(f[..., 14][on]) != (a[on] >> 24 & 127)).sum()); q['paintW not integral'] = int((f[..., 14][on] != np.rint(f[..., 14][on])).sum())
    d = on & (a >> 31 == 1); q['derivative branch'] = int(d.sum()); X, Y, n = (R[d][:, i].view('<f4').astype(float) for i in (slice(4, 7), slice(7, 10), slice(10, 13))); X, Y, n = np.ascontiguousarray(X), np.ascontiguousarray(Y), np.ascontiguousarray(n)
    c = np.cross(Y, X); L = np.linalg.norm(c, axis=1); g = L > 1e-9; c = c[g]/L[g, None]; dot = (c*n[g]).sum(1); err = np.linalg.norm(np.where(dot[:, None] < 0, -c, c)-n[g], axis=1); q['degenerate cross'] = int((~g).sum()); q['normal flipped'] = int((dot < 0).sum()); q['bad normal off cross >1e-5'] = int((err > 1e-5).sum()); EX['normal vs cross, max'] = max(EX['normal vs cross, max'], float(err.max(initial=0)))
    P = f[d][:, 1:4].astype(float); rel = np.einsum('ij,ij->i', n, P); q['bad normal facing away (camera-relative local)'] = int((rel > 1e-3).sum()) if len(P) else 0
    XX, YY = f[on][:, 4:7].astype(float), f[on][:, 7:10].astype(float); w = np.maximum(.01, np.linalg.norm(np.abs(XX)+np.abs(YY), axis=1)); e = np.abs(w-f[on][:, 13])/w; q['bad footprint vs |dx|+|dy| >1e-5'] = int((e > 1e-5).sum()); EX['footprint vs fwidth, max rel'] = max(EX['footprint vs fwidth, max rel'], float(e.max(initial=0))); nl = np.abs(np.linalg.norm(f[on][:, 10:13].astype(float), axis=1)-1); q['bad normal length >1e-5'] = int((nl > 1e-5).sum()); return q
def quads(k): h = (k[:1080] & 0x7fffffff).reshape(540, 2, 768, 2).transpose(0, 2, 1, 3).reshape(540, 768, 4); return h
def neighbour(R, y, x):                                               # recorded derivative against differences of the VISIBLE quad neighbours, in 1e-6 m
    y0, x0 = y//2*2, x//2*2; P = R[y0:y0+2, x0:x0+2, 1:4].view('<f4').astype(float); K = R[y0:y0+2, x0:x0+2, 0] & 0x7fffffff; o = {}
    dx, dy = R[y, x, 4:7].view('<f4').astype(float), R[y, x, 7:10].view('<f4').astype(float); 
    if (K[y-y0] != 0).all(): o['dx_same_triangle'] = bool(K[y-y0, 0] == K[y-y0, 1]); o['dx_gap'] = float(np.abs(P[y-y0, 1]-P[y-y0, 0]-dx).max())
    if (K[:, x-x0] != 0).all(): o['dy_same_triangle'] = bool(K[0, x-x0] == K[1, x-x0]); o['dy_gap'] = float(min(np.abs(P[1, x-x0]-P[0, x-x0]-dy).max(), np.abs(P[1, x-x0]-P[0, x-x0]+dy).max()))
    return o
EX = Counter({'normal vs cross, max': 0., 'footprint vs fwidth, max rel': 0.}); t0 = time.time(); st = selftest(); assert st[0], st
log = {}; bad = []; DR = defaultdict(list); meta = {}
for r in RUNS:
    for q in csv.DictReader(open(M/r/'inputs.csv')): log[r, int(q['serial']), int(q['rep']), q['tag']] = (q['sha'], int(q['rowbytes'])*int(q['rows']))
    ob = list(csv.DictReader(open(M/r/'observed.csv'))); wi = list(csv.DictReader(open(M/r/'witness.csv'))); drop = ('cpu_ms', 'gpu_start', 'gpu_end', 'gpu_ms')
    meta[r] = dict(state=hashlib.sha256(json.dumps([[v for n, v in q.items() if n not in drop] for q in ob]).encode()).hexdigest()[:16], order=[(int(q['serial']), int(q['rep'])) for q in ob] == [(s, k) for s in S for k in range(REPS)], pose_same_in_group=all(len({(q['t'], q['eye_x'], q['eye_y'], q['eye_z'], q['px'], q['py'], q['pz'], q['sha'], q['rt'], q['planar']) for q in ob if int(q['serial']) == s}) == 1 for s in S), upload_reps=dict(Counter(q['rep'] for q in ob if q['uploads'] != '0')), applied=[int(q['applied']) for q in wi] == ([0]*len(wi) if kind(r) == 'F' else list(range(1, len(wi)+1))), source=sorted({(q['kind'], q['source'][:16], q['fragment']) for q in wi}), files={n: hashlib.sha256((M/r/n).read_bytes()).hexdigest()[:16] for n in ('fixed.txt', 'draws.csv', 'routes.csv', 'platform.txt')})
dd = defaultdict(list)
for q in csv.DictReader(open(M/RUNS[1]/'draws.csv')): dd[int(q['serial']), int(q['rep'])].append((int(q['page']), int(q['first_index'])//3, int(q['end_index'])//3))
draw_same = all(dd[s, k] == dd[s, 0] for s in S for k in range(REPS))
for s in S:
    for p, lo, hi in dd[s, 0]: DR[s, p].append((lo, hi))
combos = [(r, r, a, b) for r in RUNS for a, b in combinations(range(REPS), 2)]+[(p, q, k, k) for p, q in combinations(RUNS, 2) for k in range(REPS)]
frows = []; prow = []; det = []; VAL = {r: Counter() for r in RUNS}; tot = defaultdict(Counter); modal = {}; ccmp = Counter(); quad = {}; rect = {}; nb = defaultdict(list); summary = []; nfile = nbyte = 0; used = set(); coords = defaultdict(set)
for s in S:
    keep = {}; H = {}                                                 # keep[tag, sha] = array, one copy per distinct content
    for r in RUNS:
        for k in range(REPS):
            for t in ['post', 'main', 'planar']+INP+['mainZ', 'planarZ']+(AUX if kind(r) != 'F' else []):
                p = M/r/(f'{s}-{k:04}.bgra' if t == 'post' else f'{t}/{s}-{k:04}.bgra' if t in ('main', 'planar') else f'data/{s}-{k:04}-{t}.bin'); b = p.read_bytes(); h = hashlib.sha256(b).hexdigest(); used.add(p); nfile += 1; nbyte += len(b); H[r, k, t] = h; frows.append((r, s, k, t, len(b), h))
                if (r, s, k, t) in log:
                    if log[r, s, k, t] != (h, len(b)): bad.append((r, s, k, t, 'digest or size'))
                elif t not in ('post', 'main', 'planar'): bad.append((r, s, k, t, 'not logged'))
                if t in FMT and (t, h) not in keep:
                    dt, c, w = FMT[t]; keep[t, h] = np.frombuffer(b, dt).reshape(-1, w, c)
    Z = lambda r, k: {t: keep[t, H[r, k, t]] for t in AUX}; sig = lambda r, k: tuple(H[r, k, t] for t in AUX); done = {}; RC = {}
    for r in RUNS:
        if kind(r) == 'F': continue
        for k in range(REPS):
            g = (kind(r), sig(r, k))
            if g not in done: done[g] = valid(r, s, k, Z(r, k)); 
            VAL[r] += done[g]
            if kind(r) == 'N' and g[1] not in RC: RC[g[1]] = rec(Z(r, k))
    cache = {}
    def same(t, x, y):
        if x == y: return None
        if (t, x, y) not in cache: cache[t, x, y] = (keep[t, x] != keep[t, y]).any(2)
        return cache[t, x, y]
    fc = {}
    for ra, rb, a, b in combos:
        row = dict(left=ra, right=rb, serial=s, rep_a=a, rep_b=b); arm = kind(ra)+kind(rb) if ra != rb else 'within '+ra; arm = arm if ra == rb else f'{ra} / {rb}'; tot[arm]['pairs'] += 1
        for t in INP: row[t] = int(H[ra, a, t] != H[rb, b, t]); tot[arm][t] += row[t]
        for t in PIX: m = same(t, H[ra, a, t], H[rb, b, t]); row[t] = 0 if m is None else int(m.sum()); tot[arm][t] += row[t] > 0
        ks = kind(ra)+kind(rb)
        if ks == 'NN':
            u, v = sig(ra, a), sig(rb, b)
            if (u, v) not in fc: fc[u, v] = None if u == v else fields(RC[u], RC[v])
            m = fc[u, v]; um = np.zeros((1081, 1536), bool)
            for g in GROUP: row[g] = 0 if m is None else int(m[g].sum()); tot[arm][g] += row[g] > 0
            if m: um = np.logical_or.reduce(list(m.values()))
            cm = same('main', H[ra, a, 'main'], H[rb, b, 'main']); row['record_any'] = int(um.sum()); row['colour_and_record'] = 0 if cm is None else int((cm & um).sum()); tot[arm]['record_any'] += row['record_any'] > 0; tot[arm]['colour_and_record'] += row['colour_and_record'] > 0
        elif 'F' not in ks:
            x, y = keep['a', H[ra, a, 'a']][..., 0] & 0x7fffffff, keep['a', H[rb, b, 'a']][..., 0] & 0x7fffffff; row['key_low31'] = int((x != y).sum()); tot[arm]['key_low31'] += row['key_low31'] > 0
        prow.append(row)
    md = {t: Counter(H[r, k, t] for r in RUNS for k in range(REPS) if (r, k, t) in H and not (t in AUX and kind(r) != 'N')).most_common() for t in PIX+AUX}; base = {t: md[t][0][0] for t in md}; B = rec({t: keep[t, base[t]] for t in AUX}); MB = keep['main', base['main']]; ZB = keep['mainZ', base['mainZ']][..., 0].view('<f4'); h = quads(B[..., 0]); mix = (h != h[..., :1]).any(2) & (h != 0).any(2); one = (h == h[..., :1]).all(2) & (h[..., 0] != 0); modal[s] = {t: [c for _, c in md[t]] for t in md if len(md[t]) > 1}
    if s == 558: 
        for nm, pr in (('79480/79481', (79480, 79481)), ('79464/79465', (79464, 79465))): m = np.isin(B[..., 0] & 0x7ffffff & 0xffffff, [7 << 19 | t for t in pr]); rect[nm] = dict(pixels=int(m.sum()), box=[int(v) for v in (np.nonzero(m)[1].min(), np.nonzero(m)[0].min(), np.nonzero(m)[1].max(), np.nonzero(m)[0].max())]) if m.any() else None; coords['rect'] |= {(int(x), int(y)) for y, x in zip(*np.nonzero(m))}
    for r in RUNS:
        for k in range(REPS):
            cm = same('main', H[r, k, 'main'], base['main']); pm = same('post', H[r, k, 'post'], base['post']); cm = np.zeros((1081, 1536), bool) if cm is None else cm; R = RC[sig(r, k)] if kind(r) == 'N' else None; m = fields(R, B) if R is not None and sig(r, k) != tuple(base[t] for t in AUX) else None; um = np.logical_or.reduce(list(m.values())) if m else np.zeros((1081, 1536), bool)
            if not cm.any() and not um.any() and pm is None: continue
            X = keep['main', H[r, k, 'main']]; post = 0 if pm is None else int(pm.sum()); peak = 0 if pm is None else int(np.abs(keep['post', H[r, k, 'post']].astype(int)-keep['post', base['post']].astype(int)).max()); e = dict(run=r, serial=s, rep=k, colour=int(cm.sum()), post=post, post_peak=peak, record=int(um.sum()) if R is not None else None, both=int((cm & um).sum()) if R is not None else None, fields={g: int(v.sum()) for g, v in m.items()} if m else ({} if R is not None else None), colour_also={g: int((v & cm).sum()) for g, v in m.items()} if m else None); allm = cm | um; Q = {(int(x)//2, int(y)//2) for y, x in zip(*np.nonzero(allm)) if y < 1080}; e.update(quads=len(Q), quads_mixed=sum(bool(mix[y, x]) for x, y in Q), quads_single=sum(bool(one[y, x]) for x, y in Q), last_row=int(allm[1080].sum())); summary.append(e)
            for y, x in zip(*np.nonzero(allm)):
                y, x = int(y), int(x); u = B[y, x]; q = dict(run=r, serial=s, rep=k, x=x, y=y, colour=bool(cm[y, x]), dRGB=(X[y, x].astype(int)-MB[y, x].astype(int))[[2, 1, 0]].tolist(), rgb_base=MB[y, x][[2, 1, 0]].tolist(), metres=round(.55/float(ZB[y, x]), 2) if ZB[y, x] > 0 else None, key=dict(page=int(u[0] >> 19 & 31), tri=int(u[0] & 0x7ffff), mat=int(u[0] >> 24 & 127), derivative=int(u[0] >> 31)) if u[0] else None, record=bool(um[y, x]) if R is not None else None)
                if y < 1080: ids = h[y//2, x//2]; q['quad'] = [x//2, y//2]; q['quad_kind'] = 'no facade' if not ids.any() else 'mixed' if mix[y//2, x//2] else 'single'; q['quad_tri'] = [f'p{int(c) >> 19 & 31}:{int(c) & 0x7ffff}@{int(c) >> 24 & 127}' if c else '-' for c in ids]
                else: q['quad_kind'] = 'last row'
                if R is not None and um[y, x]:
                    v = R[y, x]; q['groups'] = [g for g in GROUP if m[g][y, x]]; q['changed'] = {n: dict(was=f'{int(u[i]):08x}', now=f'{int(v[i]):08x}', **({} if i == 0 else dict(ulp=o32(v[i])-o32(u[i]), delta=f32(v[i])-f32(u[i])))) for i, n in enumerate(F) if u[i] != v[i]}; na, nb_ = u[10:13].view('<f4').astype(float), v[10:13].view('<f4').astype(float); q['normal_turn_deg'] = math.degrees(np.linalg.norm(na-nb_)); q['visible_neighbour_was'] = neighbour(B, y, x); q['visible_neighbour_now'] = neighbour(R, y, x)
                det.append(q); coords['colour' if q['colour'] else 'record only'].add((s, x, y)); 
                if q['colour']: coords['colour '+kind(r)].add((s, x, y))
                if q['record']: coords['record'].add((s, x, y)); 
                if q['colour'] and q['record']: coords['both'].add((s, x, y))
    quad[s] = dict(mixed=int(mix.sum()), single=int(one.sum()), last_row_facade=int((B[1080, :, 0] != 0).sum()))
    # reference: recorded derivative vs visible difference on a sparse sample of single and mixed quads
    rng = np.random.default_rng(s)
    for nm, mm in (('single', one), ('mixed', mix)):
        yy, xx = np.nonzero(mm)
        for i in rng.choice(len(yy), min(150, len(yy)), replace=False) if len(yy) else []:
            if B[yy[i]*2, xx[i]*2, 0]: o = neighbour(B, int(yy[i])*2, int(xx[i])*2); [nb[f"{nm} {ax} {'same' if o[ax+'_same_triangle'] else 'other'} triangle"].append(o[ax+'_gap']) for ax in ('dx', 'dy') if ax+'_gap' in o]
    del keep, cache, RC, fc
for r in RUNS:
    have = {p for p in (M/r).rglob('*') if p.is_file() and p.suffix in ('.bin', '.bgra')}
    if have != {p for p in used if p.is_relative_to(M/r)}: bad.append((r, 'file set'))
if len(log) != sum(x[3] not in ('post', 'main', 'planar') for x in frows): bad.append(('log size', len(log)))
out = dict(selftest=st[1], files=nfile, bytes=nbyte, seconds=round(time.time()-t0, 1), bad=bad, meta=meta, draws_same_every_rep=draw_same, pairs=len(prow), pair_table={k: dict(v) for k, v in tot.items()}, variants_per_serial=modal, validity={r: dict(v) for r, v in VAL.items() if kind(r) != 'F'}, extremes=dict(EX), quads=quad, rect558=rect, rect558_total=len(coords['rect']), unique_points={k: len(v) for k, v in coords.items() if k != 'rect'}, images=summary, derivative_vs_visible_difference={k: dict(n=len(v), median_m=float(np.median(v)), max_m=float(max(v))) for k, v in nb.items()})
(OUT/'result.json').write_text(json.dumps(out, indent=1)); (OUT/'points.json').write_text(json.dumps(det, indent=1))
with open(OUT/'pairs.csv', 'w') as f: c = 'left right serial rep_a rep_b'.split()+INP+PIX+list(GROUP)+['record_any', 'colour_and_record']; w = csv.DictWriter(f, c, restval='NA', lineterminator='\n'); w.writeheader(); w.writerows(prow)
with open(OUT/'files.csv', 'w') as f: w = csv.writer(f, lineterminator='\n'); w.writerow('run serial rep tag bytes sha'.split()); w.writerows(frows)
with open(OUT/'coords.csv', 'w') as f: w = csv.writer(f, lineterminator='\n'); w.writerow('class serial x y'.split()); [w.writerow((k, *c)) for k in sorted(coords) if k != 'rect' for c in sorted(coords[k])]
print(json.dumps(out))
