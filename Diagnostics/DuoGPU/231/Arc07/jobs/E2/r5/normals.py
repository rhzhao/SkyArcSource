"""Recover the shading normal from the recorded ray (n ~ reflected - eye ray) and test the 2x2-quad / triangle-edge pattern of every changed pixel."""
import csv, json, math
from collections import Counter
from pathlib import Path
import numpy as np
V = Path(__file__).resolve().parent; M = V.parents[2]/'maclab'
src = (V/'pairs.py').read_text(); FMT = eval(src[src.index('FMT = ')+6:src.index('\ndef img')]); exec(src[src.index('def img'):src.index('rows = []')])
ev = json.load(open(V/'events.json')); f = lambda a: a.view('<f4').astype(float); out = []
def ray(s, k, x, y, ref):
    a, b = img('obs2-W', s, k, 'a')[y, x], img('obs2-W', s, k, 'b')[y, x]; o = np.array([*f(a[2:4]), f(b[:1])[0]]); return o, f(b[1:4])
obs = {(int(q['serial']), int(q['rep'])): q for q in csv.DictReader(open(M/'obs2-W/observed.csv'))}
for e in ev:
    if e['run'] != 'obs2-W': continue
    s = e['serial']; G = np.frombuffer((M/f'obs2-W/data/{s}-0000-globals.bin').read_bytes(), '<f4').astype(float); q = obs[s, 0]
    # world eye = plane position + eye offset, as logged
    eye = np.array([float(q[c]) for c in ('px', 'py', 'pz')])+np.array([float(q[c]) for c in ('eye_x', 'eye_y', 'eye_z')])
    for p in e['points']:
        if not any(n in p.get('changed', {}) for n in ('dx', 'dy', 'dz')): continue
        r = {}
        for tag, k in (('ref', e['ref']), ('odd', e['rep'])):
            o, d = ray(s, k, p['x'], p['y'], 0); n = None; P = o.copy()
            for _ in range(4): i = P-eye; i /= np.linalg.norm(i); n = d-i; n /= np.linalg.norm(n); P = o-n*.11
            r[tag] = n; r[tag+'_unit_check'] = float(abs(np.linalg.norm(d)-1))
        ang = math.degrees(math.acos(min(1, float(r['ref']@r['odd'])))); out.append(dict(serial=s, x=p['x'], y=p['y'], n_ref=r['ref'].round(7).tolist(), n_odd=r['odd'].round(7).tolist(), angle_deg=ang, dir_shift=float(np.linalg.norm(ray(s, e['ref'], p['x'], p['y'], 0)[1]-ray(s, e['rep'], p['x'], p['y'], 0)[1]))))
for q in out: print(q)
# quads: how many changed pixels sit in a 2x2 quad that spans more than one triangle / material, against the frame-wide rate
E = []; rate = {}
def key(s, r='obs2-W', k=0): return img(r, s, k, 'a')[..., 0] & 0x7fffffff
allp = [(e['run'], e['serial'], e['rep'], p['x'], p['y'], bool(any(p['dRGB'])), bool(p.get('changed'))) for e in ev for p in e['points']]
hist = [('i02', int(q['serial']), int(q['rep']), int(q['x']), int(q['y']), True, False) for q in csv.DictReader(open(V.parent/'r4/points.csv')) if q['layer'] == 'main']
c0 = {}
for r, s, k, x, y, col, rc in allp+hist:
    if s not in c0:
        K = key(s); h = K[:1080].reshape(540, 2, 768, 2).transpose(0, 2, 1, 3).reshape(540, 768, 4); mixed = (h != h[..., :1]).any(2); g = img('obs2-W', s, 0, 'a')[..., 0][:1080].reshape(540, 2, 768, 2).transpose(0, 2, 1, 3).reshape(540, 768, 4) >> 31; c0[s] = (h, mixed, float(mixed[(g == 1).any(2)].mean()))
    h, mixed, rt = c0[s]
    if y >= 1080: E.append(dict(run=r, serial=s, x=x, y=y, note='last row')); continue
    t = h[y//2, x//2]; E.append(dict(run=r, serial=s, rep=k, x=x, y=y, colour=col, record=rc, quad=[x//2, y//2], ids=[f'p{v >> 19 & 31}:{v & 0x7ffff}@{v >> 24 & 127}' if v else '-' for v in map(int, t)], mixed=bool(mixed[y//2, x//2]), glass_quads_mixed_rate=round(rt, 4)))
quads = {}
for q in E: quads.setdefault((q['run'], q['serial'], q.get('rep'), *q.get('quad', [])), []).append(q)
print('points', len(E), 'quads', len(quads)); 
for k, v in quads.items(): print(k, 'n', len(v), 'colour', sum(q['colour'] for q in v), 'record', sum(q['record'] for q in v), v[0]['ids'], 'mixed', v[0]['mixed'], v[0]['glass_quads_mixed_rate'])
(V/'normals.json').write_text(json.dumps(dict(normals=out, points=E), indent=1))
