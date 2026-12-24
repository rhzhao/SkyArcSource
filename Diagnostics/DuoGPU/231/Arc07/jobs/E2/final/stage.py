"""Older F runs on this Mac that also kept main and planar: do they equal xmotion F at the same pose, and does anything touch the 550 points?"""
import csv, hashlib, json
from collections import Counter
from pathlib import Path
import numpy as np
V = Path(__file__).resolve().parent; M = V.parents[2]/'maclab'; REF = {(int(r['serial']), r['layer']): r['F1'] for r in csv.DictReader(open(V/'frames.csv'))}; PT = {(r['layer'], int(r['serial']), int(r['x']), int(r['y'])) for r in csv.DictReader(open(V/'points.csv')) if r['a'] == 'F1' and r['b'] == 'D'}; DIM = dict(main=(1536, 1081), planar=(768, 541), post=(1536, 1081)); out = {}
for d in ('stage1-a', 'stage1-b', 'stage1-c'):
    modes = sorted({r['mode'] for r in csv.DictReader(open(M/d/'routes.csv'))}) if (M/d/'routes.csv').exists() else None; o = dict(modes=modes)
    for l in DIM:
        same = 0; odd = []
        for (s, k), h in REF.items():
            if k != l: continue
            p = (M/d if l == 'post' else M/d/l)/f'{s}-0000.bgra'
            if not p.exists(): continue
            b = p.read_bytes(); g = hashlib.sha256(b).hexdigest()
            if g == h: same += 1; continue
            q = (M/'xmotion01-F1' if l == 'post' else M/'xmotion01-F1'/l)/f'{s}-0000.bgra'; w, hh = DIM[l]; e = np.frombuffer(b, 'u1').reshape(hh, w, 4).astype(int)-np.frombuffer(q.read_bytes(), 'u1').reshape(hh, w, 4); ys, xs = np.nonzero(e.any(2)); odd.append(dict(serial=s, points=len(xs), peak=int(np.abs(e).max()), overlap_with_D=sum((l, s, int(x), int(y)) in PT for y, x in zip(ys, xs))))
        o[l] = dict(same=same, different=odd)
    out[d] = o
(V/'stage.json').write_text(json.dumps(out, indent=1)); print(json.dumps(out))
