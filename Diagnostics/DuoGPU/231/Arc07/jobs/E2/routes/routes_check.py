"""E2 independent CPU recount of A1 (table A) and B2 (table B). Reads the frozen first drafts in frozen/.
Own pack decode, own cull from poses.csv, own segment search, own bind-sequence model of scene.rs:1768-1771."""
import csv, json, math, zlib, hashlib
from collections import defaultdict, Counter
from pathlib import Path
import numpy as np
np.seterr(all='ignore')   # Accelerate raises spurious matmul flags; finiteness is asserted
E = Path(__file__).resolve().parent; Z = E/'frozen'
O = Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406'); D1 = O/'jobs/D1'; G = O/'work/f230/graphics/assets'
rd = lambda p: list(csv.DictReader(open(p, encoding='utf-8-sig')))
out = {}
# --- 1 packs: material histogram per archived tile, page flush and tile order rebuilt here
packs = [('150','01'),('150','02'),('152','03'),('152','04'),('150','05'),('152','06'),('150','07'),('154','08')]
tiles = defaultdict(list); hist = {}; page = 0; pts31 = []; p19 = None
for a, d in packs:
    b = zlib.decompress((G/f'atlas{a}/{d}.z').read_bytes()); assert b[:8] == b'KOVIK005'
    nf = int.from_bytes(b[8:12], 'little'); off = np.empty(nf, np.int64); at = 20
    for i in range(nf): off[i] = at; at += 6+12*b[at]+(12 if 24 <= b[at+2] <= 27 else 0)
    u = np.frombuffer(b, np.uint8); n, det, mat = u[off].astype(int), u[off+1].astype(int), u[off+2].astype(int)
    first = u[(off+6)[:, None]+np.arange(12)].copy().view('<f4').reshape(-1, 3)
    cum = np.cumsum(n); s = 0
    while s < nf:
        page += 1; base = cum[s-1] if s else 0
        e = min(int(np.searchsorted(cum, base+1_000_000))+1, nf); sl = slice(s, e)
        cx, cz = (np.floor(first[sl][:, k]/np.float32(448)).astype(int) for k in (0, 2))
        order = np.lexsort((cz, cx, det[sl])); key = np.c_[det[sl], cx, cz][order]; tri = (n[sl]-2)[order]; m = mat[sl][order]
        cut = np.r_[0, np.flatnonzero((key[1:] != key[:-1]).any(1))+1, len(order)]; ix = 0
        for x, y in zip(cut, cut[1:]):
            k = int(tri[x:y].sum())*3; h = np.bincount(m[x:y], weights=tri[x:y], minlength=128).astype(int)
            tiles[page].append((ix, ix+k)); hist[page, len(tiles[page])-1] = {j: int(c) for j, c in enumerate(h) if c}; ix += k
        if (mat[sl] == 31).any():
            fo = off[sl][order]; keep = np.repeat(np.arange(len(order)), tri); half = np.arange(len(keep))-np.repeat(np.cumsum(tri)-tri, tri)
            quad = np.zeros((len(order), 4, 3), np.float32)
            for c in (3, 4):
                q = np.flatnonzero(n[sl][order] == c); quad[q, :c] = u[(fo[q]+6)[:, None]+np.arange(12*c)].copy().view('<f4').reshape(-1, c, 3)
            idx = np.array([[0, 1, 2], [0, 2, 3]])[half]; p19 = (page, quad[keep[:, None], idx], m[keep])
        s = e
d1t = rd(D1/'tiles.csv'); a1t = rd(Z/'A1/tiles.csv'); b2t = rd(Z/'B2/tiles.csv')
flat = [(p, i, *r) for p in tiles for i, r in enumerate(tiles[p])]
span = lambda t: [(int(r['page']), int(r['tile']), int(r['first_index']), int(r['end_index'])) for r in t]
assert flat == span(d1t) == span(a1t) == span(b2t)
A = {(int(r['page']), int(r['tile'])): {int(x.split(':')[0]): int(x.split(':')[1]) for x in r['materials'].split('|')} for r in a1t}
B = {(int(r['page']), int(r['tile'])): sorted(map(int, r['materials'].split())) for r in b2t}
out['packs'] = dict(pages=page, tiles=len(flat), triangles=sum(e-s for *_, s, e in flat)//3, a1_hist_equal=A == hist, b2_sets_equal=B == {k: sorted(v) for k, v in hist.items()},
    tri31={f'{k}': v[31] for k, v in hist.items() if 31 in v})
np.savez(E/'tmp/p19.npz', tri=p19[1], mat=p19[2], page=p19[0])
# --- 2 cull from poses.csv (eye and target to 1 mm, range from the eye as scene.rs:1152,1214), compare every parent
pose = {int(r[0]): (float(r[1]), int(r[2]), np.array(list(map(float, r[3:6]))), np.array(list(map(float, r[6:9])))) for r in csv.reader(open(D1/'poses.csv'))}
par = defaultdict(list)
for r in rd(D1/'parent.csv'): par[int(r['serial'])].append((int(r['page']), int(r['first_index']), int(r['end_index'])))
C = np.array([[float(r[k]) for k in ('cx', 'cy', 'cz')] for r in d1t]); rad = np.array([float(r['radius']) for r in d1t]); reach = np.array([float(r['reach']) for r in d1t])
bad = {}; margin = []
for s, (t, shot, p, eye) in pose.items():
    f = (p-eye)/np.linalg.norm(p-eye); r = np.cross(f, [0, 1, 0]); r /= np.linalg.norm(r); up = np.cross(r, f)
    q = 1/math.tan(math.radians(39)/2); asp = 2853/2007; v = C-eye; z = v@f; x = v@r*q/asp; y = v@up*q
    lx, ly = math.hypot(1, q/asp), math.hypot(1, q)
    assert np.isfinite(np.r_[x, y, z]).all()
    side = np.stack([(z+x)/lx, (z-x)/lx, (z+y)/ly, (z-y)/ly]).min(0)+rad
    dist = np.where(np.isinf(reach), np.inf, reach+rad-np.linalg.norm(C-eye, axis=1)); m = np.minimum(side, dist); on = m >= 0
    runs = []
    for k in np.flatnonzero(on):
        pg, _, a, b = flat[k]
        if runs and runs[-1][0] == pg and runs[-1][2] == a: runs[-1][2] = b
        else: runs.append([pg, a, b])
    if [tuple(g) for g in runs] != par[s]:
        had = {k for k, (pg, _, a, b) in enumerate(flat) if any(pg == q and x <= a and b <= y for q, x, y in par[s])}
        bad[s] = [(flat[k][:2], round(float(m[k]), 4), round(float(z[k]))) for k in sorted(had ^ set(np.flatnonzero(on).tolist()))]
    margin.append(float(np.abs(m).min()))
d3 = {int(r['serial']): (int(r['f_tris']), int(r['f_draws'])) for r in rd(E.parent.parent/'D3/facade.csv')}
mine = {s: (sum(b-a for _, a, b in par[s])//3, len(par[s])) for s in range(691)}
out['parents'] = dict(poses=len(pose), empty=sum(not par[s] for s in pose), total=sum(len(par[s]) for s in pose), recull_mismatch=bad, min_margin_m=min(margin), d3_disagree=[s for s in mine if mine[s] != d3[s]])
# --- 3 labels
pages = range(1, 23)
tag = lambda ls: next(iter(set(ls))) if len(set(ls)) == 1 and set(ls) <= {'O', 'M'} else 'F'
acc = defaultdict(Counter); pos = {}
for r in rd(Z/'A1/sources.csv'):
    k = (int(r['page']), int(r['tile'])); a, b = int(r['first_index']), int(r['end_index'])
    assert a == pos.get(k, tiles[k[0]][k[1]][0]) and b > a; pos[k] = b; acc[k][r['style']] += (b-a)//3
assert all(pos[p, i] == tiles[p][i][1] for p, i, *_ in flat)
TA = {k: tag(v) for k, v in acc.items()}; TB = {k: 'F' if 31 in hist[k] else 'N01' for k in hist}
assert {(int(r['page']), int(r['tile'])): r['hint'] for r in a1t} == TA
PA = {p: tag([TA[p, i] for i in range(len(tiles[p]))]) for p in pages}; PB = {p: 'F' if any(TB[p, i] == 'F' for i in range(len(tiles[p]))) else 'N01' for p in pages}
assert {int(r['page']): r['hint'] for r in rd(Z/'A1/pages.csv')} == PA
styl = Counter()
for v in acc.values(): styl.update(v)
out['labels'] = dict(A=PA, B=PB, style_triangles=styl, A_with_31=[k for k in TA if TA[k] != 'F' and 31 in hist[k]])
# --- 4 best assignment, at most two changes: enumerate two boundaries, not a DP
start = {p: {a: i for i, (a, b) in enumerate(tiles[p])} for p in pages}; end = {p: {b: i for i, (a, b) in enumerate(tiles[p])} for p in pages}
width = {int(r['page']): int(r['width']) for r in rd(Z/'A1/pages.csv')}
def units(arm, lev, ps):
    T, P = (TA, PA) if arm == 'A1' else (TB, PB); o = []
    for i, (p, a, b) in enumerate(ps):
        ts = range(start[p][a], end[p][b]+1)
        if lev == 'L0': o.append((i, p, a, b, P[p], i == 0 or ps[i-1][0] != p, 0))
        elif lev == 'L1-0': o.append((i, p, a, b, tag([T[p, j] for j in ts]) if arm == 'A1' else ('F' if any(T[p, j] == 'F' for j in ts) else 'N01'), True, 0))
        else: o += [(i, p, *tiles[p][j], T[p, j], n == 0 or tiles[p][j][0]*width[p] % 4 == 0, int(n > 0)) for n, j in enumerate(ts)]
    return o
def best(us, cap):
    N = len(us)
    if not N: return 0
    w = np.array([(u[3]-u[2])//3 for u in us], np.int64); lab = np.array([u[4] for u in us]); qs = sorted(set(lab)-{'F'})
    g = {q: np.r_[0, np.cumsum(np.where(lab == q, w, 0))] for q in qs}; g['F'] = np.zeros(N+1, np.int64)
    # inner boundary j splits before unit j
    J = [j for j in range(1, N) if us[j][5] and us[j][6] <= cap]; c = np.array([us[j][6] for j in J], int); J = np.array(J, int)
    b = max(int(x[N]) for x in g.values())
    if not len(J): return b
    # a segment may only specialise units carrying its label, so prefix gain is exact when others fall back to F: require purity
    pure = {q: np.r_[0, np.cumsum(lab != q)] for q in qs}
    INF = -10**15
    def seg(i, j):          # best value of one uniform run [i,j)
        v = np.zeros(np.broadcast(i, j).shape, np.int64)
        for q in qs: v = np.maximum(v, np.where(pure[q][j]-pure[q][i] == 0, g[q][j]-g[q][i], 0))
        return v
    zero = np.zeros(1, int); NN = np.array([N])
    b = int(max(seg(zero, NN)[0], (seg(zero, J)+seg(J, NN)).max()))
    i, j = J[:, None], J[None, :]; ok = (i < j) & (c[:, None]+c[None, :] <= cap)
    if ok.any(): b = max(b, int(np.where(ok, seg(zero, i)+seg(i, j)+seg(j, NN), INF).max()))
    return b
win = lambda s: ['static'] if not s else ['all690']+([f'shot{s}'] if pose[s][1] and s in (325, 565) else [] if pose[s][1] else [k for k, a, b in (('route', 0, 99), ('old', 7.37, 9.6), ('east', 16.3, 17.3), ('low', 18.5, 19.5), ('away', 19.6, 20.6)) if a <= pose[s][0] < b])
routes = {}
for arm, f in (('A1', 'A1/routes.csv'), ('B2', 'B2/routes.csv')):
    q = routes[arm] = defaultdict(list)
    for r in rd(Z/f):
        assert r['route'] == 'F' and int(r['triangles'])*3 == int(r['end_index'])-int(r['first_index'])
        q[r['level'], int(r['serial'])].append((int(r['parent']), int(r['page']), int(r['first_index']), int(r['end_index']), r['hint']))
chg = lambda x: sum(a != b for a, b in zip(x, x[1:]))
agg = defaultdict(Counter); peak = Counter(); notopt = []; illegal = []; pagelab = defaultdict(lambda: defaultdict(set))
for arm in routes:
    P = PA if arm == 'A1' else PB
    for lev in ('L0', 'L1-0', 'L1-10'):
        for s in range(691):
            ps = par[s]; rt = routes[arm][lev, s]; us = units(arm, lev, ps); cap = len(ps)//10 if lev == 'L1-10' else 0
            lab = {(u[1], u[2]): u[4] for u in us}; at = {}
            for i, p, a, b, h in rt:                       # exact cover, order, eligibility
                ok = ps[i][0] == p and at.get(i, ps[i][1]) == a and all(h in ('F', lab[k]) for k in lab if k[0] == p and a <= k[1] < b); at[i] = b
                if not ok: illegal.append((arm, lev, s, i))
                if lev == 'L0': pagelab[arm][p].add(h)
            assert [at[i] for i in range(len(ps))] == [b for *_, b in ps] and [r[0] for r in rt] == sorted(r[0] for r in rt)
            hint = sum(r[3]-r[2] for r in rt if r[4] != 'F')//3; c = chg([r[4] for r in rt]); cut = len(rt)-len(ps)
            if hint != best(us, cap) or c > 2 or cut > cap: notopt.append((arm, lev, s, hint, best(us, cap), c, cut))
            for w in win(s):
                k = (arm, lev, w); agg[k].update(frames=1, empty=int(not ps), parents=len(ps), tri=sum(b-a for _, a, b in ps)//3, hint=hint, changes=c, frames_changed=int(c > 0), cuts=cut, raw=sum((u[3]-u[2])//3 for u in us if u[4] != 'F'))
                peak[k] = max(peak[k], c)
                if lev == 'L0':
                    full = [P[p] for p in pages]; dr = [r[4] for r in rt]
                    lab_now = {r[1]: r[4] for r in rt}
                    planF = [lab_now.get(p, 'F') for p in pages]        # empty pages set F
                    planS = [lab_now.get(p, P[p]) for p in pages]       # empty pages keep their static label
                    eff = [P[p] if (arm, p) != ('A1', 5) else 'F' for p in pages]     # A1 never keeps page 5: see page_frames
                    agg[k].update(sets=22, set_effective=chg(eff), set_static=chg(full), set_emptyF=chg(planF), set_emptyStatic=chg(planS), raw_draw_changes=chg([P[p] for p, *_ in ps]), pages_drawn=len({p for p, *_ in ps}))
cmpv = {(r['arm'], r['level'], r['window']): r for r in rd(Z/'A1/compare.csv')}; bs = {('B2', r['level'], r['window']): r for r in rd(Z/'B2/summary.csv')}; as_ = {('A1', r['level'], r['window']): r for r in rd(Z/'A1/summary.csv')}
diff = []
for k, v in agg.items():
    for name, src in (('compare', cmpv[k]), ('summary', (as_ if k[0] == 'A1' else bs)[k])):
        for f, m in (('frames', v['frames']), ('empty_frames', v['empty']), ('parents', v['parents']), ('triangles', v['tri']), ('hint_triangles', v['hint']), ('hint_changes_max', peak[k]), ('frames_with_change', v['frames_changed']), ('extra_draws', v['cuts']), ('hint_changes_total', v['changes']), ('raw_eligible_triangles', v['raw'])):
            if f in src and int(src[f]) != m: diff.append((name, *k, f, src[f], m))
        if v['tri'] and abs(float(src['hint_pct'])-100*v['hint']/v['tri']) > 6e-6: diff.append((name, *k, 'pct'))
out['routes'] = dict(rows={a: sum(map(len, routes[a].values())) for a in routes}, illegal=illegal, not_optimal=notopt, summary_diff=diff,
    pages_flipping={a: {p: sorted(v) for p, v in pagelab[a].items() if len(v) > 1} for a in pagelab},
    first_order={a: [(PA if a == 'A1' else PB)[p] for p in pages] for a in routes})
flips = {a: {p: Counter() for p in pages} for a in routes}
for a in routes:
    for s in range(1, 691):
        for r in {(x[1], x[4]) for x in routes[a]['L0', s]}: flips[a][r[0]][r[1]] += 1
out['routes']['page_frames'] = {a: {p: dict(v) for p, v in flips[a].items() if set(v) != {'F'}} for a in routes}
with open(E/'recount.csv', 'w', newline='') as f:
    ks = ['frames', 'empty', 'parents', 'tri', 'hint', 'changes', 'frames_changed', 'cuts', 'raw', 'pages_drawn', 'raw_draw_changes', 'sets', 'set_effective', 'set_static', 'set_emptyF', 'set_emptyStatic']
    w = csv.writer(f, lineterminator='\n'); w.writerow(['arm', 'level', 'window', 'pct', 'max_changes']+ks)
    for k, v in agg.items(): w.writerow([*k, round(100*v['hint']/v['tri'], 5) if v['tri'] else '', peak[k]]+[v[x] if x in v or k[1] == 'L0' or x in ks[:9] else '' for x in ks])
(E/'routes.json').write_text(json.dumps(out, indent=1, default=lambda x: dict(x) if isinstance(x, Counter) else str(x)))
print(json.dumps(out, indent=1, default=str)[:6000])
