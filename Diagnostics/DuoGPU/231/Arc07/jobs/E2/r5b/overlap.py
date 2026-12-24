"""558 against i02 and every older same-serial main image; changed quads vs all edge quads; same-ray test between obs2-W and obs4-W."""
import json, hashlib
import numpy as np
from collections import Counter
src = open('repeat.py').read(); exec(src[:src.index('# 190 pairs')]); exec(src[src.index('F = '):src.index('old = ')]); mode = lambda r, s, t: Counter(H[r, s, k, t] for k in range(4)).most_common(1)[0][0]
R = json.load(open(V/'repeat.json')); out = {}
def old(d, s, k, layer): p = M/d/(f'{s}-{k:04}.bgra' if layer == 'post' else f'main/{s}-{k:04}.bgra'); return np.frombuffer(p.read_bytes(), 'u1').reshape(1081, 1536, 4)
for layer in ('main', 'post'):
    a, b, base = img(N, 558, 3, layer), old('i02', 558, 3, layer), img(N, 558, 0, layer); assert (base == old('i02', 558, 0, layer)).all(); da, db = (a != base).any(2), (b != base).any(2); dif = (a != b).any(2)
    out[f'558 {layer}'] = dict(now=int(da.sum()), i02=int(db.sum()), both=int((da & db).sum()), same_value_where_both=int((da & db & ~dif).sum()), differ=[[int(x), int(y), a[y, x][[2, 1, 0]].tolist(), b[y, x][[2, 1, 0]].tolist(), base[y, x][[2, 1, 0]].tolist()] for y, x in zip(*np.nonzero(dif))])
# older main images at the serials with events here
runs = [p.name for p in sorted(M.iterdir()) if (p/'main').is_dir() and p.name not in (N, O) and not p.name.startswith(('obs0', 'watch'))]; hist = {}
for s in (523, 558, 565):
    base = img(N, s, 0, 'main'); mine = {(q['x'], q['y']): q['dRGB'] for e in R['events'] if e['serial'] == s for q in e['points'] if q['colour']}; rows = []; n = 0
    for d in runs:
        for p in sorted((M/d/'main').glob(f'{s}-*.bgra')):
            n += 1; o = np.frombuffer(p.read_bytes(), 'u1').reshape(1081, 1536, 4)
            if (o != base).any():
                ys, xs = np.nonzero((o != base).any(2)); P = {(int(x), int(y)): (o[y, x].astype(int)-base[y, x].astype(int))[[2, 1, 0]].tolist() for y, x in zip(ys, xs)}; rows.append(dict(image=f'{d}/{p.name}', points=len(P), same_place=sum(k in mine for k in P), same_value=sum(mine.get(k) == v for k, v in P.items()), where=[[*k, *v] for k, v in list(P.items())[:8]]))
    hist[s] = dict(images=n, odd=rows)
out['history_main'] = hist
# 558 quads
E = next(e for e in R['events'] if e['serial'] == 558); Q = {}; ref = img(N, 558, 0, 'a')[..., 0]; new = {tuple(q['quad']) for q in E['points']}; tri = {}
for q in E['points']: Q.setdefault(tuple(q['quad']), []).append(q)
h = (ref[:1080] & 0x7fffffff).reshape(540, 2, 768, 2).transpose(0, 2, 1, 3).reshape(540, 768, 4)
for name, pair in (('79480/79481', (79480, 79481)), ('79464/79465', (79464, 79465))):
    ids = [7 << 19 | t | 32 << 24 for t in pair]; has = [(h == i).any(2) for i in ids]; both = np.argwhere(has[0] & has[1]); ch = {k for k in new if any(q['was']['tri'] in pair for q in Q[k])}; ed = {(int(x), int(y)) for y, x in both}; tri[name] = dict(edge_quads=len(ed), changed=len(ch), changed_on_edge=len(ch & ed), edge_rows=[min(y for _, y in ed)*2, max(y for _, y in ed)*2+1], changed_rows=[min(y for _, y in ch)*2, max(y for _, y in ch)*2+1], pixels=sum(len(Q[k]) for k in ch))
out['558 quads'] = dict(changed=len(Q), mixed=sum(v[0]['quad_mixed'] for v in Q.values()), glass_pixels_in_changed_quads=sum(sum('@32' in i for i in v[0]['quad_ids']) for v in Q.values()), by_edge=tri)
sh = lambda key: sum(len({tuple(q[key]) for q in v if key in q}) == 1 for v in Q.values() if len({q['was']['tri'] for q in v if key in q}) > 1); out['558 quads']['two-triangle quads with one shared normal'] = dict(was=sh('normal_was'), now=sh('normal_now'), of=sum(len({q['was']['tri'] for q in v if 'normal_was' in q}) > 1 for v in Q.values()))
for e in R['events']:
    if e['serial'] in (558, 565):
        for flag in (True, False):
            v = [q for q in e['points'] if q['colour'] is flag and 'ray_turn_deg' in q]
            if v: out[f"{e['serial']} {'colour' if flag else 'no colour'}"] = dict(n=len(v), ray_turn_deg=[round(min(q['ray_turn_deg'] for q in v), 6), round(max(q['ray_turn_deg'] for q in v), 6)], hit_distance_shift_m=[round(min(abs(q['now']['terrain_d']-q['was']['terrain_d']) for q in v), 5), round(max(abs(q['now']['terrain_d']-q['was']['terrain_d']) for q in v), 5)])
# identity of hits, and same-ray comparison over obs2/obs4
out['hit_identity_changes'] = sum(any(n in q['changed'] for n in ('first', 'ordered', 'terrain', 'key', 'bound', 'exposure')) for e in R['events'] for q in e['points']); out['start_x_or_z_changes'] = sum(any(n in q['changed'] for n in ('sx', 'sz')) for e in R['events'] for q in e['points'])
cnt = Counter(); tie = []
for s in S:
    seen = {}
    for k in range(4):
        sg = tuple((H[O, s, k, t], H[N, s, k, t]) for t in AUX); g = None
        if sg in seen: cnt.update(seen[sg]); continue
        X, Y = ([img(r, s, k, t) for t in AUX] for r in (O, N)); g = Y[0][..., 0] >> 31 == 1; ray = (X[0] == Y[0]).all(2) & (X[1] == Y[1]).all(2); f = (X[2][..., 0] != Y[2][..., 0]) & g; oth = ((X[2][..., 1:] != Y[2][..., 1:]).any(2) | (X[3] != Y[3]).any(2) | (X[4] != Y[4]).any(2)) & g
        c = dict(glass=int(g.sum()), ray_changed=int((g & ~ray).sum()), same_ray_first_id_differs=int((ray & f).sum()), same_ray_anything_else_differs=int((ray & oth).sum())); seen[sg] = c; cnt.update(c)
        for y, x in np.argwhere(ray & f):
            z = [np.concatenate([w[i][y, x] for i in range(5)]) for w in (X, Y)]; tie.append(dict(serial=s, rep=k, x=int(x), y=int(y), first=[idx(int(v[8])) for v in z], ordered=[idx(int(v[9])) for v in z], first_d=[f32(v[11]) for v in z], ordered_d=[f32(v[12]) for v in z], colour_same=bool((img(O, s, k, 'main')[y, x] == img(N, s, k, 'main')[y, x]).all())))
out['obs2_vs_obs4'] = dict(cnt); out['ties'] = tie; (V/'overlap.json').write_text(json.dumps(out, indent=1)); print(json.dumps(out, indent=0)[:200]); 
for k, v in out.items(): print(k, json.dumps(v))
