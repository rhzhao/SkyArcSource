"""Modal images across arms, inputs vs i02/i04, repeat of old odd versions, position under the recorded ray origin, same-ray record test, chance of all-mixed quads."""
import csv, hashlib, json
from collections import Counter
from pathlib import Path
import numpy as np
V = Path(__file__).resolve().parent; M = V.parents[2]/'maclab'; RUNS = ('obs1-F', 'obs2-W', 'obs3-C')
src = (V/'pairs.py').read_text(); FMT = eval(src[src.index('FMT = ')+6:src.index('\ndef img')]); exec(src[src.index('def img'):src.index('rows = []')])
H = {(q['run'], int(q['serial']), int(q['rep']), q['tag']): q['sha'] for q in csv.DictReader(open(V/'files.csv'))}; S = sorted({k[1] for k in H})
mode = lambda r, s, t: Counter(H[r, s, k, t] for k in range(4)).most_common(1)[0][0]
modal = {t: all(len({mode(r, s, t) for r in RUNS}) == 1 for s in S) for t in ('main', 'post', 'planar')}
INP = 'globals rev tiles traffic fine cloud shadow leaves mainZ planarZ'.split(); old = {}
for r in ('i02', 'i04'):
    n = bad = 0
    for q in csv.DictReader(open(M/r/'inputs.csv')):
        k = ('obs2-W', int(q['serial']), 0, q['tag'])
        if k in H and q['tag'] in INP: n += 1; bad += H[k] != q['sha']
    old[r] = dict(compared=n, different=bad)
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest(); hist = {}
runs = [d for d in ('i01', 'i02', 'i03', 'i04', 'stage1-a', 'stage1-b', 'stage1-c', 'stage1-ref1', 'stage1-ref2', 'xmotion01-F1', 'xmotion01-F2', 'xmotion01-F3', 'x550c-F1', 'x550c-F2') if (M/d).is_dir()]
odd = [(r, s, k) for r in RUNS for s in S for k in range(4) if H[r, s, k, 'main'] != mode(r, s, 'main')]
for r, s, k in odd:
    v = Counter(); 
    for d in runs:
        for p in sorted((M/d/'main').glob(f'{s}-*.bgra')) if (M/d/'main').is_dir() else []: h = sha(p); v['same as this odd image' if h == H[r, s, k, 'main'] else 'same as modal' if h == mode(r, s, 'main') else 'other odd'] += 1
    hist[f'{r} {s} rep{k}'] = dict(v)
# same ray, different record?
n = same = dif = moved = 0
for s in S:
    done = set()
    base = [img('obs2-W', s, 0, t) for t in 'abcde']; g = base[0][..., 0] >> 31 == 1
    for k in range(1, 4):
        sig = tuple(H['obs2-W', s, k, t] for t in 'abcde'); n += int(g.sum())
        if sig == tuple(H['obs2-W', s, 0, t] for t in 'abcde'): same += int(g.sum()); continue
        z = [img('obs2-W', s, k, t) for t in 'abcde']; ray = (z[0] == base[0]).all(2) & (z[1] == base[1]).all(2); hit = (z[2] == base[2]).all(2) & (z[3] == base[3]).all(2) & (z[4] == base[4]).all(2)
        same += int((g & ray & hit).sum()); dif += int((g & ray & ~hit).sum()); moved += int((g & ~ray).sum())
quads = {}
for q in json.load(open(V/'normals.json'))['points']:
    if 'quad' in q and q['ids'].count('-') < 4: quads[(q['run'], q['serial'], q['rep'], *q['quad'])] = (q['mixed'], q['glass_quads_mixed_rate'])
out = dict(modal_images_equal_across_arms=modal, inputs_vs_old=old, odd_main_images=[list(o) for o in odd], history=hist, repeat_pixels=n, identical=same, same_ray_different_record=dif, ray_changed=moved, facade_quads=len(quads), facade_quads_mixed=sum(v[0] for v in quads.values()), product_of_rates=float(np.prod([v[1] for v in quads.values()])))
(V/'extra.json').write_text(json.dumps(out, indent=1)); print(json.dumps(out, indent=0))
