"""Does the lone COPY point, or any FC point, ever appear elsewhere on this Mac? Every maclab run holding the five serials, against r3a-F. Also checks the pixel mapping to the phone images."""
import json, re
from collections import defaultdict
from pathlib import Path
import numpy as np
from PIL import Image
V = Path(__file__).resolve().parent; M = V.parents[2]/'maclab'; W, H = 1536, 1081; SER = (211, 325, 490, 565, 610)
L = lambda p: np.frombuffer(p.read_bytes(), 'u1').reshape(H, W, 4); F = {s: L(M/f'r3a-f/{s}-0001.bgra') for s in SER}; Q = {(q['serial'], q['x'], q['y']): (q['dR'], q['dG'], q['dB']) for r in ('fc1', 'glass1') for q in json.loads((V/'images.json').read_text())[r]['points']}; seen = defaultdict(list); tot = 0; odd = {}
for p in sorted(M.glob('*/*.bgra')):
    m = re.fullmatch(r'(\d+)-\d+\.bgra', p.name)
    if not m or int(m[1]) not in F or p.stat().st_size != W*H*4 or p.parent.name in ('blind', 'private'): continue
    s = int(m[1]); d = L(p).astype('i2')-F[s]; n = int((d != 0).any(2).sum()); tot += 1
    if n: odd[f'{p.parent.name}/{p.name}'] = n
    for (t, x, y), v in Q.items():
        if t == s and tuple(int(d[y, x, c]) for c in (2, 1, 0)) == v: seen[f'{t},{x},{y}'].append(p.parent.name)
P = Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/runs/r5-day-F/data'); cor = {}
for k, s in enumerate(SER, 1):
    a = np.asarray(Image.open(P/f'Nora-{k:02}.png').convert('L').resize((W, H), Image.BILINEAR), float)[::3, ::3]; b = np.asarray(Image.fromarray(F[s][..., [2, 1, 0]]).convert('L'), float)[::3, ::3]; c = lambda u, v: float(np.corrcoef(u.ravel(), v.ravel())[0, 1]); cor[s] = dict(aligned=round(c(a, b), 4), shifted_9px=round(c(a[:, 3:], b[:, :-3]), 4), flipped=round(c(a[::-1], b), 4))
out = dict(images=tot, unlike_r3a_F=odd, points_seen_in={k: sorted(set(v)) for k, v in seen.items()}, mapping_check=cor); (V/'drift.json').write_text(json.dumps(out, indent=1)); print(json.dumps(out)[:5000])
