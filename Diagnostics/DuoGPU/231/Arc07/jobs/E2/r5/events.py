"""Every image that differs from the per-arm majority: each changed pixel, colour deltas, and the W record field by field."""
import csv, json
from collections import Counter, defaultdict
from pathlib import Path
import numpy as np
V = Path(__file__).resolve().parent; M = V.parents[2]/'maclab'
src = (V/'pairs.py').read_text(); FMT = eval(src[src.index('FMT = ')+6:src.index('\ndef img')]); exec(src[src.index('def img'):src.index('rows = []')])
H = {(q['run'], int(q['serial']), int(q['rep']), q['tag']): q['sha'] for q in csv.DictReader(open(V/'files.csv'))}; S = sorted({k[1] for k in H})
F = 'key bound sx sy sz dx dy dz first ordered terrain first_d ordered_d exposure terrain_d'.split(); FL = {'bound', 'sx', 'sy', 'sz', 'dx', 'dy', 'dz', 'first_d', 'ordered_d', 'exposure', 'terrain_d'}
cache = {}
def rec(s, k, y, x, r='obs2-W'):
    if (r, s, k) not in cache:
        if len(cache) > 6: cache.pop(next(iter(cache)))
        cache[r, s, k] = [img(r, s, k, t) for t in 'abcde']
    a, b, c, d, e = (z[y, x] for z in cache[r, s, k]); return np.concatenate([a, b, c, d, e])
f32 = lambda u: float(np.array([u], '<u4').view('<f4')[0])
o32 = lambda u: int(u) if u < 2**31 else -(int(u)-2**31)   # ordered integer for ulp distance
def show(v):
    k = int(v[0]); q = dict(page=k >> 19 & 31, tri=k & 0x7ffff, mat=k >> 24 & 127, glass=k >> 31)
    for i, n in enumerate(F[1:], 1): u = int(v[i]); q[n] = round(f32(u), 6) if n in FL else ('miss' if u == 0x80000000 else 'none' if u == 0 else f"{(u & 0x3fffffff)-1}{'+taken' if u >> 30 & 1 else ''}")
    return q
def pts(r, s, k, ref, tags):
    m = np.zeros((1081, 1536), bool)
    for t in tags:
        if H[r, s, k, t] != H[r, s, ref, t]: m |= (img(r, s, k, t) != img(r, s, ref, t)).any(2)
    return [(int(x), int(y)) for y, x in zip(*np.nonzero(m))]
E = []; out = []
for r in ('obs1-F', 'obs2-W', 'obs3-C'):
    tags = ['main', 'post']+(list('abcde') if r != 'obs1-F' else [])
    for s in S:
        sig = [tuple(H[r, s, k, t] for t in tags) for k in range(4)]; top, _ = Counter(sig).most_common(1)[0]; ref = sig.index(top)
        for k in range(4):
            if sig[k] != top: E.append((r, s, k, ref))
for r, s, k, ref in E:
    tags = ['main']+(list('abcde') if r != 'obs1-F' else []); P = pts(r, s, k, ref, tags); post = pts(r, s, k, ref, ['post']); A, B = img(r, s, ref, 'main').astype(int), img(r, s, k, 'main').astype(int); za, zb = img(r, s, ref, 'mainZ'), img(r, s, k, 'mainZ')
    pa, pb = img(r, s, ref, 'post').astype(int), img(r, s, k, 'post').astype(int); ev = dict(run=r, serial=s, rep=k, ref=ref, main_points=0, post_points=len(post), post_peak=int(np.abs(pa-pb).max()), post_off_main=0, points=[]); mp = []
    for x, y in P:
        dc = (B[y, x]-A[y, x])[[2, 1, 0]].tolist(); q = dict(x=x, y=y, dRGB=dc, metres=round(.55/f32(za.view('<u4')[y, x, 0]), 2) if za[y, x, 0] else None, depth_same=bool(za[y, x, 0] == zb[y, x, 0]))
        if any(dc): mp.append((x, y))
        wr = [rec(s, j, y, x) for j in range(4)]; q['w_reps_same'] = all((w == wr[0]).all() for w in wr); q['w'] = show(wr[ref if r == 'obs2-W' else 0])
        if r == 'obs2-W':
            u, v = wr[ref], wr[k]; q['changed'] = {n: (dict(ulp=o32(v[i])-o32(u[i]), delta=f32(v[i])-f32(u[i])) if n in FL else [show(u)[n] if n != 'key' else int(u[i]), show(v)[n] if n != 'key' else int(v[i])]) for i, n in enumerate(F) if u[i] != v[i]}
        E3 = None
        if r == 'obs3-C': u, v = rec(s, ref, y, x, r), rec(s, k, y, x, r); q['receiver_same'] = bool((u == v).all())
        ev['points'].append(q)
    ev['main_points'] = len(mp); ev['post_off_main'] = max([min(max(abs(x-a), abs(y-b)) for a, b in mp) for x, y in post], default=0) if mp else None; out.append(ev)
(V/'events.json').write_text(json.dumps(out, indent=1))
for e in out:
    print({k: v for k, v in e.items() if k != 'points'})
    for q in e['points']: print('   ', json.dumps(q))
