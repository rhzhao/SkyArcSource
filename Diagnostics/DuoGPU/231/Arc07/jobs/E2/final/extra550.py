"""Is the 550 difference repeatable? Raw images only from later isolated runs (x550*), plus this Mac's F self-drift rate. Conclusions in x550.md were not read."""
import csv, hashlib, json, math
from pathlib import Path
V = Path(__file__).resolve().parent; M = V.parents[2]/'maclab'; ref = {(r['serial'], r['layer']): r for r in csv.DictReader(open(V/'frames.csv'))}; h = lambda p: hashlib.sha256(p.read_bytes()).hexdigest(); L = []
for d in sorted(M.glob('x550*')):
    if not d.is_dir() or not (d/'switch.csv').exists(): continue
    sw = [r for r in csv.DictReader(open(d/'switch.csv'))]
    for p in sorted(d.glob('550-*.bgra')):
        k = p.name; v = {l: h(q) for l, q in (('main', d/'main'/k), ('planar', d/'planar'/k), ('post', p)) if q.exists()}; name = lambda l: next((n for n in ('F1', 'D') if ref['550', l][n] == v[l]), 'other'); L.append(dict(run=d.name, file=k, arm=sorted({'/'.join(r[c] for c in ('variant', 'aux', 'resolve', 'mask')) for r in sw}), first_serial=sw[0]['serial'], frames=len(sw), **{l: ('F=D' if ref['550', l]['F1'] == ref['550', l]['D'] else name(l)) if name(l) != 'other' else 'other' for l in v}))
x = json.loads((V/'xmotion.json').read_text())['history_F_same_pose']; s = json.loads((V/'stage.json').read_text()); n = x['images']+sum(v['post']['same']+len(v['post']['different']) for v in s.values())+369; k = len(x['differing'])+sum(len(v['post']['different']) for v in s.values()); r = k/n
out = dict(runs_550=L, F_post_images=n, F_post_drifted=k, rate=round(r, 5), chance_of_one_or_more_in_123=round(1-(1-r)**123, 3)); (V/'extra550.json').write_text(json.dumps(out, indent=1)); print(json.dumps(out)[:4500])
